# I-3: Unvalidated filesystem access enables directory enumeration and file exfiltration

## Summary

**Context:** DeepWiki Chat allows users to analyze local repositories via a `/local_repo/structure` endpoint and by passing local paths as `repo_url`.

**Bug:** Neither endpoint validates that the provided path is within an allowed directory. Any filesystem path is accepted.

**Actual vs. expected:** An attacker can enumerate the entire server filesystem and exfiltrate file contents. Expected: access restricted to the configured repository storage directory.

**Impact:** Server file content (SSH keys, environment variables, config files) can be read by any user with API access.

## Where

### Vector 1: /local_repo/structure endpoint

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L275-L320" />

```python
@app.get("/local_repo/structure")
async def get_local_repo_structure(path: str = Query(None, ...)):
    if not os.path.isdir(path):  # <-- BUG 🔴 Only checks if directory exists, not if it's allowed
        return JSONResponse(status_code=404, ...)
    for root, dirs, files in os.walk(path):  # <-- BUG 🔴 Walks ANY directory on the server
        ...
        if file.lower() == 'readme.md':
            with open(os.path.join(root, file), 'r') as f:
                readme_content = f.read()  # <-- BUG 🔴 Also reads file contents
```

### Vector 2: DatabaseManager._create_repo

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L797-L818" />

```python
else:  # local path
    repo_name = os.path.basename(repo_url_or_path)
    save_repo_dir = repo_url_or_path  # <-- BUG 🔴 Arbitrary path used directly
```

## Evidence

### Exploit scenario

**Vector 1 — Directory enumeration:**
```bash
curl "http://target:8001/local_repo/structure?path=/etc"
# Returns: file_tree listing all files in /etc, plus contents of any README.md files found
```

**Vector 2 — File content exfiltration:**
```bash
# Step 1: Index a sensitive directory
curl -X POST "http://target:8001/chat/completions" \
  -d '{"repo_url": "/etc/ssh", "messages": [{"content": "show me the config"}]}'

# Step 2: Query the embedded content
curl -X POST "http://target:8001/chat/completions" \
  -d '{"repo_url": "/etc/ssh", "messages": [{"content": "what are the SSH configuration settings?"}]}'
# Returns: contents of SSH config files embedded and retrieved via RAG
```

## Impact

- **Data exfiltration:** Server filesystem contents readable by any API caller
- **Information disclosure:** Directory tree reveals deployment structure, config file locations
- **Credential exposure:** SSH keys, .env files, API tokens in config files exposed

## Recommendation

### For /local_repo/structure (api.py)

```python
import os
from api.data_pipeline import get_adalflow_default_root_path

@app.get("/local_repo/structure")
async def get_local_repo_structure(path: str = Query(None, ...)):
    if not path:
        return JSONResponse(status_code=400, content={"error": "No path provided"})

    # Validate path is within allowed directory
    base_dir = os.path.realpath(get_adalflow_default_root_path())
    resolved = os.path.realpath(path)
    if not resolved.startswith(base_dir + os.sep) and resolved != base_dir:
        return JSONResponse(status_code=403, content={"error": "Access denied: path outside allowed directory"})
    ...
```

### For DatabaseManager._create_repo (data_pipeline.py)

**Decision needed:**

- Option A: Reject all non-HTTP paths by default. Add a `ALLOW_LOCAL_REPOS=true` environment variable for trusted deployments.
- Option B: Validate local paths against a configured allowlist of directories.
- Option C: Restrict local paths to be within `~/.adalflow/repos/` only.

Option A is recommended — it's the safest default and the local repo feature is opt-in.

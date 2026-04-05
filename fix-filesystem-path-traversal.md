# Fix unauthenticated filesystem path traversal

## Summary

**Context:** DeepWiki supports local repository indexing in addition to remote URLs. Two code paths handle this: a dedicated `/local_repo/structure` endpoint for filesystem browsing, and a `repo_url` field in both WebSocket and SSE chat endpoints that accepts local paths for RAG indexing.

**Bug:** Both paths accept caller-supplied filesystem paths with no authentication check and no path restriction. Any network-reachable caller can enumerate arbitrary server directories and extract file content.

**Actual vs. expected:** Supplying `path=/etc` to `/local_repo/structure` returns a directory listing of the server's `/etc`. Supplying `repo_url=/etc` to the chat endpoint causes the RAG pipeline to index and embed every readable file under `/etc` and surface its content in chat responses.

**Impact:** Deployment-blocking security flaw for any shared or non-localhost installation. Attackers can read `.env` files, SSH keys, `/etc/passwd`, and any other file readable by the process.

## Where

**Path 1 — `/local_repo/structure` endpoint**

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L275-L318" />

```python
@app.get("/local_repo/structure")
async def get_local_repo_structure(path: str = Query(None, ...)):
    # <-- BUG: no authentication check, no path allowlist
    if not os.path.isdir(path):
        return JSONResponse(status_code=404, ...)

    for root, dirs, files in os.walk(path):   # walks ANY caller-supplied path
        ...
        with open(os.path.join(root, file), 'r') as f:
            readme_content = f.read()          # reads any readable file
```

**Path 2 — `_create_repo` local-path branch**

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L810-L820" />

```python
if repo_url_or_path.startswith("https://") or repo_url_or_path.startswith("http://"):
    ...  # safe: downloads remote URL
else:  # local path
    repo_name = os.path.basename(repo_url_or_path)
    save_repo_dir = repo_url_or_path   # <-- BUG: any caller-supplied path used directly
    # followed by read_all_documents(save_repo_dir) which embeds every readable file
```

## Evidence

### Exploit scenario — directory traversal via /local_repo/structure

```bash
# Enumerate server filesystem, no auth required
curl "http://<server>:8000/local_repo/structure?path=/etc"
# Returns: full directory listing + content of /etc/hostname, /etc/os-release, etc.

curl "http://<server>:8000/local_repo/structure?path=/root"
# Returns: listing of /root including .ssh directory

curl "http://<server>:8000/local_repo/structure?path=/"
# Enumerates the entire server filesystem
```

### Exploit scenario — file exfiltration via RAG

```bash
# Index server files into FAISS, then query via chat
# POST /ws or /chat with repo_url="/etc" triggers read_all_documents("/etc")
# Subsequent chat query: "what files are in this repo?"
# -> LLM receives content of /etc/passwd, /etc/environment, etc. in context
# -> Returns embedded secrets in its response
```

The Docker Compose setup documented in the README exposes port 8000 publicly by default, making this reachable without any network barrier.

## Impact

- **Secret exfiltration:** `.env` files, API keys, database credentials, SSH private keys readable by process
- **Reconnaissance:** Server filesystem structure, installed software, OS details
- **Compliance:** Any regulated deployment (GDPR, SOC2, HIPAA) is immediately non-compliant
- **Trust:** User-facing chat responses can include server secret material

## Recommendation

This requires two independent fixes.

**Decision needed for /local_repo/structure:**

- Option A: Add a configurable `ALLOWED_LOCAL_PATHS` env var (e.g., `/home/user/repos:/data/repos`); validate that the supplied `path` starts with one of the allowed prefixes. Return 403 on non-matching paths.
- Option B: Require an API token header on the `/local_repo/structure` endpoint (e.g., `X-API-Key: $DEEPWIKI_API_KEY`). Suitable for self-hosted deployments where an admin controls access.
- Option C: Disable the endpoint entirely by default; enable only via `ENABLE_LOCAL_REPO_ENDPOINT=true` env var with Option A path restriction applied.

**Decision needed for repo_url local-path handling:**

- Option A: Reject non-URL values in all network-facing chat endpoints. Local path support is only available via a dedicated `local_repo` endpoint type that validates against `ALLOWED_LOCAL_PATHS`.
- Option B: Keep local path support but require `ALLOWED_LOCAL_PATHS` env var to be set; reject any path that is not a prefix match. If `ALLOWED_LOCAL_PATHS` is unset, reject all local paths.

### Suggested implementation (Option A + Option B for both)

```python
# api/config.py — add:
import os

ALLOWED_LOCAL_PATHS = [
    p.strip() for p in os.environ.get("ALLOWED_LOCAL_PATHS", "").split(":")
    if p.strip()
]

def validate_local_path(path: str) -> bool:
    """Return True if path is under an allowed root."""
    if not ALLOWED_LOCAL_PATHS:
        return False  # deny by default when not configured
    abs_path = os.path.realpath(path)
    return any(
        abs_path.startswith(os.path.realpath(allowed) + os.sep)
        or abs_path == os.path.realpath(allowed)
        for allowed in ALLOWED_LOCAL_PATHS
    )
```

```python
# api/api.py — /local_repo/structure:
from api.config import validate_local_path

@app.get("/local_repo/structure")
async def get_local_repo_structure(path: str = Query(None, ...)):
    if not path:
        return JSONResponse(status_code=400, ...)
    if not validate_local_path(path):
        return JSONResponse(status_code=403,
            content={"error": "Path not in ALLOWED_LOCAL_PATHS"})
    # rest of existing logic unchanged
```

```python
# api/data_pipeline.py — _create_repo:
from api.config import validate_local_path

else:  # local path
    if not validate_local_path(repo_url_or_path):
        raise ValueError(
            f"Local path '{repo_url_or_path}' is not in ALLOWED_LOCAL_PATHS. "
            "Set ALLOWED_LOCAL_PATHS env var to enable local repository indexing."
        )
    repo_name = os.path.basename(repo_url_or_path)
    save_repo_dir = repo_url_or_path
```

Note: use `os.path.realpath()` (not `os.path.abspath()`) to resolve symlinks before comparison, preventing symlink-based escapes.

## Related

- Issue: https://app.introspection.dev/issues/019d5c2b-2995-75dc-b054-fc38e540289a
- Docker Compose default port exposure: `docker-compose.yml`

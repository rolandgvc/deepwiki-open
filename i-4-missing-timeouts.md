# I-4: No timeouts on external HTTP requests and git clone subprocess

## Summary

**Context:** `data_pipeline.py` makes HTTP requests to GitHub, GitLab, and Bitbucket APIs to fetch file content and repository metadata. It also runs `git clone` via `subprocess.run` to clone repositories.

**Bug:** None of these external calls have timeout parameters. A slow or unresponsive remote server will block the calling thread indefinitely.

**Actual vs. expected:** External calls should time out and return an error after a reasonable period. Instead, they hang forever if the remote server doesn't respond.

**Impact:** A single slow request can block a FastAPI worker indefinitely. With a small worker pool (typical for self-hosted), a few concurrent slow requests make the entire API unresponsive.

## Where

### HTTP requests without timeout (data_pipeline.py)

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L499-L503" />

```python
# Line 501 — GitHub API (no timeout)
response = requests.get(api_url, headers=headers)  # <-- BUG 🔴 No timeout

# Line 572 — GitLab project info (no timeout)
project_response = requests.get(project_info_url, headers=project_headers)  # <-- BUG 🔴

# Line 591 — GitLab file content (no timeout)
response = requests.get(api_url, headers=headers)  # <-- BUG 🔴

# Line 643 — Bitbucket repo info (no timeout)
repo_response = requests.get(repo_info_url, headers=repo_headers)  # <-- BUG 🔴

# Line 665 — Bitbucket file content (no timeout)
response = requests.get(api_url, headers=headers)  # <-- BUG 🔴
```

### Subprocess calls without timeout (data_pipeline.py)

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L86-L93" />

```python
# Line 88 — git --version check (no timeout)
subprocess.run(["git", "--version"], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)  # <-- 🔴

# Line 127 — git clone (no timeout)
result = subprocess.run(
    ["git", "clone", "--depth=1", "--single-branch", clone_url, local_path],
    check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
)  # <-- BUG 🔴 Cloning a large or unresponsive repo hangs forever
```

### Positive example in the codebase

`ollama_patch.py:40` correctly uses `timeout=5`, showing the pattern is known:

```python
requests.get(f"{ollama_host}/api/tags", timeout=5)  # ✅ Correct
```

## Evidence

### Scenario: Unresponsive git host

1. User submits a repository URL pointing to a slow/unresponsive server
2. `subprocess.run(["git", "clone", ...])` starts and waits indefinitely
3. The FastAPI worker thread is blocked
4. After 4-8 such requests (typical uvicorn worker count), the entire API stops responding

### Scenario: GitHub API rate limit or outage

1. GitHub returns a hanging connection (TCP connect succeeds but no data sent)
2. `requests.get(api_url)` blocks indefinitely — no timeout means no exception
3. All subsequent requests to the same endpoint queue behind the blocked worker

## Impact

- **Availability:** A few concurrent slow requests can exhaust the worker pool, making the API completely unresponsive for all users.
- **User experience:** No error feedback — the request just hangs with no indication of what's wrong.
- **Resource exhaustion:** Blocked workers consume memory and file descriptors without doing useful work.

## Recommendation

Add explicit timeouts to all external calls. The simplest approach:

```python
# For HTTP requests — use a session with default timeout
import requests

session = requests.Session()
session.timeout = 30  # 30 second default for API calls

# Replace all requests.get() with session.get()
response = session.get(api_url, headers=headers)

# For subprocess — add timeout parameter
result = subprocess.run(
    ["git", "clone", "--depth=1", "--single-branch", clone_url, local_path],
    check=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=300,  # 5 minute timeout for git clone
)

# For git --version check
subprocess.run(
    ["git", "--version"],
    check=True,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    timeout=10,
)
```

Catch `subprocess.TimeoutExpired` and `requests.Timeout` exceptions and return meaningful error messages to the user.

## Locations to update

| File | Line | Call | Suggested timeout |
|------|------|------|-------------------|
| `data_pipeline.py` | 88 | `subprocess.run(git --version)` | 10s |
| `data_pipeline.py` | 127 | `subprocess.run(git clone)` | 300s |
| `data_pipeline.py` | 501 | `requests.get` (GitHub API) | 30s |
| `data_pipeline.py` | 572 | `requests.get` (GitLab project) | 30s |
| `data_pipeline.py` | 591 | `requests.get` (GitLab file) | 30s |
| `data_pipeline.py` | 643 | `requests.get` (Bitbucket repo) | 30s |
| `data_pipeline.py` | 665 | `requests.get` (Bitbucket file) | 30s |

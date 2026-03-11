# I-5: Repository cache keys collide across Git providers

## Summary

**Context:** DeepWiki caches cloned repositories and embedding databases locally using a key derived from the repository URL.

**Bug:** The cache key is derived from only the `owner/repo` portion of the URL, discarding the Git provider host. Repositories with the same owner/repo name on different providers share the same cache.

**Actual vs. expected:** `github.com/acme/app` and `gitlab.com/acme/app` should have separate caches. Currently both map to `acme_app`.

**Impact:** Users can receive answers grounded in the wrong codebase with no indication of the error.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L762-L775" />

```python
def _extract_repo_name_from_url(self, repo_url_or_path: str, repo_type: str) -> str:
    url_parts = repo_url_or_path.rstrip('/').split('/')
    if repo_type in ["github", "gitlab", "bitbucket"] and len(url_parts) >= 5:
        owner = url_parts[-2]
        repo = url_parts[-1].replace(".git", "")
        repo_name = f"{owner}_{repo}"  # <-- BUG 🔴 Host/provider not included in key
    else:
        repo_name = url_parts[-1].replace(".git", "")
    return repo_name
```

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L804-L816" />

```python
# Reuses existing clone directory without checking source URL
```

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/data_pipeline.py#L869-L892" />

```python
# Reuses existing embedding DB without checking source URL
```

## Evidence

### Collision scenario

1. User A asks DeepWiki about `github.com/acme/app` — system clones, indexes, caches as `acme_app`
2. User B asks about `gitlab.com/acme/app` (a completely different codebase)
3. System finds existing `acme_app` clone and DB, skips re-cloning
4. User B receives answers grounded in User A's GitHub codebase, not the GitLab one
5. No error or warning is shown — the answers look confident but are entirely wrong

### Additional collision vectors

- `github.com` vs `github.enterprise.com` (GitHub Enterprise)
- `gitlab.com` vs `self-hosted-gitlab.company.com`
- Same owner forks a repo from GitHub to GitLab with the same name

## Impact

- **Correctness failure:** Answers grounded in wrong codebase — silent, confident, wrong
- **Data isolation:** For private repos, one user's indexed content served to another user querying a same-named repo on a different provider
- **Stale data:** Even for same-provider repos, the aggressive reuse means repo updates may not be reflected

## Recommendation

Include `repo_type` (or the full host) in the cache key.

### Suggested implementation

```python
def _extract_repo_name_from_url(self, repo_url_or_path: str, repo_type: str) -> str:
    url_parts = repo_url_or_path.rstrip('/').split('/')
    if repo_type in ["github", "gitlab", "bitbucket"] and len(url_parts) >= 5:
        owner = url_parts[-2]
        repo = url_parts[-1].replace(".git", "")
        repo_name = f"{repo_type}_{owner}_{repo}"  # Include provider
    else:
        repo_name = url_parts[-1].replace(".git", "")
    return repo_name
```

### Files to change

1. `api/data_pipeline.py` — Prefix cache key with `repo_type` in `_extract_repo_name_from_url`
2. Consider a one-time migration to rename existing cache directories (or just let them rebuild)

### Migration note

Existing caches under the old key format will not be found after the change — they'll be re-cloned and re-indexed on next request. This is safe but means first requests after deployment will be slower.

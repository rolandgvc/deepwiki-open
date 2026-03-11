# I-2: Unauthenticated wiki cache endpoints expose private repository content and stored tokens

## Summary

**Context:** DeepWiki caches generated wiki pages to avoid re-processing repositories. The cache is served through REST endpoints.

**Bug:** The wiki cache stores the full `RepoInfo` object (including the user's PAT) and serves it back through completely unauthenticated endpoints. Additionally, wildcard CORS allows any origin to call these endpoints.

**Actual vs. expected:** Cache endpoints should not store credentials and should require authentication for private repo content. Currently they store tokens and are open to anyone.

**Impact:** Any caller can enumerate private repos, read their wiki content, and potentially extract stored PATs.

## Where

### Token stored in cache

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L60-L65" />

```python
class RepoInfo(BaseModel):
    owner: str
    repo: str
    type: str
    token: Optional[str] = None  # <-- BUG 🔴 PAT included in model
    localPath: Optional[str] = None
    repoUrl: Optional[str] = None
```

### Cache saves full RepoInfo with token

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L426-L450" />

```python
payload = WikiCacheData(
    wiki_structure=data.wiki_structure,
    generated_pages=data.generated_pages,
    repo=data.repo,  # <-- BUG 🔴 Full RepoInfo with token written to disk
    provider=data.provider,
    model=data.model
)
with open(cache_path, 'w', encoding='utf-8') as f:
    json.dump(payload.model_dump(), f, indent=2)
```

### No auth on cache endpoints

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L461-L504" />

```python
@app.get("/api/wiki_cache", response_model=Optional[WikiCacheData])
async def get_cached_wiki(
    owner: str = Query(...),
    repo: str = Query(...),
    # <-- BUG 🔴 No authentication check — anyone can read cached wiki data
):
```

### Repo enumeration endpoint

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L577-L590" />

### Wildcard CORS

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/api.py#L27-L33" />

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # <-- BUG 🔴 Any origin can call these endpoints
    allow_credentials=True,
)
```

## Evidence

### Exploit scenario

1. Attacker sends `GET /api/processed_projects` to discover all cached repos
2. Response lists `private-corp/secret-project` (type: github)
3. Attacker sends `GET /api/wiki_cache?owner=private-corp&repo=secret-project&repo_type=github&language=en`
4. Response includes full wiki content for the private repo, plus the `repo` object with the original PAT
5. Attacker uses the PAT to clone the actual private repository

### Data on disk

The cache files at `~/.adalflow/wiki_cache/deepwiki_cache_github_owner_repo_en.json` contain:

```json
{
  "wiki_structure": { ... },
  "generated_pages": { ... },
  "repo": {
    "owner": "private-corp",
    "repo": "secret-project",
    "type": "github",
    "token": "ghp_abc123..."
  }
}
```

## Impact

- **Credential theft:** Stored PATs can be extracted from cache responses
- **Data exfiltration:** Private repository wiki content readable by anyone
- **Enumeration:** All processed repos discoverable via processed_projects endpoint
- **Cross-origin exploit:** Wildcard CORS + allow_credentials means browser-based attacks work

## Recommendation

Three changes needed (implement all):

### 1. Strip token before caching (required)

```python
# In save_wiki_cache, strip the token before persisting
repo_for_cache = data.repo.model_copy(update={"token": None})
payload = WikiCacheData(
    wiki_structure=data.wiki_structure,
    generated_pages=data.generated_pages,
    repo=repo_for_cache,  # Token stripped
    provider=data.provider,
    model=data.model
)
```

### 2. Restrict CORS (required)

```python
# Replace wildcard with actual frontend origin
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### 3. Gate cache access for private repos (decision needed)

**Decision needed:**

- Option A: **Require token in header** — Cache read for private repos requires the same PAT (verified against the Git provider) to be presented in the request. Most secure, but adds latency for token verification.
- Option B: **Shared secret** — Cache endpoints require an `X-API-Key` header matching a server-side secret. Simpler but coarser access control.
- Option C: **Remove token from cache key path** — Mark cached entries as public/private, only serve private entries to authenticated callers.

### Files to change

1. `api/api.py` — Strip token in save_wiki_cache, restrict CORS, add auth to cache endpoints
2. Consider a migration script to strip tokens from existing cache files on disk

## Related

- I-1: PAT tokens also leaked in browser URLs — the two issues form a complete credential exposure chain

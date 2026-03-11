# I-1: Personal access tokens leaked in browser URLs

## Summary

**Context:** DeepWiki supports private repository analysis by accepting a Personal Access Token (PAT) from the user in the frontend form.

**Bug:** The frontend passes the PAT as a URL query parameter (`?token=...`) when navigating from the landing page to the repo analysis page, and rewrites the URL with the token on subsequent interactions.

**Actual vs. expected:** The PAT appears in the browser address bar and is persisted in browser history. Expected: tokens are never placed in URLs.

**Impact:** Credential exposure through browser history, shared links, screenshots, proxy logs, analytics, and Referer headers.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/page.tsx#L346-L350" />

```typescript
// Store tokens in query params if they exist
const params = new URLSearchParams();
if (accessToken) {
  params.append('token', accessToken);  // <-- BUG 🔴 PAT placed in URL query string
}
```

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/[owner]/[repo]/page.tsx#L216-L223" />

```typescript
// Token read back from URL on repo page load
```

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/[owner]/[repo]/page.tsx#L1642-L1649" />

```typescript
// URL rewritten with token again on subsequent navigation
```

## Evidence

### Exploit scenario

1. User enters a private repo URL and their GitHub PAT in the DeepWiki form
2. Frontend navigates to `https://deepwiki.example/acme/private-app?token=ghp_abc123...&type=github`
3. The URL is now in: browser history, address bar (screenshotable), any proxy/CDN logs
4. User shares the URL with a colleague ("check out this wiki page") — PAT is included
5. Colleague (or anyone with the URL) can use `ghp_abc123...` to access the private repository

### Additional leak vectors

- **Referer header:** If the page loads any external resources, the full URL (with token) is sent as the `Referer` header
- **Analytics/logging:** Any client-side analytics or error tracking captures the URL
- **Browser sync:** URL syncs across devices via browser profile

## Impact

- **Credential theft:** Anyone who obtains the URL gains the user's PAT with full repository access
- **Lateral movement:** GitHub PATs often have broad scope (all repos, not just one)
- **Persistence:** Browser history retains the URL long after the session ends

## Recommendation

Remove tokens from URLs entirely. Pass them via `sessionStorage` and request headers.

**Decision needed:**

- Option A: **sessionStorage + headers** — Store token in `sessionStorage` on the landing page, read it on the repo page, pass to backend via `Authorization` header. Simplest change, no backend session management needed.
- Option B: **Server-side sessions** — Landing page POSTs the token to the backend, which issues an httpOnly session cookie. More secure (token never in JS after initial POST) but requires backend session state.

### Suggested implementation (Option A)

```typescript
// page.tsx (landing page) — store token before navigation
if (accessToken) {
  sessionStorage.setItem('repo_token', accessToken);
}
// Navigate WITHOUT token in URL
router.push(`/${owner}/${repo}?type=${selectedPlatform}`);

// [owner]/[repo]/page.tsx — read from sessionStorage
const token = sessionStorage.getItem('repo_token');
// Use token in fetch headers, never in URL
```

### Files to change

1. `src/app/page.tsx` — Remove token from URL params, store in sessionStorage
2. `src/app/[owner]/[repo]/page.tsx` — Read token from sessionStorage instead of URL, remove URL rewrite logic
3. Any API calls that pass token as query param should use request headers instead

## Related

- I-2: Unauthenticated wiki cache also stores the token — fix both together

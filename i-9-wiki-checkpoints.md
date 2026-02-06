# I-9: Wiki generation lacks resumable checkpoints

## Summary

**Context:** Wiki generation can take a long time for larger repositories because each page is generated sequentially via streaming responses.

**Bug:** The workflow only saves cache once all pages are complete, so there is no resumable checkpoint if the process is interrupted.

**Actual vs. expected:** If the browser disconnects or an error occurs mid-way, the system restarts generation from scratch instead of resuming from already generated pages.

**Impact:** Long-running runs waste tokens and time, and users lose progress when a run fails.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/%5Bowner%5D/%5Brepo%5D/page.tsx#L1878-L1925" />

```typescript
if (!isLoading && !error && wikiStructure &&
    Object.keys(generatedPages).length > 0 &&
    Object.keys(generatedPages).length >= wikiStructure.pages.length &&
    !cacheLoadedSuccessfully.current) {
  ...
  await fetch(`/api/wiki_cache`, {
    method: 'POST',
    body: JSON.stringify(dataToCache),
  });
  // <-- BUG 🔴 cache persists only after all pages complete
}
```

## Evidence

### Example

1. Start wiki generation for a large repository with 10+ pages.
2. The browser closes or the WebSocket disconnects after generating 4 pages.
3. On reload, the cache is empty because it is only saved after all pages complete, so generation restarts from page 1.

## Impact

- **Reliability:** Long-running runs are fragile and waste tokens after mid-run failures.
- **User experience:** Users lose partial progress and wait longer for results.

## Recommendation

Persist checkpoints after each page (or after a batch of pages) and load partial progress from cache to resume work.

**Decision needed:**

- Option A: Save cache after every page generation (higher IO, simpler resume).
- Option B: Save cache after a configurable batch size (lower IO, but more work lost on failure).

### Suggested implementation (Option A)

```typescript
// After each page finishes
await fetch('/api/wiki_cache', { body: JSON.stringify({ ...generatedPages }) });
```

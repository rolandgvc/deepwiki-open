# Fix XML wiki structure parse error handling

## Summary

**Context:** Wiki structure generation asks the LLM to produce an XML `<wiki_structure>` block. The frontend parses this XML via `DOMParser` to extract pages and their associated file paths for subsequent content generation.

**Bug:** When `DOMParser` reports a parse error and produces zero pages, the code logs `"DOM parsing failed, trying regex fallback"` but no regex fallback is implemented. Execution continues with `pages = []`, silently delivering a blank wiki. File paths in `<file_path>` elements are accepted and passed to retrieval without validating that they exist in the repository.

**Actual vs. expected:**
- Actual: Full parse failure → blank wiki with misleading log and no LLM retry; invented file paths → retrieval returns nothing → hallucinated page content.
- Expected: Parse failure → retry LLM with error-feedback prompt; invalid file paths → excluded or flagged before reaching retrieval.

**Impact:** Users receive blank wikis with no error message when the LLM produces malformed XML. Pages with invented file paths generate hallucinated content that looks grounded. Quality is non-deterministic and undetectable.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/%5Bowner%5D/%5Brepo%5D/page.tsx#L956-L988" />

```typescript
// Check for parsing errors
const parseError = xmlDoc.querySelector('parsererror');
if (parseError) {
  // We'll continue anyway since the XML might still be usable
  // <-- NOTE: no retry, no user signal
}

// ...

if (parseError && (!pagesEls || pagesEls.length === 0)) {
  console.warn('DOM parsing failed, trying regex fallback');
  // <-- BUG: no regex fallback exists — execution falls through with pages = []
}

// pagesEls.forEach(...) — never runs if pagesEls is empty
// result: pages = [], wiki renders blank, no user notification
```

**File path validation — absent:**

```typescript
filePathEls.forEach(el => {
  if (el.textContent) filePaths.push(el.textContent);
  // <-- BUG: no check that el.textContent is a real file in the repo
});
```

## Evidence

### Full parse failure scenario

1. LLM returns slightly malformed XML (unclosed tag, illegal character, namespace issue).
2. `DOMParser.parseFromString()` returns a document with a `<parsererror>` element.
3. `pagesEls = xmlDoc.querySelectorAll('page')` returns 0 elements.
4. Code logs `"DOM parsing failed, trying regex fallback"` — no regex fallback runs.
5. `pages = []` — wiki renders with zero pages and no user-visible error.
6. No retry is sent to the LLM.

### Invented file path scenario

1. LLM generates a page with `<file_path>src/utils/nonexistent.ts</file_path>`.
2. Frontend accepts it; passes it to the wiki page content generation prompt.
3. RAG retrieval for `src/utils/nonexistent.ts` returns empty results.
4. LLM generates page content from model weights with no code context.
5. User receives a wiki page that appears grounded but is entirely hallucinated.

## Impact

- **Blank wikis:** Any LLM compliance failure on the XML schema silently produces a zero-page wiki with no user notification.
- **Hallucinated content:** Invented file paths propagate through retrieval, producing wiki pages with no actual code grounding.
- **Misleading logs:** The "trying regex fallback" log creates false confidence that the system has a recovery path when it does not.

## Recommendation

Two independent fixes needed.

**Fix 1 — Retry on parse failure:**

**Decision needed:**
- Option A: On full parse failure (parseError + 0 pages), re-fetch the wiki structure from the LLM with an error-feedback prompt that includes the XML error and asks for corrected output (up to 2 retries). Emit a user-visible notice if all retries fail.
- Option B: On full parse failure, surface an error to the user immediately ("Wiki structure generation failed — the model produced malformed XML. Please try again.") without retrying automatically.

Option A is recommended — model compliance is often recoverable with a single corrective prompt.

### Suggested implementation (Fix 1, Option A)

```typescript
// In generateWikiStructure or equivalent:
const MAX_XML_RETRIES = 2;

async function parseXmlWithRetry(
  responseText: string,
  retryFn: (errorHint: string) => Promise<string>,
  attempt = 0
): Promise<WikiPage[]> {
  const xmlMatch = responseText.match(/<wiki_structure>[\s\S]*?<\/wiki_structure>/m);
  if (!xmlMatch) throw new Error('No wiki_structure block in response');

  const parser = new DOMParser();
  const xmlDoc = parser.parseFromString(xmlMatch[0], 'text/xml');
  const parseError = xmlDoc.querySelector('parsererror');
  const pagesEls = xmlDoc.querySelectorAll('page');

  if (parseError && pagesEls.length === 0) {
    if (attempt >= MAX_XML_RETRIES) {
      throw new Error('XML parse failed after retries: ' + parseError.textContent);
    }
    const errorHint = parseError.textContent?.slice(0, 200) ?? 'parse error';
    const retryResponse = await retryFn(errorHint);
    return parseXmlWithRetry(retryResponse, retryFn, attempt + 1);
  }

  // existing page extraction logic...
  return extractPages(pagesEls);
}
```

**Fix 2 — Validate file paths:**

**Decision needed:**
- Option A: After successful parse, cross-reference each `file_path` against the list of files returned by `/local_repo/structure` or the repo's file tree API. Remove any page whose `filePaths` array contains zero valid paths.
- Option B: Soft validation — keep all pages, but mark pages with no validated file paths with a `lowConfidence` flag. Content generation for those pages adds a disclaimer to the LLM prompt noting that the file paths could not be verified.

Option B is lower risk since it doesn't discard pages; Option A gives cleaner output.

## Related

- Issue: https://app.introspection.dev/issues/019d5c2b-a687-761c-90ad-29eb160f0416
- Wiki page content generation: `src/app/[owner]/[repo]/page.tsx` — `generatePageContent` function

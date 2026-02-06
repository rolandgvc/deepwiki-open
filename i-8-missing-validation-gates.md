# I-8: Missing validation gates for retrieval and wiki outputs

## Summary

**Context:** The workflow retrieves repository context, generates a wiki structure, and then generates wiki pages from LLM outputs.

**Bug:** Retrieval and generation steps do not enforce deterministic gates or success criteria, so empty context and malformed outputs can still proceed.

**Actual vs. expected:** The system logs warnings and continues instead of halting or retrying when retrieval is empty or required XML fields are missing.

**Impact:** Users can receive incomplete or ungrounded wiki pages without any failure signal, and the workflow cannot reliably detect bad generations.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/websocket_wiki.py#L192-L240" />

```python
retrieved_documents = request_rag(rag_query, language=request.language)
if retrieved_documents and retrieved_documents[0].documents:
    ...
else:
    logger.warning("No documents retrieved from RAG")
    # <-- BUG 🔴 No gate or retry when retrieval is empty
```

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/src/app/%5Bowner%5D/%5Brepo%5D/page.tsx#L942-L1020" />

```typescript
const xmlMatch = responseText.match(/<wiki_structure>[\s\S]*?<\/wiki_structure>/m);
if (!xmlMatch) {
  throw new Error('No valid XML found in response');
}
...
pagesEls.forEach(pageEl => {
  ...
  pages.push({ id, title, content: '', filePaths, importance, relatedPages });
});
// <-- BUG 🔴 No validation of required fields, page counts, or filePaths
```

## Evidence

### Example

1. Retrieval returns zero documents for a query (empty context, or missing files).
2. The websocket handler logs a warning and continues to prompt generation.
3. The frontend accepts any XML with a `<wiki_structure>` wrapper even if required fields are missing or file paths are empty.

## Impact

- **Quality:** Wiki pages can be generated without grounding or required citations.
- **Reliability:** Failures are silent, making it hard to detect incorrect outputs.

## Recommendation

Add deterministic gates and schema validation between steps:

- Halt or retry if retrieval returns zero documents; surface a clear error message to the UI.
- Validate `wiki_structure` and generated page data against a strict schema (required fields, minimum page/file counts, valid file paths) before continuing.

**Decision needed:**

- Option A: Reject invalid outputs immediately and require a user retry.
- Option B: Automatically retry generation with a corrective prompt and capped attempts.

### Suggested implementation (Option B)

```typescript
// After parsing XML
validateWikiStructure(parsedStructure);
// If validation fails, retry generation with corrective prompt (max 2 attempts)
```

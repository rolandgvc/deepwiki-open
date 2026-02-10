# I-4: Retrieval failures silently downgrade to ungrounded answers

## Summary

**Context:** DeepWiki Chat retrieves code context from a FAISS index before generating answers.

**Bug:** When RAG retrieval fails (exception or no documents), the error is caught and logged but execution continues. The user receives an answer generated without any retrieved context.

**Actual vs. expected:** User gets a confident-sounding answer that appears grounded in the codebase but is actually hallucinated. Expected: user is informed when retrieval fails so they can judge answer reliability.

**Impact:** Users trust fabricated answers about repository code, undermining the core value of the RAG system.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/simple_chat.py#L191-L238" />

```python
try:
    retrieved_documents = request_rag(rag_query, language=request.language)
    if retrieved_documents and retrieved_documents[0].documents:
        # ... format context ...
    else:
        logger.warning("No documents retrieved from RAG")
        # <-- BUG 🔴 No user notification, continues silently
except Exception as e:
    logger.error(f"Error in RAG retrieval: {str(e)}")
    # Continue without RAG if there's an error
    # <-- BUG 🔴 Swallows error, user gets ungrounded answer
```

## Evidence

### Failure scenario

1. User asks "How does the authentication module work?" for a repository
2. FAISS retrieval fails (corrupted index, embedding mismatch, or exception)
3. Error logged server-side: `Error in RAG retrieval: ...`
4. `context_text` remains empty string
5. Model generates answer about authentication with no actual code context
6. User sees a confident, well-formatted answer and trusts it
7. Answer contains hallucinated function names, file paths, and logic

### Code path analysis

The same pattern exists in both handlers:
- `simple_chat.py` L233-235: catch → log → continue
- `websocket_wiki.py`: similar pattern for WebSocket streaming

No user-visible indicator distinguishes grounded from ungrounded responses.

## Impact

- **Trust:** Users cannot distinguish grounded answers from hallucinated ones
- **Correctness:** Hallucinated code explanations may lead to incorrect implementation decisions
- **Debugging:** When answers are wrong, users have no signal that retrieval failed — they may blame the model rather than the retrieval

## Recommendation

**Decision needed:**

- Option A: **Prefix warning** — When retrieval fails, prepend a visible warning to the response: "⚠️ I could not retrieve relevant code context. The following answer may not accurately reflect the repository."
- Option B: **Error response** — Return an error when retrieval fails instead of proceeding without context.
- Option C: **Metadata signal** — Add a `retrieval_status` field to the response for the frontend to display a warning badge.

Option A is recommended — it's the simplest and works regardless of frontend changes.

### Suggested implementation (Option A)

```python
retrieval_failed = False
try:
    retrieved_documents = request_rag(rag_query, language=request.language)
    if not retrieved_documents or not retrieved_documents[0].documents:
        retrieval_failed = True
except Exception as e:
    logger.error(f"Error in RAG retrieval: {str(e)}")
    retrieval_failed = True

# Later, when building the response:
if retrieval_failed:
    yield "⚠️ *Note: I could not retrieve relevant code context for this query. The following answer is based on general knowledge and may not accurately reflect the repository.*\n\n"
```

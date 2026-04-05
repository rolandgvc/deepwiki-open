# Fix silent RAG retrieval failure — hallucinated responses indistinguishable from grounded ones

## Summary

**Context:** Both chat paths (WebSocket and SSE) use FAISS-based RAG retrieval to ground LLM responses in repository code. When retrieval succeeds, the code context is injected into the prompt; when it fails, the response is generated from model weights alone.

**Bug:** When RAG retrieval throws an exception or returns empty results, both chat paths silently set `context_text = ""` and continue. An internal XML `<note>` tag is injected into the LLM prompt but is never forwarded to the user's streamed output. The user receives a response that looks visually identical to a grounded one.

**Actual vs. expected:**
- Actual: FAISS index unavailable → `logger.error(...)` + silent continue → user receives hallucinated response that looks normal.
- Expected: FAISS failure → user sees a brief inline warning that the response is not grounded in repository code.

**Impact:** Users asking about specific implementation details receive hallucinated answers when retrieval fails, with no signal they can act on. For multi-iteration deep research this compounds across turns.

## Where

**websocket_wiki.py**

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/websocket_wiki.py#L235-L244" />

```python
except Exception as e:
    logger.error(f"Error in RAG retrieval: {str(e)}")
    # Continue without RAG if there's an error
    # <-- BUG: context_text stays "" and execution continues normally

# ...

if context_text.strip():
    prompt += f"{CONTEXT_START}\n{context_text}\n{CONTEXT_END}\n\n"
else:
    prompt += "<note>Answering without retrieval augmentation.</note>\n\n"
    # <-- this <note> is only in the internal LLM prompt, never streamed to the user
```

**simple_chat.py** — identical pattern at lines 234–238 and 321–326.

## Evidence

### Failure scenario

1. FAISS index file is corrupted or the database file is missing after a failed indexing run.
2. `request_rag(rag_query)` raises `FileNotFoundError` or `RuntimeError`.
3. Exception is caught and swallowed: `logger.error(...); # Continue without RAG`.
4. `context_text = ""` — LLM prompt contains only `<note>Answering without retrieval augmentation.</note>`.
5. LLM generates a response from model weights, confidently citing code that may not exist in this repository.
6. Streamed output looks identical to a successful grounded response.

### Empty-result scenario (not an error, but same outcome)

1. Small repo with only a few files; query is specific enough that FAISS returns no documents above the similarity threshold.
2. `retrieved_documents[0].documents` is empty → `logger.warning("No documents retrieved from RAG")`.
3. Same silent path: `context_text = ""`, internal `<note>` only, no user signal.

Note: empty retrieval is sometimes expected (e.g., single-file repos). The fix must distinguish "retrieval failed with an error" from "retrieval succeeded but found nothing."

## Impact

- **Trust:** Users cannot distinguish grounded answers from hallucinated ones.
- **Deep research:** Failure compounds across iterations — 5 turns of hallucinated research produce a "Final Conclusion" with no code grounding.
- **Debugging:** Retrieval failures are invisible to users; only server logs reveal the cause.

## Recommendation

Emit a user-visible inline notice when retrieval fails with an **error** (exception path). Do not surface a notice for empty retrieval (that may be legitimate for small repos or broad queries).

**Decision needed:**
- Option A: Prepend a brief warning token to the streamed response when `retrieved_documents` raised an exception (e.g., `"⚠️ Code retrieval failed — this response may not reflect the repository.\n\n"`). Continue generating the response after the warning.
- Option B: Surface the retrieval error as a terminal stream event and stop generation. The user sees "Retrieval failed: {error}" and can retry. This is more conservative but breaks the UX for cases where a partial response is still useful.

Option A is recommended. It preserves the response while informing the user. Option B is appropriate if the team decides hallucinated responses are worse than no response.

**Do not** treat empty retrieval (the `else` path after `retrieved_documents[0].documents` is empty) as an error — this is a legitimate outcome for small repos.

### Suggested implementation (Option A)

```python
# api/websocket_wiki.py (and api/simple_chat.py — identical change)

rag_error = None
try:
    retrieved_documents = request_rag(rag_query, language=request.language)
    if retrieved_documents and retrieved_documents[0].documents:
        # ... existing context assembly ...
    else:
        logger.warning("No documents retrieved from RAG")
        # context_text stays "" — this is fine for empty results
except Exception as e:
    logger.error(f"Error in RAG retrieval: {str(e)}")
    rag_error = str(e)
    context_text = ""

# When building the streamed prompt:
if rag_error:
    # Stream a user-visible warning before the LLM response
    rag_warning = (
        "> ⚠️ Code retrieval was unavailable for this response. "
        "The answer is based on general model knowledge, not your repository.\n\n"
    )
    # For WebSocket: yield rag_warning to the stream before the LLM tokens
    # For SSE: include in the initial streamed chunk
```

The warning is Markdown blockquote syntax so it renders distinctively in the UI without requiring frontend changes.

## Related

- Issue: https://app.introspection.dev/issues/019d5c2b-d1d4-7096-9362-27db17e2aa9d
- Same pattern in `api/simple_chat.py:234-238` and `api/simple_chat.py:321-326`
- Related: wiki page content generation also calls RAG per page — consider applying the same pattern there

# I-3: RAG workflow lacks validation gates and checkpoints

## Summary

The chat workflow continues to generation even when retrieval fails, and it keeps conversation state only in memory. There are no explicit success/failure criteria or deterministic validation gates between retrieval and response streaming, which makes the workflow difficult to resume and prone to ungrounded answers.

## Where

- `api/websocket_wiki.py` (retrieval failure falls through to generation)
- `api/rag.py` (conversation memory stored only in-memory)

## Evidence

### Retrieval failures do not stop generation

`api/websocket_wiki.py` logs retrieval issues but continues without a gate or fallback policy.

```python
retrieved_documents = request_rag(rag_query, language=request.language)
if retrieved_documents and retrieved_documents[0].documents:
    ...
else:
    logger.warning("No documents retrieved from RAG")
# Errors are logged, but generation continues without validated context
```

### Conversation state is not checkpointed

`api/rag.py` stores dialog turns in an in-memory `CustomConversation`, which cannot be resumed after a server restart or failure.

```python
class Memory(adal.core.component.DataComponent):
    def __init__(self):
        self.current_conversation = CustomConversation()
```

## Impact

- Users can receive answers without validated retrieval context, increasing hallucination risk.
- Long-running sessions cannot resume after failures because state is not persisted.
- Debugging is harder because there are no explicit success/failure criteria to indicate when a step should halt or retry.

## Recommendation

Introduce explicit workflow gates and checkpointing:

1. **Step-level validation**: enforce minimum retrieval thresholds (e.g., top-k > 0) or structured error responses when retrieval fails.
2. **Success/failure criteria**: define clear terminal states (success, retry, fallback) and log them consistently.
3. **Checkpointing**: persist conversation state and retrieval metadata so sessions can resume after interruptions.
4. **Output validation**: add deterministic checks (schema or structure) before streaming responses.

**Decision needed:**

- What is the fallback policy when retrieval fails (abstain, retry with alternate query, or answer without context)?
- Where should checkpoints be stored (filesystem cache vs. database)?
- Should output validation block streaming or allow partial fallbacks?

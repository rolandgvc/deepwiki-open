# I-2: HTTP and WebSocket handlers duplicate entire chat pipeline

## Summary

**Context:** DeepWiki Chat serves responses via both HTTP (simple_chat.py, 751 lines) and WebSocket (websocket_wiki.py, 915 lines) endpoints.

**Bug:** Both handlers contain near-identical implementations of the entire chat workflow: RAG retrieval, prompt construction, provider selection, model initialization, streaming, and fallback logic. This duplication has already caused prompt drift.

**Actual vs. expected:** The WebSocket handler includes grounding instructions ("Strictly base answers ONLY on existing code or documents") that the HTTP handler lacks. Expected: identical behavior regardless of transport.

**Impact:** Users get different behavioral guarantees depending on connection method. Any prompt improvement or bug fix must be applied to both files independently.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/simple_chat.py#L1-L50" />
<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/websocket_wiki.py#L358-L399" />

## Evidence

### Duplication inventory

| Component | simple_chat.py | websocket_wiki.py |
|---|---|---|
| System prompt selection (4 variants) | ✅ | ✅ (with drift) |
| Provider model init (7 providers) | ✅ | ✅ |
| Response streaming (7 providers) | ✅ | ✅ |
| Token limit fallback (7 providers) | ✅ | ✅ |
| RAG retrieval + context formatting | ✅ | ✅ |
| Deep Research iteration logic | ✅ | ✅ |
| Conversation history processing | ✅ | ✅ |

### Drift already occurred

WebSocket (websocket_wiki.py L369-370):
```
- Strictly base answers ONLY on existing code or documents
- DO NOT speculate or invent citations.
```

HTTP (prompts.py SIMPLE_CHAT_SYSTEM_PROMPT): **Missing these lines.**

## Impact

- **User-facing:** HTTP users get ungrounded answers; WebSocket users get grounded answers
- **Maintenance:** Every fix requires manual replication across two ~800-line files
- **Risk:** Further drift is inevitable as each file evolves independently

## Recommendation

Extract shared logic into a common module.

**Decision needed:**

- Option A: Create a `ChatService` class encapsulating prompt construction, provider selection, streaming, and fallback logic. Both handlers call the service and handle only transport concerns.
- Option B: Consolidate on WebSocket transport only, with the HTTP endpoint acting as a thin adapter that opens a WebSocket connection internally.

### Suggested implementation (Option A)

```python
# api/chat_service.py
class ChatService:
    def build_prompt(self, mode, repo_info, context, history, language) -> str:
        """Shared prompt construction — single source of truth for all prompts."""
        ...

    def init_model(self, provider, model_name) -> LLMClient:
        """Provider-specific model initialization."""
        ...

    async def stream_response(self, model, prompt) -> AsyncIterator[str]:
        """Unified streaming with token limit fallback."""
        ...
```

Both handlers would then be ~50-100 lines of transport logic each.

## Related

- I-1: RAG grounding instructions (addresses the prompt content, this issue addresses the duplication that caused the drift)

# I-1: RAG system prompt lacks grounding and citation instructions

## Summary

**Context:** DeepWiki Chat is a RAG system that retrieves code context from repositories and generates answers using LLMs.

**Bug:** The core `RAG_SYSTEM_PROMPT` contains only formatting instructions but no grounding instructions — the model is never told to base answers on retrieved context, say "I don't know" when context is insufficient, or cite file paths.

**Actual vs. expected:** The model may ignore retrieved context and hallucinate plausible code explanations. Expected: answers grounded in retrieved documents with clear attribution.

**Impact:** Users receive confident-sounding answers about repository code that may be entirely fabricated.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/prompts.py#L4-L28" />

```python
RAG_SYSTEM_PROMPT = r"""
You are a code assistant which answers user questions on a Github Repo.
You will receive user query, relevant context, and past conversation history.
# <-- BUG 🔴 No instruction to ground answers in context
# <-- BUG 🔴 No "say I don't know" for insufficient context
# <-- BUG 🔴 No citation/file path reference requirements

LANGUAGE DETECTION AND RESPONSE:
...
FORMAT YOUR RESPONSE USING MARKDOWN:
...
```

Similarly, `SIMPLE_CHAT_SYSTEM_PROMPT` in prompts.py (L153-191) lacks grounding, while the identical prompt defined inline in websocket_wiki.py (L369-370) *does* include:
- "Strictly base answers ONLY on existing code or documents"
- "DO NOT speculate or invent citations."

## Evidence

### Inconsistency

| Prompt Location | Grounding Instructions |
|---|---|
| `prompts.py` → `RAG_SYSTEM_PROMPT` | ❌ None |
| `prompts.py` → `SIMPLE_CHAT_SYSTEM_PROMPT` | ❌ None |
| `websocket_wiki.py` inline SIMPLE_CHAT | ✅ "Strictly base answers ONLY on existing code" |

HTTP users get ungrounded behavior. WebSocket users get grounded behavior.

## Recommendation

Add grounding instructions to both prompts in `prompts.py`:

### RAG_SYSTEM_PROMPT additions

```python
GROUNDING RULES:
- Base your answer ONLY on the provided context documents
- If the context does not contain enough information to answer the question, say so clearly
- Reference specific file paths when citing code (e.g., "In `src/utils.py`...")
- Do not invent function names, file paths, or implementation details not present in the context
```

### SIMPLE_CHAT_SYSTEM_PROMPT additions

Add to the `<guidelines>` section:
```
- Strictly base answers ONLY on existing code or documents
- DO NOT speculate or invent citations
```

This aligns the HTTP handler behavior with the existing WebSocket handler behavior.

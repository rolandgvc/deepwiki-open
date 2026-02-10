# I-2: Duplicated prompt logic between HTTP and WebSocket handlers causes behavioral divergence

## Summary

**Context:** DeepWiki serves chat via two transport handlers — HTTP SSE (`simple_chat.py`, 751 lines) and WebSocket (`websocket_wiki.py`, 915 lines). Both handle the same core logic: prompt construction, provider selection, RAG retrieval, token limit fallback, and error handling.

**Bug:** `websocket_wiki.py` duplicates the entire handler logic and redefines all prompts inline instead of importing from `prompts.py`. The two copies have already diverged — the WebSocket version includes grounding instructions absent from the HTTP version.

**Actual vs. expected:** Users get different answer quality depending on which transport their client uses. Expected: identical behavior regardless of transport.

**Impact:** Users on WebSocket get grounding-aware responses; users on HTTP SSE get ungrounded responses that may hallucinate.

## Where

WebSocket handler inlines prompts (does NOT import from `prompts.py`):

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/websocket_wiki.py#L359-L399" />

```python
# websocket_wiki.py — inline prompt with grounding (lines 369-370)
system_prompt = f"""<role>
...
- Strictly base answers ONLY on existing code or documents
- DO NOT speculate or invent citations.   # <-- 🔴 Only exists in this inline copy
...
"""
```

HTTP handler imports from `prompts.py` (which lacks these grounding lines):

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/prompts.py#L153-L191" />

```python
# prompts.py — SIMPLE_CHAT_SYSTEM_PROMPT
# <-- 🔴 No "Strictly base answers ONLY on existing code or documents"
# <-- 🔴 No "DO NOT speculate or invent citations"
```

## Evidence

### Divergence inventory

| Feature | `simple_chat.py` (HTTP) | `websocket_wiki.py` (WS) |
|---------|------------------------|--------------------------|
| Prompt source | `from api.prompts import ...` | Inline (lines 266-399) |
| Grounding instructions | ❌ Missing | ✅ Lines 369-370 |
| Provider selection | Own implementation | Own implementation (duplicated) |
| RAG retrieval | Own implementation | Own implementation (duplicated) |
| Token fallback | Own implementation | Own implementation (duplicated) |
| File size | 751 lines | 915 lines |

### Import check

```bash
$ rg "from api.prompts import\|import.*prompts" api/websocket_wiki.py
# (no results — zero imports from prompts.py)
```

### Behavioral test

Same question, same repo, different transports:
- HTTP SSE endpoint → model may fabricate file paths (no grounding)
- WebSocket endpoint → model stays grounded in retrieved context

## Impact

- **User experience:** Inconsistent answer quality across the same product depending on client transport
- **Maintenance burden:** ~750+ lines of duplicated logic across two files. Any bug fix or feature must be manually replicated in both.
- **Drift acceleration:** With no shared module, the two handlers will continue to diverge as either one is modified independently.

## Recommendation

Extract the shared core logic into a common module. Both transport handlers should become thin wrappers.

**Decision needed:**

- Option A: **Extract shared module** — Create `api/chat_core.py` with prompt construction, provider dispatch, RAG retrieval, and streaming logic. Both handlers import and compose over it. Most thorough but larger refactor.
- Option B: **Import prompts only** — Have `websocket_wiki.py` import from `prompts.py` like `simple_chat.py` does. Fixes the prompt divergence quickly but leaves the rest of the logic duplicated.
- Option C: **Merge handlers** — Unify into a single handler that supports both transports. Cleanest long-term but may require significant restructuring.

### Suggested implementation (Option B — quick fix)

```python
# In websocket_wiki.py, replace ~140 lines of inline prompts with:
from api.prompts import (
    DEEP_RESEARCH_FIRST_ITERATION_PROMPT,
    DEEP_RESEARCH_FINAL_ITERATION_PROMPT,
    DEEP_RESEARCH_INTERMEDIATE_ITERATION_PROMPT,
    SIMPLE_CHAT_SYSTEM_PROMPT
)

# Then use .format() calls matching the pattern in simple_chat.py
```

This is the minimum fix for the behavioral divergence. Option A is recommended as a follow-up.

## Related

- I-1: RAG and chat prompts missing grounding instructions — the grounding gap discovered through this duplication
- Existing PRs in the repo ("Improve system prompts: add grounding and deduplicate" and "I-6: Extract shared logic") address overlapping concerns

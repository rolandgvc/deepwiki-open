# I-6: Code Duplication Between HTTP and WebSocket Handlers

## Summary

**Context:** DeepWiki has two chat endpoints — an HTTP streaming handler (`simple_chat.py`, 751 lines) and a WebSocket handler (`websocket_wiki.py`, 915 lines) — both performing the same RAG-augmented chat flow.

**Bug:** The two handlers duplicate all prompt construction, provider switching, and fallback logic with no shared abstractions. The inline prompt copies have already diverged.

**Actual vs. expected:** Users hitting different endpoints get different answer quality because the prompts differ. Bug fixes in one handler don't propagate to the other.

**Impact:** Root cause of prompt inconsistency issues (I-3, I-4). Will compound as providers or features are added.

## Where

`api/simple_chat.py` imports shared prompts:

```python
from api.prompts import (
    DEEP_RESEARCH_FIRST_ITERATION_PROMPT,
    DEEP_RESEARCH_FINAL_ITERATION_PROMPT,
    DEEP_RESEARCH_INTERMEDIATE_ITERATION_PROMPT,
    SIMPLE_CHAT_SYSTEM_PROMPT
)
```

`api/websocket_wiki.py` does **not** import from `prompts.py` — all prompts are duplicated inline (lines 266-399). The websocket version adds grounding rules that the HTTP handler lacks:

```python
# websocket_wiki.py line 369-370 (NOT in simple_chat.py or prompts.py):
- Strictly base answers ONLY on existing code or documents
- DO NOT speculate or invent citations.
```

## Evidence

### Divergence examples

| Feature | simple_chat.py | websocket_wiki.py |
|---------|---------------|-------------------|
| Prompt source | Imports from `prompts.py` | Inline duplicates (lines 266-399) |
| Grounding rules | **Missing** | Present (line 369-370) |
| Provider switching | Lines ~330-500 | Lines ~440-620, plus ~730-900 for fallback |
| No-context fallback | Line 326 | Line 436 + line 731 (token-limit) |

### Scale of duplication

The 7-provider switching logic (ollama, openrouter, openai, bedrock, azure, dashscope, google) appears in **4 places**:
1. `simple_chat.py` — primary path
2. `simple_chat.py` — deep research path
3. `websocket_wiki.py` — primary path
4. `websocket_wiki.py` — token-limit fallback path

Each is a ~100-line if/elif chain with subtle differences (e.g., Ollama chunk parsing differs between files).

## Recommendation

**Decision needed:**

### Option A: Extract shared modules (recommended)

Create two new modules that both handlers import:

1. **`prompt_builder.py`** — Constructs prompts from parameters:
   ```python
   def build_chat_prompt(
       system_prompt: str,
       query: str,
       context_text: str = "",
       conversation_history: str = "",
       file_content: str = "",
       provider: str = "openai"
   ) -> str:
       ...
   ```

2. **`provider_client.py`** — Encapsulates provider switching and streaming:
   ```python
   async def stream_completion(
       provider: str,
       model: str,
       prompt: str,
       model_config: dict
   ) -> AsyncGenerator[str, None]:
       ...
   ```

3. Remove inline prompts from `websocket_wiki.py` and use `prompts.py` exclusively.

**Pros:** Lower risk, incremental, doesn't change transport architecture.
**Cons:** Two handler files still exist, but they become thin wrappers.

### Option B: Merge into single handler

Unify into a single chat handler that supports both HTTP and WebSocket transports.

**Pros:** Single source of truth for all logic.
**Cons:** Higher risk, more complex transport abstraction.

## Related

- I-3: RAG prompt lacks grounding (root cause: prompts not shared)
- I-4: Contradictory grounding on fallback (root cause: inline prompt diverged from template)

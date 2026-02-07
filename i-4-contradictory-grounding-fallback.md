# I-4: Contradictory Grounding Instruction Undermined by Silent No-Context Fallback

## Summary

**Context:** The websocket and HTTP chat handlers build prompts with a strict grounding instruction, then fall back to answering without RAG context when retrieval fails or input exceeds token limits.

**Bug:** The system prompt says "Strictly base answers ONLY on existing code or documents" but the fallback path provides no code or documents, creating a direct contradiction.

**Actual vs. expected:** The model receives conflicting instructions — "only use code" + "no code available" — leading to either refusal or ungrounded hallucination. Users see no indication the response is ungrounded.

**Impact:** Users cannot distinguish grounded answers from hallucinated ones when the system silently falls back.

## Where

The strict grounding instruction in `api/websocket_wiki.py` lines 369-370:

```python
- Strictly base answers ONLY on existing code or documents
- DO NOT speculate or invent citations.
```

The no-context fallback at lines 431-436:

```python
if context_text.strip():
    prompt += f"{CONTEXT_START}\n{context_text}\n{CONTEXT_END}\n\n"
else:
    logger.info("No context available from RAG")
    prompt += "<note>Answering without retrieval augmentation.</note>\n\n"
    # <-- BUG 🔴 System prompt still says "ONLY on existing code" but no code is provided
```

Same pattern in `api/simple_chat.py` lines 318-326 and the token-limit fallback in `websocket_wiki.py` line ~731.

## Evidence

### Three fallback paths with the same contradiction

1. **websocket_wiki.py:436** — RAG returns empty context
2. **simple_chat.py:326** — identical empty-context fallback
3. **websocket_wiki.py:731** — token limit exceeded, context stripped entirely

In all three cases, the system prompt's strict grounding rule remains active while no grounding context is available.

### Behavioral consequence

When no context is available, the model receives:
- System: "Strictly base answers ONLY on existing code"
- User note: "Answering without retrieval augmentation"

This forces the model into one of two failure modes:
- **Refusal**: Model follows the strict rule and refuses to answer
- **Hallucination**: Model ignores the note and invents code details

Neither outcome is useful, and the user sees no indication of what happened.

## Recommendation

**Decision needed:**

- **Option A: Swap prompt on fallback** — When falling back to no-context mode, use a different system prompt that removes the strict grounding instruction and adds a disclaimer:
  ```python
  if not context_text.strip():
      system_prompt = NO_CONTEXT_SYSTEM_PROMPT  # Different prompt without grounding rules
      prompt += "<note>No repository context was retrieved. Answering from general knowledge — verify against actual code.</note>\n\n"
  ```

- **Option B: Refuse and explain** — When no context is available, return a structured message explaining that retrieval failed and suggest the user rephrase or check indexing:
  ```python
  if not context_text.strip():
      yield "I couldn't find relevant code context for this question. Please check that the repository is indexed, or try rephrasing your question."
      return
  ```

- **Option C: Parameterize grounding** — Use shared prompt templates from `prompts.py` and conditionally include grounding rules based on whether context is available. This also addresses the code duplication issue (see I-5).

## Related

- I-3: RAG system prompt lacks grounding instructions (the shared template in `prompts.py`)
- I-5: Code duplication between HTTP and WebSocket handlers (root cause of diverged prompts)

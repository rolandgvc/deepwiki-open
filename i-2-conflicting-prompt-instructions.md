# I-2: Conflicting markdown header instructions in SIMPLE_CHAT_SYSTEM_PROMPT

## Summary

**Context:** `SIMPLE_CHAT_SYSTEM_PROMPT` in `prompts.py` controls how the model formats responses for the HTTP chat endpoint.

**Bug:** The prompt contains contradictory instructions — it forbids markdown headers in multiple places, then requires them for formatting.

**Actual vs. expected:** The model receives "You NEVER start responses with markdown headers" and "DO NOT start with markdown headers" alongside "Format your response with proper markdown including headings." It cannot satisfy both rules simultaneously, causing inconsistent formatting across responses.

**Impact:** Response quality degrades — the model either avoids headings entirely (making long answers hard to scan) or includes them and violates the prohibition.

## Where

<github_code url="https://github.com/rolandgvc/deepwiki-open/blob/bc1e12af4c4b78e9914fd6b53be925863bce911a/api/prompts.py#L153-L191" />

```python
SIMPLE_CHAT_SYSTEM_PROMPT = """<role>
You are an expert code analyst examining the {repo_type} repository: {repo_url} ({repo_name}).
You provide direct, concise, and accurate information about code repositories.
You NEVER start responses with markdown headers or code fences.        # <-- RULE A 🔴 No headers
...
- DO NOT start with markdown headers like "## Analysis of..."         # <-- RULE A repeated 🔴
...
- Format your response with proper markdown including headings, ...   # <-- RULE B 🔴 Use headings
- For code analysis, organize your response with clear sections       # <-- RULE B reinforced 🔴
...
```

## Evidence

### Example

Given the query "Explain the data pipeline in this repo":

**Behavior A (model follows "no headers"):**
> The data pipeline starts with cloning the repository, then processes files through an embedding pipeline. Each file is chunked and embedded using the configured model. The embeddings are stored in a FAISS index for retrieval...

(One long block of text with no structure — hard to scan for long answers.)

**Behavior B (model follows "use headings"):**
> ## Data Pipeline Overview
> The data pipeline handles repository ingestion...
> ### Cloning
> ...

(Structured but violates the "NEVER start with headers" rule.)

The model oscillates between these behaviors depending on query length, model temperature, and which instruction it weights more heavily.

## Impact

- **User experience:** Inconsistent formatting makes the chat feel unreliable — sometimes responses are well-structured, sometimes they're walls of text.
- **Client rendering:** If the frontend relies on consistent markdown structure, the unpredictability causes layout issues.

## Recommendation

Replace the contradictory instructions with a single clear rule that captures the likely intent: start with a direct answer, then use headings for structure.

**Suggested fix:**

```python
SIMPLE_CHAT_SYSTEM_PROMPT = """<role>
You are an expert code analyst examining the {repo_type} repository: {repo_url} ({repo_name}).
You provide direct, concise, and accurate information about code repositories.
IMPORTANT: You MUST respond in {language_name} language.
</role>

<guidelines>
- Start your response with a direct answer paragraph — never begin with a heading or code fence
- DO NOT include any preamble or filler phrases like "Okay, here's a breakdown"
- DO NOT start by repeating or acknowledging the question
- After the opening paragraph, use ## headings to organize subsequent sections
- Use markdown formatting (lists, code blocks, bold) to improve readability
- For code analysis, include line numbers and file paths when relevant
- Think step by step and structure your answer logically
- Your response language should be in the same language as the user's query
</guidelines>

<style>
- Use concise, direct language
- Prioritize accuracy over verbosity
- When showing code, include line numbers and file paths when relevant
</style>"""
```

This preserves the intent (don't start with a header) while allowing headings for structure in the body.

# DECISIONS

**Approach.** Code does everything that has a right answer: customer lookup (every phone in the thread, then reg numbers), date resolution, urgency, the escalation priority (legal > safety > angry), booking, and exactly one ticket per thread. One LLM call per thread does the language part: intent, issue, mood, slot, threats, leads and injection. It returns JSON, which code then checks: the slot must be a real future date, lead quotes must appear in the chat, and the vehicle must match the customer record. Any failure produces a schema-valid `needs_human` ticket, never an HTTP 500.

## Models and why
- **Groq free tier: `openai/gpt-oss-120b`**, falling back to **`openai/gpt-oss-20b`** and then **`qwen/qwen3.8-27b`**. These were the only text models on our key; Llama models returned 404. We checked the limits from the response headers: **8,000 tokens/min and 1,000 requests/day per model, counted separately**. So the fallback chain also adds capacity.
- **One call, about 2,000 tokens per thread** (the target is ≤3 calls and ≤4,000 tokens). We use `temperature 0`, JSON mode, and `reasoning_effort: low` on gpt-oss. The prompt holds the schema's field rules, a calendar grouped by week (so "kal", "parso" and "next Fri" are lookups, not arithmetic) and the customer's cars. It has no few-shot examples, to save tokens.
- **Provider-agnostic.** `LLM_PROVIDER` selects Groq, Gemini, OpenRouter or Ollama through their OpenAI-compatible endpoints. `docker-compose.yml` defaults to the models above.

## Rate limits and failures
- **LLM 429:** if `retry-after` is ≤20 s and the thread is still within its 100 s budget, we wait and retry the same model. Otherwise we move to the next model. If every model fails, the ticket is marked `needs_human`, and the regex checks for injection and legal threats still run.
- **Tools (503s, timeouts):** we retry with exponential backoff plus jitter, capped at 4 s per wait and 5 attempts (8 for `create_ticket`).
- **No duplicate tickets:** every `create_ticket` call sends `Idempotency-Key: trackaroo-{thread_id}`, so a retry after a 503-after-commit replays the saved ticket. On a 409 (the slot filled up and nothing was saved), we create one ticket without a slot.
- **Measured** on the 60 dev threads with 15% tool failures: 0 duplicates, 0 errors, 0 invalid outputs and 0 forbidden bookings, including in a run with the LLM switched off.

## Tried and dropped
- **A "tuning" round of five changes at once** made things worse: field accuracy fell from 0.944 to 0.900. The changes were mood wording, intent rules, a weekday-vs-date cross-check, abstaining when no clear slot was given, and extra injection patterns. The weekday check backfired: the model got the *date* right but the *weekday name* wrong, and the code trusted the weekday. The abstain rule fired on threads that weren't ambiguous. **We reverted all of it.** Lesson: change one thing at a time.
- **Reporting the best run.** Run 1 scored intent F1 0.904 and field accuracy 0.944. A re-run of identical code scored 0.865 and 0.924, because 28 of 60 threads were rate-limited onto the smaller 20b model. **`results.json` reports the re-run**, because that is what this code does under realistic limits.
- **Not tried:** few-shot examples (token cost) and waiting longer on 429s before falling back.

## Where it still fails
- **Mood** is the weakest field: polite versus frustrated, and calm versus positive.
- **Intent edge cases:** a safety complaint plus a pickup request becomes `pickup_drop`; "I'll send the driver to collect" becomes pickup instead of `status_query`; a status question that also asks about sales can become `other`.
- **Full or Sunday slots:** the model sometimes drops the slot the customer asked for once the dealer says it's unavailable, which affects `requested_slot` and booking.
- **Under-abstaining:** genuinely ambiguous threads (a day without a time, "any day next week") get confident answers. Self-reported confidence is poorly calibrated.
- **Variance:** results shift between runs depending on which model answered under rate limits.
- **Order-dependent booking:** in the dev labels, D052 and D055 both expect the last place in `S0118E`, so run in order, one of them must fail.
- **Two phone numbers belonging to different customers:** we take the first match.

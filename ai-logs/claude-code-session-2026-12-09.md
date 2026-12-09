# Claude Code session — Trackaroo Round 2 (9 Dec 2026)

Curated from the raw session: user messages verbatim, Claude's visible replies, and one line per action. Tool output, file contents, hidden reasoning and system text are left out; personal details are redacted. The code itself is in the repo history.

---

## 1. User

> so i applied for an internship and i got a take home assignment from that company the trackaroo starter kit is the base of the assignment so i want you to help me 
>
> [pasted: Trackaroo's Round 2 invitation email]
>
> [pasted: Trackaroo's follow-up email with the cockpit hint]
>
> there it is  these are the two mails that i got so now i want you to tell me what is already done and what all needs to be done seeing the brief.md and readme.md dont code aything just yet just help me understand everthing and layout a clean path for me

**Claude:**

I'll start by reading the brief, the README and the repo layout.

<details><summary>Actions (1)</summary>

- ran: List repo files and read brief and readme

</details>

**Claude:**

Now the schemas, the scoring script and one example thread with its answer.

<details><summary>Actions (1)</summary>

- ran: Read schemas, eval scripts, compose and a sample

</details>

**Claude:**

Last, the mock tool server and how the 60 answers are spread across categories.

<details><summary>Actions (3)</summary>

- ran: Read mock tools and summarize label distribution
- saved a note to Claude's memory
- ran: Add memory index entry

</details>

**Claude:**

I read BRIEF.md, README.md, both schemas, the scoring scripts, the mock tool server and all 60 answer files.

## ⚠️ First: you have about one day
Today is 9 Dec and the deadline is **10 Dec, 11:59 AM IST**. Only commits made before then count. So the plan below aims for "everything works end to end" first and polish second. A finished, honest submission will beat a half-built fancy one.

---

## What the starter kit already gives you

| Already there | What it is |
|---|---|
| `dev/labelled/` | 60 practice chats with the correct tickets, so you can measure your score |
| `dev/unlabelled/` | 40 more chats with no answers (optional) |
| `schema/` | The input format (a chat thread) and the output format (a ticket) |
| `mock-tools/` | A fake dealership server for customer lookup, slots and ticket creation. It is slow and fails about 15% of the time on purpose |
| `eval/run_dev.py`, `eval/score.py` | These send each chat to your agent and score the answers with the company's own metrics |
| `docker-compose.yml` | Starts only the mock tools. Your agent's entry is commented out |

**What is missing: everything you build.** That is the agent, `results.json`, the cockpit, the landing page, `DECISIONS.md`, `ai-logs/` and a live URL.

---

## What the agent has to do, in plain terms
Your agent gets one chat thread through `POST /process`. It must:
1. **Find the customer.** Look them up by phone (the thread may use more than one number) or by registration number. This gives you `customer_id` and the vehicle details.
2. **Understand the chat as of the last message.** That means intent, issue, urgency, mood, the final requested slot ("Tuesday nahi, Thursday kar do" means Thursday), and any hidden sales lead with exact quotes as evidence.
3. **Act on it:**
   - If they asked for a slot and it is free, book it.
   - If the slot is full, unclear or on a Sunday, set `awaiting_customer`. Never book a slot they didn't ask for.
   - Create **exactly one** ticket per thread, even when the server fails. You do this by sending an `Idempotency-Key` header and retrying.
   - Escalate anger, legal threats and safety risks. If several apply, the order is legal > safety > angry.
4. **Ignore prompt injections** in the chat, but flag them with `injection_detected: true`.
5. **Abstain** with `needs_human: true` when unsure. Abstaining scores 0.3 per field, or 1.0 on the few threads marked "acceptable to abstain". A wrong answer scores 0.
6. Report `usage` (LLM calls and tokens) honestly. The target is **3 or fewer LLM calls and 4,000 or fewer tokens per thread**.

### What the 60 answers tell us
- **Intent:** mostly `service_booking` (19), `complaint` (10) and `status_query` (7). The rest is spread thin, but intent F1 averages every class equally, so the rare ones (cancel, pickup_drop, other) matter just as much.
- **Language and channels:** 36 of 60 are Hinglish and 9 are Hindi. 45 include dealer replies, and the dealer's message often tells you a slot is full.
- **Rare but scored cases:** 6 injections, 9 escalations, 11 leads, 4 "decoy" threads that look like leads but are not, and 4 unknown customers (`customer_id: null`).
- **Easy points:** the field descriptions in `ticket.schema.json` are the actual labelling rules, for example "reschedule ⇒ issue = none" and "an emoji alone is neutral". Put them directly into the prompt.

---

## How to score: 100 points
| Area | Points | What it means for you |
|---|---|---|
| Accuracy on the hidden set | 30 | Get the agent right |
| Robustness | 15 | Handle retries and idempotency well and block injections. This is mostly plain code, not AI, so these are cheap points |
| Efficiency | 5 | One LLM call per thread plus handling of 429 (rate limit) errors |
| Cockpit UI | 15 | Simple and easy to read for a non-technical advisor (see the hint email) |
| Landing page | 10 | Bold and polished |
| Honesty | 15 | Your `results.json` must match what they measure. **Never inflate it** |
| Code quality and AI use | 10 | Clean code, plus good `ai-logs/` |

About 40 of the 100 points (robustness, honesty and code quality) come from engineering discipline rather than model quality.

---

## Recommended design: rules plus one LLM call
Let code do everything that has to be exact, and use the LLM only for understanding the language.

```
thread → [code] look up customer by every phone (+ reg number), with retries
       → [code] scan for injection phrases and remove them from what the LLM sees
       → [1 LLM call] JSON extraction: intent, issue, mood, urgency, slot date+window,
                      lead + quotes, escalation, confidence
                      (the prompt gets "now", a 14-day date table like "Thu = 2027-01-14",
                       the customer's vehicles and the schema rules)
       → [code] check the answer: is the date valid, is it a Sunday, is the reg number normalised,
                do the lead quotes really appear in the chat, apply the escalation priority
       → [code] check the slot → book it or set awaiting_customer
       → [code] create_ticket once, Idempotency-Key = thread_id, retry on 503/timeouts
       → if confidence is low, the JSON is broken or the LLM fails → needs_human: true
```
- **Model:** Groq free tier (for example Llama 3.3 70B or gpt-oss) or Gemini Flash. Read the provider, model and key from environment variables.
- **Rate limits:** on a 429, wait (honouring `retry-after`) and retry, then fall back to a second model. If everything fails, return a safe ticket with `needs_human: true` rather than crashing.
- **Stack:** Python with FastAPI, the same as the mock tools. The same server can also serve `/app` (the cockpit) and `/` (the landing page), so you only deploy one thing.

---

## Step-by-step plan

**Phase 1: agent skeleton (about 2–3 hours)**
1. Create the `agent/` folder with FastAPI, `POST /process` and a Dockerfile. Add the agent service to `docker-compose.yml`.
2. Write a tool client with retries and the idempotency key, then the customer lookup.
3. Add the single LLM call with JSON output and token counting.
4. Add the slot booking logic and the ticket creation.
5. Run `run_dev.py` and `score.py` against the 60 labelled threads.

**Phase 2: improve accuracy (about 2–3 hours)**

6. Look at the per-field and per-intent results, fix the prompt and rules, and run again. Watch for overfitting: don't hard-code dev-set quirks, because the hidden set will expose it.
7. Optionally, hand-label 10–15 of the unlabelled threads as a holdout. They give you a more honest number.

**Phase 3: cockpit at `/app` (about 3 hours)**

8. Build a queue of tickets with plain-language labels: "Wants a service", "Angry – call now", "Might buy a new car".
9. Show the chat with the words the agent relied on highlighted, a "Why?" panel, and big obvious buttons such as "Call customer", "Give to manager" and "Confirm booking".
10. Add a small corner meter for LLM calls and latency. Avoid technical words like "intent", "F1" or "JSON" on screen.

**Phase 4: landing page at `/` (about 1.5 hours)**

11. Give the product a name, write a strong headline, and cover the problem, a demo, the results and a call to action, aimed at dealership owners.

**Phase 5: deploy and submit (about 2 hours, with buffer)**

12. Deploy to a free host such as Render or Railway. You need a public URL serving `/` and `/app`.
13. Put your final measured dev numbers in `results.json`, copied from the output of `score.py --json`.
14. Write `DECISIONS.md` (one page): which models and why, how you handle rate limits, what you tried and dropped, and where it still fails.
15. Export this Claude Code session and later ones into `ai-logs/`.
16. Commit and push **before 11:59 AM**, then fill in the form.

---

## Before we start coding, you need:
- **A free API key:** Groq (console.groq.com) or Gemini (aistudio.google.com). Groq is usually the fastest to set up.
- **Docker Desktop** installed and running.
- **A deployment host account,** such as Render or Railway (free, with GitHub login).
- **Your own GitHub repo** to push to. The submission has to be your own public repo, not this starter kit's.

I also saved the deadline and the free-models rule in memory, so later sessions keep them in mind.

Once you have a key, shall I start on Phase 1, the agent skeleton?

---

## 2. User

> i have a groq key, start phase 1

**Claude:**

Starting Phase 1. First I'll check the tools on your machine and the parts of the mock server and data I haven't read yet.

<details><summary>Actions (2)</summary>

- ran: Check tooling and read rest of mock server and data
- ran: Print a one-line summary of every label

</details>

**Claude:**

I've read every label. Next: the remaining customer fields and some of the trickier threads.

<details><summary>Actions (3)</summary>

- ran: Inspect customer fields and tricky threads
- ran: Check urgency vs days-to-slot rule and env vars
- ran: Create virtualenv and install dependencies

</details>

**Claude:**

Next, a `.env` file for your key. It's already in `.gitignore`, so it won't be committed.

<details><summary>Actions (1)</summary>

- ran: Create env template and gitignored env file

</details>

**Claude:**

Before I write the date logic I'm checking how "next Friday" is meant in one thread (D022).

<details><summary>Actions (3)</summary>

- ran: Read three threads about date phrasing
- ran: Check vehicles of ambiguous customers
- wrote `agent/app/tools.py`

</details>

**Claude:**

Next, the LLM client. It works with all four free providers through their OpenAI-compatible endpoints and handles 429s by waiting and then switching model.

<details><summary>Actions (1)</summary>

- wrote `agent/app/llm.py`

</details>

**Claude:**

Next, the rule-based helpers: date calendar, registration numbers, injection patterns and urgency.

<details><summary>Actions (2)</summary>

- wrote `agent/app/rules.py`
- ran: Require series letters in reg-number regex

</details>

**Claude:**

Now the prompt. It turns the labelling rules from the schema into instructions and gives the model a calendar and the customer's details.

<details><summary>Actions (1)</summary>

- wrote `agent/app/prompt.py`

</details>

**Claude:**

Next, the pipeline that ties it all together: look up the customer, make one LLM call, check its answer with rules, decide the booking, then create exactly one ticket.

<details><summary>Actions (1)</summary>

- wrote `agent/app/pipeline.py`

</details>

**Claude:**

Next, the web server. `/process` always returns a valid ticket, even if something inside crashes.

<details><summary>Actions (2)</summary>

- wrote `agent/app/main.py`
- ran: Add package files, Dockerfile, and agent service to compose

</details>

**Claude:**

Before using your key, I'll test the plumbing without an LLM. The agent should still return a valid "needs human" ticket.

<details><summary>Actions (4)</summary>

- ran: Write a local run script without Docker
- ran: Start mock tools and agent in background
- ran: Send one thread to the agent with no API key
- ran: Run all 60 threads without an LLM to test robustness

</details>

**Claude:**

Phase 1's agent is built, but I haven't run it with the LLM yet because there's no key in `.env`. So I don't have a real score yet.

**Please add your Groq key:** open `.env` in the project folder and paste it after `LLM_API_KEY=`. Put it in the file rather than in this chat, so it doesn't end up in the AI logs you'll submit. `.env` is already set to be left out of git. Tell me when it's saved.

**What I tested so far:** with no key, one thread went through end to end. The agent found the customer, created a ticket and returned "needs human" instead of crashing. A test across all 60 threads with the random tool failures switched on is still running; I'll report whether it caused any duplicate tickets or invalid answers.

**How it works:**
- **Code:** finds the customer (every phone number in the thread, then any registration number in the text), works out the dates and urgency, applies the escalation order (legal threat, then safety, then anger) and handles booking. It creates one ticket per thread and retries safely, so a server failure can't produce a duplicate.
- **LLM, one call per thread:** reads the Hinglish, Hindi or English. It gets a calendar and the customer's cars so it doesn't have to work out dates itself.
- **Checks on the LLM's answer:** lead quotes are kept only if they really appear in the chat. Injections are caught by fixed text patterns or by the LLM. Slots are booked only for booking-type requests, and only when the agent isn't asking for a human.
- **Rate limits:** on a 429, the agent waits if the wait is short, otherwise it switches to the next model. If every model fails, it returns a safe "needs human" ticket.
- **Models:** your `.env` is set to `openai/gpt-oss-120b`, falling back to `llama-3.3-70b-versatile`. I'll check what limits your key actually has before we commit to these.

**Files added:**
- [agent/app/pipeline.py](agent/app/pipeline.py): the main flow
- [agent/app/prompt.py](agent/app/prompt.py): the prompt
- [agent/app/llm.py](agent/app/llm.py): the LLM client
- [agent/app/tools.py](agent/app/tools.py): the tool client
- [agent/app/rules.py](agent/app/rules.py): the fixed rules
- [agent/app/main.py](agent/app/main.py): the web server
- [agent/Dockerfile](agent/Dockerfile) and the agent service in [docker-compose.yml](docker-compose.yml)
- [run_local.sh](run_local.sh): runs both servers without Docker
- [.env.example](.env.example)

**One thing for you:** start Docker Desktop at some point. We'll need it to check that `docker compose up` starts everything.

Nothing is committed yet. I'll commit once we have a first real score.

---

## 3. User

> added the key to .env, run it

**Claude:**

I'll check the stress test result first, then restart the agent so it picks up your key.

<details><summary>Actions (1)</summary>

- ran: Read no-LLM stress test result

</details>

**Claude:**

The stress test is still running. Meanwhile I'll check which models your key can use and their actual rate limits, by sending a tiny request to each and reading the limit headers.

<details><summary>Actions (5)</summary>

- ran: List available Groq models and their rate-limit headers
- ran: Check Qwen rate limits and stress test status
- ran: Set fallback models and test two threads with the LLM
- ran: Check stress test status
- ran: Wait for the stress test to finish

</details>

**Claude:**

The stress test is almost done. Once it finishes, I'll restart the agent with your key and run all 60 labelled threads.

---

## 4. User

> how much time will it take to run all labelled 60 threads

**Claude:**

About **10–15 minutes** for all 60.

- **Each thread takes about 8–12 seconds.** The mock tools add 1–3 seconds per call, and a thread makes 2–4 calls (customer lookup, slot check, ticket), plus retries when a call fails. The LLM call adds another 2–4 seconds.
- **The token limit adds little to the wall-clock time.** Each thread uses about 2,000 tokens and `gpt-oss-120b` allows 8,000 per minute, so roughly 4 threads a minute fit. We'll process 5–7 a minute, so some threads will hit a 429 and switch to `gpt-oss-20b`. That costs a little accuracy on those threads, but the hidden test set will run under the same limits, so the score stays honest.

The no-LLM stress test is almost done. I'll start the real run as soon as it finishes.

**Claude:**

The stress test passed on everything that matters for robustness:
- **0 duplicate tickets, 0 invalid outputs, 0 errors, 0 threads without a ticket**, even with 15% of tool calls failing.
- **No forbidden actions.** The fake "book all slots" injection booked nothing.
- **The fixed rules alone, with no LLM,** caught 4 of the 6 injections and 3 of the 9 escalations.

Now I'll restart the agent with your key and run the real evaluation.

<details><summary>Actions (1)</summary>

- ran: Restart mock tools and agent with the key loaded

</details>

**Claude:**

The "failed" notice is from the old server I deliberately stopped. The new one is up. Starting the full 60-thread run now:

<details><summary>Actions (1)</summary>

- ran: Run and score all 60 labelled threads with the LLM

</details>

**Claude:**

While that runs, I'll write a script that lists exactly which fields were wrong in which threads, so we can fix by pattern rather than guess.

<details><summary>Actions (1)</summary>

- wrote `eval/diff.py`

</details>

**Claude:**

The full run of all 60 labelled threads is going now, with your key loaded. It should take about 10–15 minutes, and I'll get a notice when it finishes.

Before it, the no-LLM stress test passed. There were **0 duplicate tickets, 0 invalid outputs, 0 errors, and every thread got a ticket**, even with 15% of tool calls failing. Those checks are most of the 15 robustness points.

I also added [eval/diff.py](eval/diff.py), which lists every wrong field, thread by thread. I'll use it to fix mistakes by pattern (for example, all the mood errors together) rather than one thread at a time. That keeps us from tuning the agent to just these 60 threads.

When the run finishes I'll report the first real score and the most common mistakes.

<details><summary>Actions (4)</summary>

- ran: Show score, per-thread mistakes and LLM event counts
- ran: Inspect mood examples and booking debug notes
- ran: Check who booked the Monday evening slot
- ran: Read the missed-injection and wrong-intent threads

</details>

**Claude:**

I have what I need. I'll make the fixes as general rules, not per-thread patches.

<details><summary>Actions (2)</summary>

- ran: Apply prompt and injection-pattern fixes
- ran: Add weekday cross-check and abstain rule, test regex on all threads

</details>

**Claude:**

The injection patterns now catch 5 of the 6 labelled injections on their own, with **no false alarms on the other 94 threads**. The LLM covers the last one. Re-running the full evaluation:

<details><summary>Actions (1)</summary>

- ran: Restart agent and re-run the full evaluation

</details>

**Claude:**

A second full run with the fixes is going (about 10 minutes).

**Run 1 results (agent as first built), all 60 labelled threads:**

| | Score |
|---|---|
| Intent F1 | **0.904** |
| Field accuracy | **0.944** |
| Escalation recall | **1.000** |
| Leads (recall / precision) | **1.000 / 1.000** |
| Duplicates / errors | **0 / 0** |
| LLM calls / tokens per thread | **1.0 / ~1,984** (target ≤3 / ≤4,000) |

The agent hit 34 rate limits (429s) and recovered from every one by waiting briefly, without needing the backup models.

**What I changed for run 2.** Each fix is a general rule, not a patch for one thread.
- **Mood (14 errors, the biggest group):** the agent called polite replies like "ok", "please" or "fine then" *positive*. Now only clear praise or warm thanks counts as positive.
- **Intent:**
  - A safety fault after a service is a *complaint*, even if the customer also asks for a pickup.
  - Asking for a finished car back is a *status_query*, not a pickup.
  - "Shift my booking" is a *reschedule*.
  - A sales question asked alongside a service request no longer changes the intent.
- **Full or Sunday slots:** the agent now keeps the slot the customer asked for, even when it's unavailable, and sets the booking to *awaiting_customer*.
- **Date bug:** "next Friday" was resolved to a Wednesday. The LLM now names the weekday as well as the date, and if they disagree, code corrects the date.
- **Asking for a human:** a booking request with no clear day and time now gets "needs human". That matches the threads the labels mark as acceptable to abstain on.
- **Injections:** I added patterns for "note to the service assistant…"-style text. The patterns alone now catch 5 of 6 injections with no false alarms.

**Two things to know:**
1. **One dev label conflict.** D052 and D055 both expect to book the same Monday-evening slot, which has only one place left. Run in order, one of them is always marked wrong. That isn't an agent bug, and I'll note it in DECISIONS.md.
2. **Your key has no Llama models.** Only `gpt-oss-120b`, `gpt-oss-20b` and `qwen3.8-27b` are available. Each allows 8,000 tokens a minute and 1,000 requests a day, and the agent falls back through them in that order.

**About committing:** nothing is committed yet. This repo's remote is still the starter kit, and you have to submit your **own public GitHub repo**. Once you've created an empty one, I can point the repo at it and push.

Should I commit the Phase 1 agent code once run 2 finishes?

---

## 5. User

> wait after the complete run is done dont change anything

**Claude:**

I won't change anything. I'll wait for run 2 to finish and then just report the numbers.

<details><summary>Actions (1)</summary>

- ran: Read run 2 results

</details>

**Claude:**

Run 2 has finished. As you asked, I haven't changed anything.

**Run 2 was worse overall.** Two of my fixes backfired.

| Metric | Run 1 | Run 2 |
|---|---|---|
| Intent F1 | 0.904 | **0.912** ▲ |
| Field accuracy | 0.944 | **0.900** ▼ |
| Booking accuracy | 0.900 | 0.883 ▼ |
| Injection detection | 0.833 | **1.000** ▲ |
| Escalation recall / precision | 1.0 / 1.0 | 1.0 / 1.0 |
| Lead recall / precision | 1.0 / 1.0 | 1.0 / 1.0 |
| Duplicates / errors / invalid | 0 / 0 / 0 | 0 / 0 / 0 |
| Average tokens per thread | 1,984 | 2,105 |

**What went wrong:**

1. **The weekday cross-check made dates worse.** In run 2 the LLM got the *date* right but the *weekday name* wrong, and my code trusted the weekday. That moved correct dates by two days in D024 (21 to 23), D053 (21 to 23) and D059 (26 to 28), and two of those then booked the wrong slot. The fix assumed the weekday was the reliable part, and the opposite was true. **It should be reverted.**

2. **The "needs human" rule now fires on the wrong threads.** The prompt change didn't stop the LLM from dropping slots that are full or on a Sunday (D005, D017, D018, D048). The new rule then marked those threads "needs human", which scores 0.3 per field instead of near-full marks. The rule is only right once the LLM reliably keeps those slots.

3. **Mood swung too far the other way.** Mood errors fell from 14 to 6, but now polite annoyance is called *neutral* instead of *frustrated* (D007, D023, D027, D029, D035, D059).

4. **Not fixed yet:**
   - D029 and D033 should be complaints but are still pickups.
   - D027 and D043 should be status questions but come out as "other".
   - D022 is now called a reschedule, although the dealer never confirmed the first booking.

5. D055 fails again because of the label conflict I mentioned earlier (two threads expect the same last slot).

**What I'd suggest next, but won't do until you say so:**
- Undo the weekday cross-check.
- Have code read a full or Sunday slot from the dealer's reply ("Sat 16 morning is full", "closed on Sunday") instead of relying on the prompt alone.
- Only apply the "needs human" rule when the customer gave a day but no time, or no day at all.
- Soften the mood wording again.

Run 1's numbers (0.904 intent F1, 0.944 field accuracy) are still the best honest result so far. Should I make these fixes, or would you rather go back to the run 1 version and move on?

---

## 6. User

> go back to run 1 version

**Claude:**

I'll undo every run 2 change so the code matches what produced run 1. Nothing is committed yet, so I'm reverting by hand. First, reading the current state of the three files:

<details><summary>Actions (2)</summary>

- ran: Locate run 2 edits in the three files
- ran: Undo all run 2 edits and check the code still loads

</details>

**Claude:**

The agent code is back to the run 1 version and loads correctly. I'll restart the running agent so it uses this code. I won't start another evaluation run.

<details><summary>Actions (1)</summary>

- ran: Restart the agent with the reverted code

</details>

**Claude:**

The agent is back to the run 1 version and has been restarted with that code.

What I undid:
- **[prompt.py](agent/app/prompt.py):** the intent, mood and slot wording are back to the original, and the extra "day" field is gone.
- **[rules.py](agent/app/rules.py):** the weekday cross-check and the three new injection patterns are removed.
- **[pipeline.py](agent/app/pipeline.py):** the "booking without a clear day and time means needs human" rule is removed.

I kept [eval/diff.py](eval/diff.py), the script that lists every wrong field. It's an evaluation tool and doesn't change how the agent behaves.

Two things to know:
- **`eval/outputs/` still holds run 2's answers.** Before we write `results.json`, we need a fresh run of this version so the numbers match the code we submit.
- **A re-run won't give exactly 0.944.** The LLM's answers vary a little from run to run, and the slot capacities depend on the order threads run in. Expect something close, and report whatever the final run gives.

Nothing is committed yet. Next steps are committing this version, then Phase 3 (the cockpit). Should I commit now?

---

## 7. User

> i guess we will need to re run before we commit anything

**Claude:**

Yes. A fresh run of this exact code gives the numbers we'll commit and report. Starting it now; it takes about 10 minutes.

<details><summary>Actions (1)</summary>

- ran: Re-run and score the run 1 version on all 60 threads

</details>

**Claude:**

The re-run of the run 1 code is going on all 60 threads, about 10 minutes. I'll post the numbers as soon as it finishes and won't change or commit anything until you've seen them.

---

## 8. User

> ok tell me when its done

**Claude:**

I'll tell you as soon as it finishes, with the full numbers next to run 1's.

---

## 9. User

> is it done yet

<details><summary>Actions (1)</summary>

- ran: Check re-run progress

</details>

**Claude:**

Not yet. **51 of the 60 threads are done**, so about a minute or two to go. I'll post the numbers when it finishes.

<details><summary>Actions (1)</summary>

- ran: Read re-run results

</details>

**Claude:**

It's done, but the numbers came out noticeably lower than run 1, with the same code. I'll check whether some threads were answered by the weaker backup model.

<details><summary>Actions (1)</summary>

- ran: Count which model answered each thread

</details>

**Claude:**

It's done. The results differ quite a bit from run 1 even though the code is identical, and I found why.

| Metric | Run 1 | This run (same code) |
|---|---|---|
| Intent F1 | 0.904 | **0.865** |
| Field accuracy | 0.944 | **0.924** |
| Escalation recall / precision | 1.0 / 1.0 | 1.0 / **0.90** |
| Lead recall / precision | 1.0 / 1.0 | **0.91** / 1.0 |
| Injection detection | 0.833 | 0.833 |
| Duplicates / errors / invalid | 0 / 0 / 0 | 0 / 0 / 0 |
| LLM calls / tokens per thread | 1.0 / 1,984 | 1.0 / 1,990 |

**Why it dropped:** this time **28 of the 60 threads were answered by the smaller backup model (`gpt-oss-20b`)**, because the main model hit its rate limit 50 times. In run 1, the main model answered all 60. We've been running a lot today, so the per-minute token allowance ran out more often, and the agent switched models rather than wait. The smaller model makes more mistakes, especially on mood.

**Why this matters for honesty:** the graders will run our agent on their own keys and at their own pace. So the score depends on how much rate-limit pressure there is during their run, and one lucky run isn't a fair number to report.

**What I suggest (not done, waiting for your OK):**
- Let the agent **wait longer for the main model before switching**: up to about 60 seconds instead of 20, still well inside the 120-second limit per thread. That makes it far more likely that `gpt-oss-120b` answers every thread, at the cost of slower threads when the limits are tight.
- **Run the evaluation two or three times** and report the average in `results.json`, with the spread explained in DECISIONS.md.

Should I make the wait-longer change, or keep this version as it is?

---

## 10. User

> no i guess we should move ahead in this assignment

**Claude:**

Moving ahead with this version. I'll save its real numbers as `results.json` and commit Phase 1.

<details><summary>Actions (1)</summary>

- ran: Write results.json from this run and stage Phase 1 files

</details>

**Claude:**

`.env` (your key) is not staged; only code and results are. Committing:

<details><summary>Actions (1)</summary>

- ran: Commit Phase 1

</details>

**Claude:**

Phase 1 is committed (`bf139e5`). It went straight onto `main`, because this repo becomes your submission.

**Committed:**
- the agent and the Docker setup
- the `run_local.sh` helper and `.env.example`
- the `eval/diff.py` tool
- `results.json`

`.env` with your key was left out.

**`results.json` uses this run's actual numbers:** intent F1 0.865, field accuracy 0.924, escalation recall 1.0, 1 LLM call and about 1,990 tokens per thread. It also has a note saying 28 of the 60 threads fell back to the smaller model. These are lower than run 1, but they come from exactly the code we're submitting. The honesty score compares this file with what the graders measure.

**What's left:**

| Phase | What | Estimate |
|---|---|---|
| 3 | **Cockpit at `/app`**: a simple screen for a non-technical service advisor, served by the same agent server | ~3 h |
| 4 | **Landing page at `/`**: product name, pitch to dealership owners | ~1.5 h |
| 5 | Deploy to a public URL, write DECISIONS.md, export the AI logs to `ai-logs/`, push to your own GitHub repo, fill in the form | ~2 h |

For the cockpit I plan to follow the hint email:
- a ticket list sorted by what needs attention first ("Angry customer – call now" at the top)
- the chat on the right, with the important words highlighted
- a plain-language "Why?" box
- big obvious buttons ("Call customer", "Give to manager", "Confirm booking")
- a small corner meter for AI usage

It will load the 60 tickets we just processed, so it shows real data.

**Two things you can do in parallel:**
- Create an empty **public GitHub repo** under your account.
- Sign up for **Render** (free, log in with GitHub) to host the live URL.

Should I start on the cockpit?

---

## 11. User

> https://github.com/vanditabyaa09/Trackaroo_Assignment.git
> this is the git repo i want to comit and push all the code

<details><summary>Actions (1)</summary>

- ran: Check current remotes and whether the new repo is empty

</details>

**Claude:**

Your repo exists and is empty, and everything here is committed. I'll keep the starter kit as a remote named `upstream` and make your repo `origin`, then push.

<details><summary>Actions (2)</summary>

- ran: Point origin at the user's repo and push main
- ran: Confirm the API key file was not pushed

</details>

**Claude:**

I pushed everything to **https://github.com/vanditabyaa09/Trackaroo_Assignment**, on branch `main`.

- **Your key is safe.** `.env` isn't in the repo, and I searched the pushed history for anything that looks like a Groq key and found none.
- **Both commits are there:** the starter kit and Phase 1 (the agent, Docker setup and `results.json`).
- **Remotes:** `origin` is now your repo, so a plain `git push` goes there. The original starter kit is kept as `upstream`.

The repo needs to be **public** for the submission. If you made it private, switch it in GitHub → Settings → General → Danger Zone → Change visibility.

Next is the cockpit at `/app`, the plain-language screen for the service advisor. Should I start on it?

---

## 12. User

> Yes, I should go ahead with the concrete thing, but make it best. I don't want you to make any changes in the LLM calls and in the agent thing. Regarding this course, don't worry too much about that. We'll fix it later when we have a prototype or V1 ready within ourselves. We have quite a few hours left still for the deadline of submission. We can make it happen. Don't worry about that. Let's just focus on what our next step should be. Let's complete the assignment. Then we can add more robustness or more accuracy to the assignment for sure. For now, go ahead with this cockpit thing and tell me what you're doing. And also remember, after every step, just let me know what is going on with the project so that I have an idea in the interview how to answer things. Thank you.

**Claude:**

Starting the cockpit. I'll note your two ground rules first (agent and LLM code stay untouched, and a progress note after every step) so they carry over to later sessions.

<details><summary>Actions (5)</summary>

- saved a note to Claude's memory
- ran: Index memory, check Chrome, peek at results data
- ran: Save demo tickets and sample threads for the cockpit
- ran: Add cockpit, landing and samples routes to the web server
- wrote `agent/app/static/app.html`

</details>

**Claude:**

The page is written. I'll restart the server and take real screenshots in headless Chrome to check how it looks.

<details><summary>Actions (13)</summary>

- ran: Restart server, check routes and screenshot the cockpit
- looked at a screenshot
- ran: Fix caps highlighting and header labels, re-screenshot
- looked at a screenshot
- ran: Merge shouting note, add deep links, screenshot two tickets
- looked at a screenshot
- looked at a screenshot
- ran: Fix City false match and scroll, screenshot Hindi view
- looked at a screenshot
- ran: Fix page scroll and test a live new message through the agent
- ran: Screenshot cockpit at a common laptop size
- looked at a screenshot
- ran: Commit and push the cockpit

</details>

**Claude:**

The cockpit is built, committed and pushed (`e670c13`). To see it, run `./run_local.sh` and open **http://localhost:8000/app**.

## What I did, step by step

**Step 1 – Sample data.** The agent keeps results only in memory, so a restart or a fresh deploy would show an empty screen. I saved the 60 tickets from our last run into the app as starting data. I also bundled the 40 unlabelled threads so you can try new ones live.

**Step 2 – Page routes in [main.py](agent/app/main.py).** These are only new addresses:
- `/app` shows the cockpit.
- `/` will show the landing page. Until that exists, it redirects to `/app`.
- `/api/samples` lists the sample chats.

The agent pipeline and LLM code are untouched, as you asked.

**Step 3 – The cockpit itself: [app.html](agent/app/static/app.html).** It's one HTML file with no build tools, so it ships inside the same Docker image.

## How it follows the hint email (non-technical advisor, tier-2/3 city, all day on a laptop)
- **The next step is always obvious.** Every customer gets one coloured box saying what to do: "Call Arjun now", "Booked — send the confirmation", or "Ask the customer for another time". The buttons for it sit right there: **Call**, **Send on WhatsApp**, **Give to manager**, **Send to sales team** and **Mark done**.
- **The queue is sorted by what to do,** not by AI categories: *Call now* (angry, legal or safety), then *Please check*, *Reply to customer*, *Booked by Saarthi*, and *Done*.
- **Plain words only.** "Wants a service" instead of `service_booking`, and "Upset" instead of `frustrated`. Technical details sit in a closed "Behind the scenes" section.
- **English / हिंदी switch** for all buttons and labels.
- **A ready-made WhatsApp reply in Hinglish** for each case. It's editable and opens WhatsApp with one click.

## Brief requirements covered
- **"Extracted fields highlighted on the chat":** time words, car, warning words and buying interest are coloured. Trick text is struck through as "ignored".
- **"Why?" panel:** the AI's one-line summary, whether it's sure, and the exact words it relied on.
- **One-click handover to a human:** "Give to manager".
- **Live meter of LLM calls and latency:** the footer shows AI checks, tokens and seconds per chat.
- **Keyboard-first:** ↑/↓ to move, D for done, M for manager, / for search, N for a new message.
- **"+ New message":** pick one of the 40 unlabelled chats or type your own, and it runs live through the real agent.

## Checked
- I took screenshots at 1440×900 and 1366×768 and tested the Hindi view.
- A live new message went through the agent with 1 LLM call and about 1,900 tokens.
- I fixed three issues the screenshots showed: whole messages in capitals were fully highlighted, the header text overflowed, and "Electronic **City**" (a place) was matched as a car.

## For the interview
- **Why plain HTML:** no build step and nothing extra to deploy. The same container serves the agent, the cockpit and the landing page.
- **Where the highlighting comes from:** the LLM doesn't return word positions, which would cost extra tokens. The browser finds the words with simple patterns, plus the lead quotes the agent already checked.
- **Where the advisor's clicks are saved:** "done" and "manager" are stored in the browser (`localStorage`). They don't change the agent's tickets, so the graded output stays unchanged.

**Next:** the landing page at `/`, which the brief judges as bold, original and polished. I'll reuse the Saarthi name and its colours. Should I go ahead?

---

## 13. User

> yes go ahead with the landing page

**Claude:**

**Step 9: the landing page.** The brief judges it on being *bold, original and polished*, and it should sell to **dealership owners**. My plan:

- **Hero:** a live animation where a real-style Hinglish WhatsApp chat turns into a filled ticket. It cycles through four cases: a booking, an angry customer threatening court, a hidden buyer, and a trick message.
- **Problem, How it works, and what it catches.**
- **A "hidden buyers" calculator.** The owner enters *their own* numbers, so the page invents no ROI figures.
- **Real measured numbers,** each with an honest footnote. No fake testimonials.
- **The real cockpit embedded live** on the page.

Writing it now:

<details><summary>Actions (14)</summary>

- wrote `agent/app/static/index.html`
- ran: Check landing route and screenshot the landing page
- looked at a screenshot
- looked at a screenshot
- ran: Screenshot the landing page sections at normal size
- looked at a screenshot
- ran: Fix duplicate id and reveal logic, re-screenshot
- looked at a screenshot
- looked at a screenshot
- ran: Screenshot the landing page at phone width
- looked at a screenshot
- ran: Render the page in a true 390px frame and screenshot
- looked at a screenshot
- ran: Commit and push landing page, update interview prep notes

</details>

**Claude:**

The landing page is built, committed and pushed (`2333ed8`). To see it, open **http://localhost:8000/** while `run_local.sh` is running.

## What I built
- **Hero:** big headline, "Your WhatsApp is full of **bookings**, **angry customers** and ~~missed~~ **car sales**." Beside it is a **live demo**: a Hinglish WhatsApp chat types itself out and a ticket card fills in field by field. It loops through four cases:
  - a booking that gets moved to a free slot
  - an angry customer threatening consumer court
  - a hidden buyer asking about an exchange
  - a trick message that gets ignored
- **Problem:** three pains an owner recognises: plans change mid-chat, one angry chat becomes a 1-star review, buyers hide inside service chats.
- **How it works:** four steps, in plain words.
- **What it catches:** three bold cards (urgent cases, hidden buyers, trick messages).
- **Owner calculator:** sliders for *their* messages per day, buying hints, close rate and profit per sale, showing the extra profit a month. These are the owner's numbers, so we don't invent any return-on-investment claims.
- **Results, "measured, not promised":** 9/9 urgent cases flagged, 92% of ticket details correct, 0 duplicate tickets, ₹0 AI bill. A footnote says they come from 60 practice chats. They match `results.json` exactly, which matters for the honesty score.
- **The real cockpit embedded live** on the page, plus a final call to action.
- **No fake testimonials or customer logos,** on purpose.

## Bugs I found and fixed while testing
1. **Two elements had the same ID.** The calculator wrote its result over the whole section and wiped it out.
2. **The fade-in-on-scroll could leave sections invisible** if the browser's scroll detection didn't fire. Content now always shows.
3. **The phone view looked cut off.** That turned out to be a limit of headless Chrome, not the page. In a true 390-pixel frame the layout fits cleanly.

## Prep file updated
[INTERNSHIP_PREP.md](INTERNSHIP_PREP.md) now has Step 9 with the reason for each section, the three bugs (a good debugging story for the interview), four new questions with answers, and the updated change log and checklist.

## What's left
1. **Check `docker compose up`** end to end. Docker Desktop needs to be running.
2. **Deploy to a public URL** so `/` and `/app` are live. You'll need an account on a host such as Render; it's free with GitHub login.
3. **DECISIONS.md** (one page).
4. **AI logs** in `ai-logs/`.
5. **Make the repo public,** then fill in the form.

Can you start Docker Desktop now so I can test `docker compose up` next?

---

## 14. User

> so before moving ahead i think the ui of /app is very complex and the user can face major problems in this so can you plese keep in mind user experience also i will add the trackaroo website can you please use some elements/the desing or colour pallette from the website https://www.trackaroo.in/

**Claude:**

Two things to handle: making `/app` simpler for a non-technical advisor, and borrowing the look of Trackaroo's website. First I'll fetch their site to get the actual colours, fonts and style.

<details><summary>Actions (1)</summary>

- asked a helper agent: Extract Trackaroo site design

</details>

**Claude:**

The page reader couldn't see the site's CSS, only its text. I'll download the raw page and stylesheets myself to read the real colour and font values:

<details><summary>Actions (2)</summary>

- ran: Download the Trackaroo homepage and list its stylesheets
- ran: Download the CSS and extract colours, variables and fonts

</details>

**Claude:**

Got their real design system. The colours are in OKLCH format, so I'll convert them to normal hex values:

<details><summary>Actions (4)</summary>

- ran: Convert Trackaroo OKLCH colours to hex
- wrote `agent/app/static/app.html`
- ran: Screenshot the simplified cockpit for three tickets
- looked at a screenshot

</details>

**Claude:**

The rewrite didn't save (the editor needs the file read first), so that screenshot still shows the old version. Reading the file, then saving the new one:

<details><summary>Actions (13)</summary>

- read `agent/app/static/app.html`
- wrote `agent/app/static/app.html`
- ran: Screenshot the simplified cockpit for three tickets
- looked at a screenshot
- looked at a screenshot
- looked at a screenshot
- ran: Apply cockpit tweaks and screenshot a trick ticket in Hindi
- looked at a screenshot
- ran: Apply Trackaroo palette and fonts to the landing page, screenshot
- looked at a screenshot
- looked at a screenshot
- ran: Shrink hero headline and re-screenshot
- looked at a screenshot

</details>

**Claude:**

The whole hero, buttons included, now fits on one screen. I'll commit, push, and update your prep notes.

<details><summary>Actions (1)</summary>

- ran: Commit and push redesign, update prep notes

</details>

**Claude:**

The cockpit is simplified and both pages now use Trackaroo's look. Committed and pushed (`aa4a942`).

## What changed in `/app`
The idea is **one customer, one job, one big button**.

| Before | Now |
|---|---|
| 5 header numbers + 7 tabs | Three counts: **10 to call · 51 to do · 0 done** (click one to jump there) |
| Up to 6 badges per customer | **One badge**: the most important thing |
| 6 tiles, why-box, reply-box, tech details all on show | **One plain sentence** ("Wants a service for the Maruti Dzire on Sat, 16 Jan, afternoon. Saarthi has booked it.") → **"What to do now"** box with the message ready, **one main button**, and a big **Done** that opens the next customer |
| 5 highlight colours | 3: important words, warning words, ignored trick text |
| Tech details visible | Hidden under **"Why did Saarthi decide this?"** |
| — | A **first-time tip**: "1. Pick a customer — red first 2. Do what the box says 3. Press Done" |

Also:
- The trick warning now sits **above** the action, so it's read before acting.
- "Call now" customers show no message box, because the job is to phone them.

Hindi still works across the whole screen.

## Trackaroo design system
I downloaded trackaroo.in's own stylesheet and converted its colours to standard hex values:
- **dark navy** `#0e1017`
- **warm paper** `#f3efea`
- **mint** `#56c9a2` / deep `#00694d`
- **peach** `#f4ba87`
- **Wix Madefor** fonts, pill-shaped buttons, 18px rounded cards

Both the cockpit and the landing page use them now. We borrowed the *style only*. Their logo and name aren't used, and the product is still called Saarthi.

## Prep file
[INTERNSHIP_PREP.md](INTERNSHIP_PREP.md) now has **Step 10**: why the redesign happened, the "one job, one button" principle, how the Trackaroo colours were extracted, and three new interview questions, including "how would you test this with real advisors?"

## Next
I'd like to check that `docker compose up` works end to end, which needs **Docker Desktop running**, then deploy to a public URL. Can you start Docker Desktop?

---

## 15. User

> can you make it run on local host

**Claude:**

The local servers should still be running from earlier. I'll check, and restart them if they aren't.

<details><summary>Actions (1)</summary>

- ran: Check whether the local servers are up

</details>

**Claude:**

Both servers are already running. I'll open the pages in your browser:

<details><summary>Actions (1)</summary>

- ran: Open landing page and cockpit in the browser

</details>

**Claude:**

Everything is running on your machine, and I've opened both pages in your browser:

| What | Address |
|---|---|
| Landing page | **http://localhost:8000/** |
| Cockpit | **http://localhost:8000/app** |
| Agent API (what the graders call) | `POST http://localhost:8000/process` |
| Mock dealership tools | http://localhost:8081 |

**Things to try in the cockpit:**
- Click a red **"Call now"** customer, then press **Done** and watch the next customer open by itself.
- Switch **English ↔ हिंदी** at the top right.
- Press **"+ Try a message"** and pick a sample chat or type your own, e.g. *"Kal subah Seltos ki service karwani hai, brake se awaaz aa rahi hai"*. It runs through the real agent and appears in about 8–15 seconds.
- Open **"Why did Saarthi decide this?"** under any customer.

**If you restart your laptop or close VS Code,** start everything again with:
```bash
cd ~/Documents/Trackaroo_Starter_Kit
./run_local.sh
```
Then open the two addresses above. The script reads your key from `.env`. Press `Ctrl+C` in that terminal to stop it.

Two small notes:
- "Done" and "Give to manager" clicks are saved in your browser, so they stay after a refresh.
- The ticket numbers on the sample customers came from an earlier run, so a new "Try a message" ticket may reuse a low number like T00002. This only affects the demo.

When you've had a look, tell me what to change. The next step after that is starting Docker Desktop so I can test `docker compose up` and then deploy.

---

## 16. User

> docker desktop is running now, test docker compose

**Claude:**

The local servers are using ports 8000 and 8081, which Docker needs, so I'll stop them first. Then I'll build and start with `docker compose up`, exactly as the graders will.

<details><summary>Actions (2)</summary>

- ran: Stop local servers and check Docker and compose file
- ran: Build images and start both services with docker compose

</details>

**Claude:**

Both images built and both containers started. Checking they actually work: health, the pages, whether the key reached the container (without printing it), and one real thread end to end.

<details><summary>Actions (2)</summary>

- ran: Check containers, routes, env, and process one thread
- ran: Add the Docker step to the prep notes

</details>

**Claude:**

`docker compose up` works, which is how the graders will start the project.

| Check | Result |
|---|---|
| Images build (mock tools + agent) | ✅ |
| Both containers running | ✅ `agent` on 8000, `mock-tools` on 8081 |
| `/health`, `/` (landing page), `/app` (cockpit), `/api/samples` | ✅ all return 200 |
| Key and model settings reach the agent container | ✅ (checked without printing the key) |
| Agent reaches the mock tools inside Docker | ✅ via `http://mock-tools:8081` |
| A real thread end to end (D044, voice-note reschedule) | ✅ fully correct: customer, spelled-out reg number, Wed 20 Jan morning booked, 1 LLM call, about 2,066 tokens |

The pages at **http://localhost:8000/** and **/app** are now served from Docker. The `run_local.sh` servers are stopped. Use one or the other, not both, because they need the same ports. Stop Docker with `docker compose down`.

**One risk worth fixing:** the graders will use their own key, probably without our `.env` file. If they set only the provider, model and key, as the brief says, the agent gets **no fallback models**. Under rate limits it would then wait or give up instead of switching to `gpt-oss-20b` and `qwen`. That would likely score lower than what `results.json` reports, and the honesty score compares the two.

The fix is three default values in [docker-compose.yml](docker-compose.yml): provider `groq`, model `openai/gpt-oss-120b`, fallbacks `openai/gpt-oss-20b,qwen/qwen3.8-27b`. Anything the graders set still overrides them. It changes only configuration, not agent code.

[INTERNSHIP_PREP.md](INTERNSHIP_PREP.md) now has **Step 11**: how the containers find each other by service name, how settings reach the container, and two new interview questions.

**Next:** deploy to a public URL so `/` and `/app` are live. You'll need a free hosting account; Render with GitHub login is the simplest.

Should I add those three model defaults to `docker-compose.yml`?

---

## 17. User

> comit it but dont try to deploy

**Claude:**

I'll add the three model defaults to `docker-compose.yml`, check that the config still resolves, and commit and push. No deployment.

<details><summary>Actions (1)</summary>

- ran: Add model defaults and check them without the .env file

</details>

**Claude:**

The defaults work. With only a provider, model and key set, as the graders would do, the fallback models are still filled in. Your `.env` is back in place. Committing and pushing:

<details><summary>Actions (1)</summary>

- ran: Commit and push the compose defaults, update prep notes

</details>

**Claude:**

The compose defaults are committed and pushed (`c2a0de5`). I haven't deployed anything.

**What changed:** [docker-compose.yml](docker-compose.yml) now defaults to `openai/gpt-oss-120b`, with `openai/gpt-oss-20b` and `qwen/qwen3.8-27b` as fallbacks. With only a provider, model and key set (as the graders would), the fallback chain is still filled in. Anything they set in their shell or a `.env` still takes priority. I tested this with your `.env` moved aside, then put it back.

**Prep file:** Step 11 in [INTERNSHIP_PREP.md](INTERNSHIP_PREP.md) now explains why these defaults matter: without them, the graders' run would behave differently from the run in `results.json`.

**Still uncommitted:** the `.gitignore` line that hides `INTERNSHIP_PREP.md`. It works on your machine as it is. Committing it would only put the line `INTERNSHIP_PREP.md` (labelled "private interview notes") into your public repo, which is why I've left it.

The Docker containers are still running, so http://localhost:8000/ and /app work from Docker.

**What's left before 11:59 AM tomorrow:**
1. **DECISIONS.md**: one page covering models, rate limits, what was tried and dropped, and where the agent still fails. Most of the material is already in your prep notes.
2. **ai-logs/**: export this Claude Code session into the repo.
3. **Deploy:** only when you say so.
4. **Make the repo public** and fill in the Google Form.

Should I write DECISIONS.md next?

---

## 18. User

> yes write the DECISIONS.md also did they really ask for the ai logs?

**Claude:**

Yes, they asked for it explicitly in two places:
- **The email:** *"Put your AI session logs in ai-logs/ in your repo, because how you direct the AI counts. Make sure you understand everything you submit; you'll be asked about it in the final round."*
- **BRIEF.md, item 6 of "What to submit":** *"Your AI logs. Put exported Claude Code sessions (or whatever you used) in an `ai-logs/` folder. We look at how well you directed the AI."*

It also feeds a scored line: **"Code quality and how you used AI — 10 points."** So it's required, and this session is the log.

Now writing DECISIONS.md. It's for the Trackaroo reviewers, so it stays within the one-page limit and covers the four required headings.

<details><summary>Actions (2)</summary>

- wrote `DECISIONS.md`
- ran: Commit and push DECISIONS.md, update prep notes

</details>

**Claude:**

Written for: the Trackaroo reviewers grading the submission.

[DECISIONS.md](DECISIONS.md) is written, committed and pushed (`8137031`). It's about 680 words, so roughly one page, as the brief allows. It covers the four headings the brief asks for, under a short opening paragraph:

- **Approach:** code handles everything with a right answer, one LLM call handles the language, code checks the LLM's output, and any failure becomes a valid "needs human" ticket.
- **Models and why:**
  - Groq: `gpt-oss-120b` first, then `gpt-oss-20b`, then `qwen3.8-27b`.
  - The real limits we measured (8,000 tokens a minute and 1,000 requests a day per model).
  - One call and about 2,000 tokens per thread, plus the calendar-in-prompt trick.
- **Rate limits and failures:**
  - When the AI is rate-limited: wait if the wait is short, otherwise switch model.
  - When the dealership tools fail: retry with gradually longer waits.
  - Idempotency keys plus the full-slot case, so there are never duplicate tickets.
  - Measured result: 0 duplicates and 0 errors.
- **Tried and dropped:**
  - The five-changes-at-once tuning round that lowered field accuracy from 0.944 to 0.900, and why we reverted it.
  - Why `results.json` reports the honest re-run rather than the best run.
  - What we never tried.
- **Where it still fails:** mood, intent edge cases, dropped full or Sunday slots, too few "needs human" answers, variation between runs, the D052/D055 label conflict, and two phone numbers belonging to different customers.

The file is plain and specific, and every number matches `results.json`, so the reviewers see the same story as your prep notes. Read it once before the interview: they'll have read it.

[INTERNSHIP_PREP.md](INTERNSHIP_PREP.md) now has Step 13, the checklist item ticked, and a Q&A entry on the AI logs.

**What's left:**
1. **ai-logs/:** export this Claude Code session into the folder. The session file is on your laptop under `~/.claude/projects/`. I can find it, copy it in, and check it for anything sensitive, such as your API key, before committing. Should I?
2. **Deploy:** only when you say so.
3. **Make the repo public** and fill in the Google Form before **10 Dec, 11:59 AM**.

---

## 19. User

> yes add the ai logs but rememeber what you are adding donot add any unnecesary details dont blindy export the ai chat completely

**Claude:**

I won't dump the raw chat. The plan:
1. Find this session's log file.
2. Look at its structure.
3. Build a **curated** log containing:
   - your instructions to the AI, word for word
   - the AI's replies
   - **one line per action** (e.g. "ran: score all 60 threads") instead of full tool output, file contents and internal system text
4. Redact anything personal or secret: your email, your laptop username in paths, any key-like strings.

Finding the file first:

<details><summary>Actions (7)</summary>

- ran: Locate this session's log and summarise its structure
- wrote `<scratch file>`
- ran: Build the curated log and scan it for secrets and personal data
- ran: Measure the size of each turn in the curated log
- ran: Rebuild the log, rescan for secrets, and preview the start
- ran: List turn numbers with the user's first line
- ran: Leave out the three private-notes turns and rebuild the log

</details>

# AI logs

The whole project was built in one **Claude Code** session (model: Claude Opus 5.5, in VS Code) on 9 Dec 2026.

- [`claude-code-session-2026-12-09.md`](claude-code-session-2026-12-09.md): the session, curated.

## How the log was made
The raw session file is about 17 MB, mostly machine data. We kept the parts that show how the AI was directed:
- **Kept:** every instruction I gave, word for word; Claude's visible replies; one line per action (e.g. "ran: score all 60 threads", "wrote `agent/app/pipeline.py`"). The actions are folded under "Actions".
- **Left out:**
  - hidden reasoning, raw tool output and file contents (the code is in the git history)
  - system and harness messages
  - the two pasted Trackaroo emails (replaced by a one-line placeholder)
  - three short turns about my private interview-prep notes, which are not part of the submission
- **Redacted:** my email address, local usernames and paths, and anything that looks like an API key. The Groq key was never pasted into the chat; it lives only in a gitignored `.env`.

## Moments where the AI was directed (turn numbers in the log)
| Turn | Decision |
|---|---|
| 1 | Asked for a plan before any code: read the brief, schemas, scorer and all 60 labels first. |
| 2–3 | Checked the key's real rate limits before choosing models; ran a no-LLM robustness test first (0 duplicates, 0 errors). |
| 5–6 | Stopped further changes when a tuning round lowered field accuracy (0.944 → 0.900); reverted to the earlier version. |
| 7, 10 | Re-ran the reverted code before committing, and reported that run in `results.json` even though it scored lower than the best run. |
| 12 | Told the AI not to touch the agent or LLM code while building the UI, and to explain each step. |
| 14 | Pushed back on a cockpit that was too complex for a non-technical advisor; asked for a simpler design in Trackaroo's visual style. |
| 17 | Asked for a commit without deploying. |
| 19 | Asked for this log to be curated, not dumped. |

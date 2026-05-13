# Stream kickoff prompts

Each file in this directory is a self-contained prompt for a fresh Claude Code session. Paste the body of the file into a new session opened in this project root and it has everything it needs to start.

## Order

1. **`STAGE_0.md`** — done by the session that just bootstrapped the repo (you're reading the output). Skip if `src/schemas.py`, `src/tools.py`, `api/main.py`, and `docs/CONTEXT.md` exist.
2. **`STREAM_A.md`** through **`STREAM_E.md`** — run in parallel. Open 5 fresh Claude Code sessions in this project root and paste one stream per session.
3. **`STAGE_2_INTEGRATION.md`** — single integrator session after Streams A–D have all landed. Pulls real implementations together and runs the end-to-end smoke test.

## How streams stay out of each other's way

See `docs/CONTEXT.md` for the full file-ownership map. The short version: every stream's prompt lists exactly which files it owns and which files it must NOT touch. The contracts in `src/schemas.py`, the signatures in `src/tools.py`, and the endpoint shape in `api/main.py` are READ-ONLY after Stage 0.

If a stream finds it needs to change a contract, escalate by leaving a comment in the relevant file rather than patching in place — Stage 2 owns merge-conflict resolution.

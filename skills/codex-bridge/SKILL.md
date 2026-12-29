---
name: codex-bridge
description: Delegate tasks to the local Codex CLI or communicate bidirectionally with existing Codex desktop threads (codex://threads/<id>) by queuing messages and reading back responses from local rollout JSONL logs. Use when the user asks to send a prompt to Codex, message/follow up in a codex://threads/ session, read replies from a Codex thread, list recent Codex threads, or run codex exec / review.
---

# Codex Bridge

Use the bundled zero-dependency helper script to interact with the local Codex installation (`codex` CLI + `~/.codex/sessions` rollout logs shared with the Codex desktop app).

Script path:
`~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py`

## Commands

Always accept either a raw thread UUID or a `codex://threads/<UUID>` URI.

### 1. List recent Codex threads
```bash
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py list --limit 10
```

### 2. Send a message to an existing Codex thread (and optionally wait for reply)
```bash
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py send \
  --thread "<UUID or codex://threads/UUID>" \
  --message "<text>" \
  --crisp --wait --timeout 120
```
- Without `--wait`, queues the message via `codex queue` and returns immediately.
- With `--wait`, polls the thread's `rollout-*-<UUID>.jsonl` until a new assistant message appears (or `--timeout` seconds elapse) and prints the reply.
- Pass `--crisp` on engineering tasks to append concise anti-stall execution constraints (omit `--crisp` for simple pings or verbatim user text).

### 3. Read recent messages from an existing Codex thread
```bash
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py read \
  --thread "<UUID or codex://threads/UUID>" \
  --limit 10
```

### 4. Run a standalone non-interactive Codex task
```bash
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py exec \
  --prompt "<task>" \
  --model gpt-6.2-sol \
  --sandbox read-only \
  --crisp
```
- Pass `--cwd <dir>` to run in a specific project directory.
- Default model is `gpt-6.2-sol` (ChatGPT accounts may reject older/unsupported default models configured in `~/.codex/config.toml`).
- Use `--sandbox workspace-write` only when the user asks Codex to edit files.

### 5. Archive or unarchive Codex threads
```bash
# Archive bloated or superseded threads (reversible)
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py archive \
  "codex://threads/<UUID1>" "codex://threads/<UUID2>"

# Restore archived threads
python3 ~/.gemini/config/plugins/codex-bridge/skills/codex-bridge/scripts/codex_bridge.py unarchive \
  "codex://threads/<UUID1>"
```
- Always inspect a thread with `read` before archiving or sending messages if there is any ambiguity about which project it belongs to.

## Effective Delegation & Anti-Stall Playbook

Follow these rules whenever orchestrating Codex so it stays productive and never falls into analysis paralysis:

1. **Check Thread Bloat Before Continuing**: Inspect `size_mb` in `list` / `read`. If an existing thread is **`>= 2.0 MB`** (marked `[BLOATED]`) or stuck in repetitive long reports / excessive pre-checks, **stop appending to it**. Instead, start a fresh `codex exec` (or ask the user to open a new thread) seeded with only a compact verified handover summary.
2. **Give Crisp, Action-First Prompts (`--crisp`)**: Always specify exact target files/paths, concrete acceptance criteria, and forbid unnecessary wrapper/preflight scripts or multi-page essays. Treat prior handover docs as *reference only, not verified fact*.
3. **Audit Safety-Critical / Hardware Parameters Before Execution**: When Codex produces hardware control, robotics, or destructive scripts, review key parameters before running:
   - Control gains/feedforward (`Kp`, `Kd`, `tau_ff`) are physically realistic (neither dangerously soft like `Kp=1, tau_ff=0` nor unstable).
   - Fault/overspeed handlers use soft braking / damped hold rather than abrupt mid-air `disable()` free-fall.
   - Raw experiment logs flush to disk in `finally` even on exceptions or serial disconnects.
4. **Verify Artifacts, Not Prose**: After Codex reports completion, inspect the actual edited files, diffs, CSV/JSON metrics, or test output directly before signing off to the user.

## Guardrails

- Confirm before sending destructive instructions or running `--sandbox workspace-write` against important repositories.
- Do not modify `~/.codex/config.json` or `config.toml` unless explicitly asked by the user.
- Never print secrets or auth tokens from `~/.codex`.
- Note that `send` uses `codex queue`, which interacts with the shared Codex session/app-server; it does not click or drive the desktop GUI directly.

#!/usr/bin/env python3
"""Helper CLI for Antigravity <-> local Codex CLI / desktop thread bridging."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

CODEX_HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
SESSIONS_DIR = CODEX_HOME / "sessions"
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
NOISE_PREFIXES = (
    "<environment_context>",
    "<app-context>",
    "<codex_apps_client_time_context>",
    "<turn_aborted>",
)


def parse_thread_id(raw: str) -> str:
    m = UUID_RE.search(raw.strip())
    if not m:
        raise SystemExit(f"Error: could not extract a valid thread UUID from: {raw!r}")
    return m.group(0).lower()


def find_rollout_path(thread_id: str) -> Path | None:
    if not SESSIONS_DIR.exists():
        return None
    matches = sorted(
        SESSIONS_DIR.rglob(f"rollout-*-{thread_id}.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return matches[0] if matches else None


def extract_messages(path: Path, include_noise: bool = False) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = []
    if not path.exists():
        return messages
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = obj.get("type")
            p = obj.get("payload") or {}
            ts = obj.get("timestamp", "")
            role = None
            text = ""
            if t == "response_item" and p.get("type") == "message":
                role = p.get("role")
                parts = [
                    c.get("text", "")
                    for c in (p.get("content") or [])
                    if isinstance(c, dict) and c.get("type") in ("input_text", "output_text", "text")
                ]
                text = "\n".join(parts).strip()
            elif t == "event_msg" and p.get("type") in ("user_message", "agent_message"):
                role = "user" if p.get("type") == "user_message" else "assistant"
                text = str(p.get("message") or "").strip()
            if not text or role not in ("user", "assistant"):
                continue
            if not include_noise and any(text.startswith(prefix) for prefix in NOISE_PREFIXES):
                continue
            # Avoid consecutive duplicates emitted as both event_msg and response_item
            if messages and messages[-1]["role"] == role and messages[-1]["text"] == text:
                continue
            messages.append(
                {
                    "line": line_no,
                    "timestamp": ts,
                    "role": role,
                    "text": text,
                }
            )
    return messages


def read_cwd(path: Path) -> str:
    try:
        with path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if "<cwd>" in line:
                    m = re.search(r"<cwd>(.*?)</cwd>", line)
                    if m:
                        return m.group(1)
    except OSError:
        pass
    return ""


def cmd_list(args: argparse.Namespace) -> int:
    if not SESSIONS_DIR.exists():
        print(f"No sessions directory found at {SESSIONS_DIR}", file=sys.stderr)
        return 1
    files = sorted(
        SESSIONS_DIR.rglob("rollout-*.jsonl"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )[: args.limit]
    rows = []
    for p in files:
        m = UUID_RE.search(p.name)
        tid = m.group(0).lower() if m else p.stem
        msgs = extract_messages(p)
        last = msgs[-1]["text"].replace("\n", " ")[:80] if msgs else ""
        st = p.stat()
        mtime = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime))
        size_mb = round(st.st_size / (1024 * 1024), 2)
        rows.append(
            {
                "thread_id": tid,
                "updated_at": mtime,
                "size_mb": size_mb,
                "bloated": size_mb >= 2.0,
                "cwd": read_cwd(p),
                "messages": len(msgs),
                "last_preview": last,
                "rollout_path": str(p),
            }
        )
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            warn = " [BLOATED: prefer fresh thread]" if r["bloated"] else ""
            print(f"{r['updated_at']}  {r['thread_id']}  msgs={r['messages']}  size={r['size_mb']:.2f}MB{warn}")
            if r["cwd"]:
                print(f"  cwd: {r['cwd']}")
            if r["last_preview"]:
                print(f"  last: {r['last_preview']}")
    return 0


def cmd_read(args: argparse.Namespace) -> int:
    tid = parse_thread_id(args.thread)
    path = find_rollout_path(tid)
    if not path:
        print(f"Error: rollout file not found for thread {tid}", file=sys.stderr)
        return 1
    msgs = extract_messages(path, include_noise=args.include_noise)[-args.limit :]
    size_mb = round(path.stat().st_size / (1024 * 1024), 2)
    if args.json:
        print(json.dumps({"thread_id": tid, "size_mb": size_mb, "bloated": size_mb >= 2.0, "rollout_path": str(path), "messages": msgs}, ensure_ascii=False, indent=2))
    else:
        warn = " [BLOATED >=2MB: consider starting a fresh thread with a compact handover]" if size_mb >= 2.0 else ""
        print(f"Thread: {tid} (size={size_mb:.2f}MB){warn}")
        print(f"Log: {path}")
        for m in msgs:
            print(f"\n[{m['timestamp']}] ({m['role']})\n{m['text']}")
    return 0


def cmd_send(args: argparse.Namespace) -> int:
    tid = parse_thread_id(args.thread)
    path = find_rollout_path(tid)
    before_count = len(extract_messages(path)) if path else 0
    before_line = 0
    if path:
        msgs_before = extract_messages(path)
        before_line = msgs_before[-1]["line"] if msgs_before else 0

    msg_text = args.message
    if args.crisp:
        msg_text = (
            f"{msg_text}\n\n"
            "[Execution Constraints]\n"
            "- Act directly on the target files; do NOT add unnecessary preflight/wrapper scripts or long reports.\n"
            "- State concrete changes, exact run/verify commands, and observed results concisely (<=15 lines).\n"
            "- Flag any unsafe parameters or missing data upfront without stalling."
        )

    proc = subprocess.run(
        ["codex", "queue", "--thread", tid, "--message", msg_text],
        capture_output=True,
        text=True,
    )
    if proc.stdout:
        print(proc.stdout.strip())
    if proc.returncode != 0:
        if proc.stderr:
            print(proc.stderr.strip(), file=sys.stderr)
        return proc.returncode

    if not args.wait:
        return 0

    deadline = time.time() + args.timeout
    while time.time() < deadline:
        time.sleep(args.poll_interval)
        path = path or find_rollout_path(tid)
        if not path:
            continue
        msgs = extract_messages(path)
        new_assistant = [m for m in msgs if m["role"] == "assistant" and m["line"] > before_line]
        if new_assistant and len(msgs) > before_count:
            reply = new_assistant[-1]
            if args.json:
                print(json.dumps({"thread_id": tid, "reply": reply}, ensure_ascii=False, indent=2))
            else:
                print(f"\n--- Assistant Reply [{reply['timestamp']}] ---")
                print(reply["text"])
            return 0

    print(f"Timed out after {args.timeout}s waiting for a new assistant reply in {tid}.", file=sys.stderr)
    return 2


def cmd_exec(args: argparse.Namespace) -> int:
    cmd = [
        "codex",
        "exec",
        "--skip-git-repo-check",
        "-m",
        args.model,
        "--sandbox",
        args.sandbox,
    ]
    if args.cwd:
        cmd.extend(["-C", args.cwd])
    prompt_text = args.prompt
    if args.crisp:
        prompt_text = (
            f"{prompt_text}\n\n"
            "[Execution Constraints]\n"
            "- Act directly on the target files; do NOT add unnecessary preflight/wrapper scripts or long reports.\n"
            "- Return exact changes/diff summary, run command, and verification results concisely (<=15 lines).\n"
            "- Never fabricate metrics; clearly separate verified facts from unverified assumptions."
        )
    cmd.append(prompt_text)
    proc = subprocess.run(cmd, text=True)
    return proc.returncode


def _run_archive_op(op: str, threads: list[str]) -> int:
    rc = 0
    for raw in threads:
        tid = parse_thread_id(raw)
        proc = subprocess.run(["codex", op, tid], capture_output=True, text=True)
        if proc.stdout:
            print(proc.stdout.strip())
        if proc.returncode != 0:
            if proc.stderr:
                print(f"[{tid}] {proc.stderr.strip()}", file=sys.stderr)
            rc = proc.returncode
        elif not proc.stdout:
            print(f"{op}d thread {tid}.")
    return rc


def cmd_archive(args: argparse.Namespace) -> int:
    return _run_archive_op("archive", args.threads)


def cmd_unarchive(args: argparse.Namespace) -> int:
    return _run_archive_op("unarchive", args.threads)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Bridge between Antigravity and local Codex CLI / desktop threads.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_list = sub.add_parser("list", help="List recent Codex threads from local rollout logs.")
    p_list.add_argument("--limit", type=int, default=10)
    p_list.add_argument("--json", action="store_true")
    p_list.set_defaults(func=cmd_list)

    p_read = sub.add_parser("read", help="Read recent messages from a Codex thread.")
    p_read.add_argument("--thread", required=True, help="Thread UUID or codex://threads/<UUID> URI.")
    p_read.add_argument("--limit", type=int, default=10)
    p_read.add_argument("--include-noise", action="store_true")
    p_read.add_argument("--json", action="store_true")
    p_read.set_defaults(func=cmd_read)

    p_send = sub.add_parser("send", help="Queue a message to an existing Codex thread.")
    p_send.add_argument("--thread", required=True, help="Thread UUID or codex://threads/<UUID> URI.")
    p_send.add_argument("--message", required=True, help="Message text to send.")
    p_send.add_argument("--wait", action="store_true", help="Poll rollout log for a new assistant reply.")
    p_send.add_argument("--timeout", type=int, default=120, help="Wait timeout in seconds.")
    p_send.add_argument("--poll-interval", type=float, default=1.5, help="Polling interval in seconds.")
    p_send.add_argument("--crisp", action="store_true", help="Append concise anti-stall execution constraints.")
    p_send.add_argument("--json", action="store_true")
    p_send.set_defaults(func=cmd_send)

    p_exec = sub.add_parser("exec", help="Run a standalone non-interactive codex exec task.")
    p_exec.add_argument("--prompt", required=True)
    p_exec.add_argument("--model", default="gpt-6.2-sol")
    p_exec.add_argument("--sandbox", default="read-only", choices=["read-only", "workspace-write", "danger-full-access"])
    p_exec.add_argument("--cwd", default="")
    p_exec.add_argument("--crisp", action="store_true", help="Append concise anti-stall execution constraints.")
    p_exec.set_defaults(func=cmd_exec)

    p_arch = sub.add_parser("archive", help="Archive one or more Codex threads (reversible via unarchive).")
    p_arch.add_argument("threads", nargs="+", help="One or more thread UUIDs or codex://threads/<UUID> URIs.")
    p_arch.set_defaults(func=cmd_archive)

    p_unarch = sub.add_parser("unarchive", help="Restore one or more archived Codex threads.")
    p_unarch.add_argument("threads", nargs="+", help="One or more thread UUIDs or codex://threads/<UUID> URIs.")
    p_unarch.set_defaults(func=cmd_unarchive)

    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

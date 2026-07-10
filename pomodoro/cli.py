#!/usr/bin/env python3
import argparse
import sys
import json
import datetime

from pomodoro.session import start_session, stop_session, get_status, get_log, get_notes, add_note, notify
from config.settings import load_settings

_cfg = load_settings()
_POMO_CFG = _cfg.get("pomodoro", {})


def cmd_start(args):
    minutes = args.minutes
    mode = args.mode or (_POMO_CFG.get("default_mode", "focus") if minutes else "deepwork")
    has_timer = (mode == "focus")
    if mode != "focus":
        minutes = None

    result, ok = start_session(minutes, tags=args.tags, has_timer=has_timer)
    if ok:
        if minutes:
            end_time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=minutes)
            hint = f"ends at {end_time.strftime('%H:%M')}"
        else:
            hint = "unlimited"
        notify(f"Session #{result['session_id']} started - {mode} {minutes or ''}min - {hint}", "info", "alarm-clock")
        print(json.dumps(result, indent=2))
        print(f"Pomodoro {mode} {minutes or ''}min - {hint}")
    else:
        print(result["error"], file=sys.stderr)
        sys.exit(1)


def cmd_stop(args):
    result, ok = stop_session()
    if ok:
        print(json.dumps(result, indent=2))
        start = datetime.datetime.fromisoformat(result["start_time"].replace("Z", "+00:00"))
        end = datetime.datetime.fromisoformat(result["end_time"].replace("Z", "+00:00"))
        elapsed = (end - start).total_seconds() / 60
        print(f"Session finished - ran {elapsed:.0f} min")
    else:
        print(result["error"], file=sys.stderr)
        sys.exit(1)


def cmd_status(args):
    status = get_status()
    if args.json:
        print(json.dumps(status, indent=2))
    else:
        if status["status"] == "idle":
            print("No active session")
        else:
            remaining = status["remaining_seconds"]
            mins = int(remaining) // 60
            secs = int(remaining) % 60
            progress_bar = "#" * int(status["progress"] * 20) + "-" * (20 - int(status["progress"] * 20))
            print(f"[{progress_bar}] {mins:02d}:{secs:02d} remaining")
            print(f"Session #{status['session_id']} - {status['target_minutes']} min")
            if status.get("tags"):
                print(f"Tags: {', '.join(status['tags'])}")


def cmd_note(args):
    note_text = " ".join(args.note) if args.note else None
    if not note_text:
        note_text = sys.stdin.read().strip()
    if not note_text:
        print("Usage: pomo note \"...\" or pipe to stdin", file=sys.stderr)
        sys.exit(1)
    result = add_note(note_text)
    print(json.dumps(result, indent=2))
    print(f"Note saved to Obsidian + DB")


def cmd_notes(args):
    notes = get_notes(limit=args.limit or 20)
    if not notes:
        print("No notes yet")
        return
    for n in notes:
        ts = n["timestamp"][:19] if n["timestamp"] else "--"
        sess = f" (session #{n['session_id']})" if n["session_id"] else ""
        print(f"{ts}{sess}  {n['note']}")


def cmd_log(args):
    sessions = get_log(today_only=args.today)
    if not sessions:
        print("No sessions yet")
        return

    for s in sessions:
        start = s["start_time"]
        end = s.get("end_time", "running")
        status = s["status"]
        mins = s["target_minutes"]
        tags = json.loads(s["tags"]) if s.get("tags") else []
        tag_str = f" [{', '.join(tags)}]" if tags else ""
        print(f"#{s['id']} {start} -> {end}  {mins}min  {status}{tag_str}")


def main():
    parser = argparse.ArgumentParser(prog="pomo", description="PomoTrack CLI")
    sub = parser.add_subparsers(dest="command")

    p_start = sub.add_parser("start", help="Start a new session")
    p_start.add_argument("minutes", type=int, nargs="?", default=None, help="Duration (omit = deepwork)")
    p_start.add_argument("--mode", choices=["focus", "deepwork"], default=None, help="focus (timed) / deepwork (no limit)")
    p_start.add_argument("--tags", nargs="*", help="Tags for session")
    p_start.set_defaults(func=cmd_start)

    p_stop = sub.add_parser("stop", help="Stop current session")
    p_stop.set_defaults(func=cmd_stop)

    p_status = sub.add_parser("status", help="Show session status")
    p_status.add_argument("--json", action="store_true", help="JSON output")
    p_status.set_defaults(func=cmd_status)

    p_log = sub.add_parser("log", help="Show session history")
    p_log.add_argument("--today", action="store_true", help="Today only")
    p_log.set_defaults(func=cmd_log)

    p_note = sub.add_parser("note", help="Add a context note")
    p_note.add_argument("note", nargs="*", help="Note text (or pipe stdin)")
    p_note.set_defaults(func=cmd_note)

    p_notes = sub.add_parser("notes", help="Show recent notes")
    p_notes.add_argument("--limit", type=int, default=20, help="Number of notes")
    p_notes.set_defaults(func=cmd_notes)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    args.func(args)


if __name__ == "__main__":
    main()

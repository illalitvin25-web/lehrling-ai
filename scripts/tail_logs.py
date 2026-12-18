#!/usr/bin/env python3
"""Read the newest data/logs/run-*.jsonl with filters and colors.

  python scripts/tail_logs.py --component grok --level WARN
  python scripts/tail_logs.py --request-id r-7f3a
  python scripts/tail_logs.py --follow
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "data" / "logs"
LEVELS = {"INFO": 0, "WARN": 1, "ERROR": 2}
COLORS = {"INFO": "\033[37m", "WARN": "\033[33m", "ERROR": "\033[31m"}
DIM, RESET, CYAN = "\033[2m", "\033[0m", "\033[36m"


def newest_log() -> Path | None:
    files = sorted(LOG_DIR.glob("run-*.jsonl"))
    return files[-1] if files else None


def matches(line: dict, args) -> bool:
    if LEVELS.get(line.get("level", "INFO"), 0) < LEVELS.get(args.level.upper(), 0):
        return False
    if args.component and line.get("component") not in args.component.split(","):
        return False
    if args.request_id and line.get("request_id") != args.request_id:
        return False
    if args.run_id and line.get("run_id") != args.run_id:
        return False
    if args.case and line.get("case") != args.case:
        return False
    if args.grep and args.grep.lower() not in json.dumps(line, ensure_ascii=False).lower():
        return False
    return True


def render(line: dict, args) -> str:
    color = "" if args.no_color else COLORS.get(line.get("level"), "")
    dim = "" if args.no_color else DIM
    cyan = "" if args.no_color else CYAN
    reset = "" if args.no_color else RESET
    tags = " ".join(str(line[k]) for k in ("request_id", "run_id", "case") if line.get(k))
    if "duration_ms" in line:
        tags += f" {line['duration_ms']}ms"
    out = (f"{dim}{line.get('ts', '')[11:23]} #{line.get('seq')}{reset} {color}{line.get('level', ''):<5}{reset} "
           f"{cyan}{line.get('component', ''):<8}{reset} {line.get('event', ''):<24} {line.get('msg', '')}")
    if tags.strip():
        out += f"  {dim}[{tags.strip()}]{reset}"
    data = line.get("data") or {}
    if args.data and data:
        out += "\n    " + json.dumps(data, ensure_ascii=False)[:2000]
    elif data.get("traceback"):
        out += f"\n{color}{data['traceback'].rstrip()}{reset}"
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--component", help="comma-separated: api,grok,executor,…")
    ap.add_argument("--level", default="INFO", help="minimum level: INFO | WARN | ERROR")
    ap.add_argument("--request-id")
    ap.add_argument("--run-id")
    ap.add_argument("--case")
    ap.add_argument("--grep", help="substring anywhere in the line")
    ap.add_argument("-n", "--lines", type=int, default=50, help="last N matching lines (0 = all)")
    ap.add_argument("-f", "--follow", action="store_true")
    ap.add_argument("--data", action="store_true", help="show the data field")
    ap.add_argument("--file", help="explicit log file")
    ap.add_argument("--no-color", action="store_true")
    args = ap.parse_args()

    path = Path(args.file) if args.file else newest_log()
    if not path or not path.exists():
        sys.stderr.write(f"no log files in {LOG_DIR}\n")
        return 1
    sys.stderr.write(f"== {path}\n")

    with open(path, encoding="utf-8") as fh:
        selected = []
        for raw in fh:
            try:
                line = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if matches(line, args):
                selected.append(line)
        tail = selected[-args.lines:] if args.lines else selected
        for line in tail:
            sys.stdout.write(render(line, args) + "\n")
        sys.stdout.flush()
        if not args.follow:
            return 0
        try:
            while True:
                raw = fh.readline()
                if not raw:
                    newer = newest_log()
                    if not args.file and newer and newer != path:  # server restarted → new file
                        path = newer
                        sys.stderr.write(f"== {path}\n")
                        fh.close()
                        fh = open(path, encoding="utf-8")
                        continue
                    time.sleep(0.3)
                    continue
                try:
                    line = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if matches(line, args):
                    sys.stdout.write(render(line, args) + "\n")
                    sys.stdout.flush()
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())

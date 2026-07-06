#!/usr/bin/env python3
import argparse
import os
import signal
import subprocess
import sys
import time
from pathlib import Path


DEFAULT_IGNORES = {
    ".git",
    ".idea",
    ".vscode",
    ".venv",
    "__pycache__",
    "node_modules",
    "dist",
    "logs",
    ".umi",
    ".pytest_cache",
}


def iter_files(path: Path, ignored_names: set[str]):
    if path.is_file():
        if path.name not in ignored_names:
            yield path
        return

    if not path.exists():
        return

    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in ignored_names]
        for name in files:
            if name in ignored_names:
                continue
            yield Path(root) / name


def snapshot(paths: list[Path], ignored_names: set[str]) -> dict[str, int]:
    state: dict[str, int] = {}
    for path in paths:
        for file_path in iter_files(path, ignored_names):
            try:
                state[str(file_path)] = file_path.stat().st_mtime_ns
            except FileNotFoundError:
                continue
    return state


def terminate_process(proc: subprocess.Popen | None):
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(
        description="Restart a child process when files under watched paths change."
    )
    parser.add_argument(
        "--watch",
        action="append",
        required=True,
        help="File or directory to watch. Can be passed multiple times.",
    )
    parser.add_argument(
        "--ignore",
        action="append",
        default=[],
        help="Ignored file or directory name. Can be passed multiple times.",
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Polling interval in seconds.",
    )
    parser.add_argument(
        "command",
        nargs=argparse.REMAINDER,
        help="Command to run. Prefix the command with --.",
    )
    args = parser.parse_args()

    command = list(args.command)
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("missing command to run")

    watch_paths = [Path(item) for item in args.watch]
    ignored_names = DEFAULT_IGNORES | set(args.ignore)

    stop = False
    child: subprocess.Popen | None = None

    def handle_signal(signum, _frame):
        nonlocal stop
        stop = True
        terminate_process(child)
        raise SystemExit(128 + signum)

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    last_snapshot = snapshot(watch_paths, ignored_names)

    while not stop:
        print(f"[watcher] starting: {' '.join(command)}", flush=True)
        child = subprocess.Popen(command)

        while not stop:
            time.sleep(args.interval)
            current_snapshot = snapshot(watch_paths, ignored_names)

            if child.poll() is not None:
                print(
                    f"[watcher] process exited with code {child.returncode}, restarting...",
                    flush=True,
                )
                last_snapshot = current_snapshot
                break

            if current_snapshot != last_snapshot:
                print("[watcher] file change detected, restarting...", flush=True)
                last_snapshot = current_snapshot
                terminate_process(child)
                break


if __name__ == "__main__":
    main()

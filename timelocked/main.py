#!/usr/bin/env python3
"""Track screen lock/unlock times via dbus."""

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

LOG_FILE = Path.home() / ".timelocked.jsonl"


def get_log_file() -> Path:
    return LOG_FILE


def parse_log() -> list[dict]:
    """Read all events from log file."""
    log_file = get_log_file()
    if not log_file.exists():
        return []
    
    events = []
    for line in log_file.read_text().strip().split("\n"):
        if line:
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return events


def log_event(event_type: str):
    """Append an event to the log."""
    log_file = get_log_file()
    entry = {
        "time": datetime.now().isoformat(),
        "event": event_type,
    }
    with open(log_file, "a") as f:
        f.write(json.dumps(entry) + "\n")
    print(f"{entry['time']} {event_type}")


def calculate_unlocked_time(since: datetime | None = None) -> timedelta:
    """Calculate total unlocked time, optionally since a given datetime."""
    events = parse_log()
    
    if not events:
        return timedelta(0)
    
    total = timedelta(0)
    last_unlock = None
    
    for event in events:
        event_time = datetime.fromisoformat(event["time"])
        
        if since and event_time < since:
            # Track state but don't count time before 'since'
            if event["event"] == "UNLOCKED":
                last_unlock = since  # Start counting from 'since'
            else:
                last_unlock = None
            continue
        
        if event["event"] == "UNLOCKED":
            last_unlock = event_time
        elif event["event"] == "LOCKED" and last_unlock:
            total += event_time - last_unlock
            last_unlock = None
    
    # If currently unlocked, add time until now
    if last_unlock:
        total += datetime.now() - last_unlock
    
    return total


def format_duration(td: timedelta) -> str:
    """Format timedelta as human readable string."""
    total_seconds = int(td.total_seconds())
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    
    if hours:
        return f"{hours}h {minutes}m"
    elif minutes:
        return f"{minutes}m {seconds}s"
    else:
        return f"{seconds}s"


def daemon():
    """Run the dbus monitor daemon."""
    print(f"Logging to {get_log_file()}")
    
    proc = subprocess.Popen(
        ["dbus-monitor", "--session", "interface='org.freedesktop.ScreenSaver'"],
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    
    try:
        for line in proc.stdout:
            if "boolean true" in line:
                log_event("LOCKED")
            elif "boolean false" in line:
                log_event("UNLOCKED")
    except KeyboardInterrupt:
        proc.terminate()


def main():
    parser = argparse.ArgumentParser(description="Track screen lock/unlock times")
    parser.add_argument("--daemon", "-d", action="store_true", help="Run the dbus monitor daemon")
    parser.add_argument("--unlocked", "--un", action="store_true", help="Show total unlocked time today")
    parser.add_argument("--since", "-s", type=str, help="Calculate unlocked time since (ISO datetime or 'today')")
    parser.add_argument("--log", "-l", action="store_true", help="Show recent log entries")
    parser.add_argument("--log-file", action="store_true", help="Print log file path")
    
    args = parser.parse_args()
    
    if args.log_file:
        print(get_log_file())
        return
    
    if args.daemon:
        daemon()
        return
    
    if args.log:
        events = parse_log()
        for event in events[-20:]:
            print(f"{event['time']} {event['event']}")
        return
    
    if args.unlocked:
        since = None
        if args.since:
            if args.since == "today":
                since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            else:
                since = datetime.fromisoformat(args.since)
        else:
            # Default to today
            since = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        
        unlocked = calculate_unlocked_time(since)
        print(format_duration(unlocked))
        return
    
    # Default: show status
    events = parse_log()
    if events:
        last = events[-1]
        state = "UNLOCKED" if last["event"] == "UNLOCKED" else "LOCKED"
        print(f"Currently: {state}")
        print(f"Last event: {last['time']}")
    else:
        print("No events logged yet. Run 'timelocked --daemon' to start logging.")
    
    # Show today's unlocked time
    since_today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    unlocked = calculate_unlocked_time(since_today)
    print(f"Unlocked today: {format_duration(unlocked)}")


if __name__ == "__main__":
    main()
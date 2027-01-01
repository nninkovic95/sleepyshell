#!/usr/bin/env -S python3 -I
"""A live view of the ClamAV scan for a terminal: clamscan prints only infected files and a summary, so its log alone
stays empty for hours. Shows the state, the time since the start, CPU time, memory and the last log lines; when the scan
ends, the summary stays until Enter.

    clamscan_status.py UNIT PAUSE_UNIT [--files] [--once]

--files also shows the file the scan reads now. The scan runs as root, so this asks sudo for one fixed `find` on the
scan's open files; nothing else here is root. --once prints one view and exits (the test).
"""
import shutil
import subprocess
import sys
import time

INTERVAL = 2


def run(argv):
    return subprocess.run(argv, stdout=subprocess.PIPE, text=True, errors="replace").stdout


def clean(line):
    # file names come from anywhere: a control character could drive the terminal
    return "".join(c if c.isprintable() else "?" for c in line)


def show(unit):
    wanted = "ActiveState,MainPID,ExecMainStartTimestamp,CPUUsageNSec,MemoryCurrent"
    out = run(["systemctl", "show", "--timestamp=unix", "-p", wanted, unit])
    return dict(line.split("=", 1) for line in out.splitlines() if "=" in line)


def number(text):
    # "[not set]" and "" count as unknown
    return int(text) if text.isdigit() else None


def duration(seconds):
    return f"{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}"


def open_files(pid):
    out = run(["sudo", "find", f"/proc/{pid}/fd", "-type", "l", "-printf", "%l\\0"])
    return [p for p in out.split("\0") if p.startswith("/") and not p.startswith("/dev/")]


def view(unit, pause_unit, files):
    """The lines of one view, and whether the scan still runs."""
    info = show(unit)
    running = info.get("ActiveState") == "activating"
    start = number(info.get("ExecMainStartTimestamp", "").lstrip("@"))
    lines = []
    if running:
        paused = run(["systemctl", "is-active", pause_unit]).strip() == "active"
        cpu = number(info.get("CPUUsageNSec", ""))
        memory = number(info.get("MemoryCurrent", ""))
        lines.append("ClamAV scan: " + ("PAUSED" if paused else "running"))
        if start is not None:
            lines.append("Started:     " + duration(max(0, int(time.time()) - start)) + " ago")
        if cpu is not None:
            lines.append("CPU time:    " + duration(cpu // 10**9))
        if memory is not None:
            lines.append(f"Memory:      {memory / 2**30:.1f} GiB")
        pid = number(info.get("MainPID", ""))
        if files and pid:
            lines.append("Reading:     " + clean(", ".join(open_files(pid)) or "-"))
    else:
        lines.append("ClamAV scan: not running")
    since = ["--since", f"@{start}"] if start is not None else []
    log = run(["journalctl", "-u", unit, "-o", "cat", "--no-pager", "-n", "20", *since])
    lines.append("")
    lines.append("Log (infected files, then the summary):")
    lines.extend(clean(line) for line in log.splitlines())
    return lines, running


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__)
    once = "--once" in sys.argv
    files = "--files" in sys.argv
    if files and subprocess.run(["sudo", "-v"]).returncode != 0:
        files = False
    while True:
        lines, running = view(args[0], args[1], files)
        width = shutil.get_terminal_size().columns
        if not once:
            print("\033[H\033[2J", end="")
        # a long path is cut at its start: the file's name is what tells it apart
        print("\n".join(line if once or len(line) <= width else line[:13] + "..." + line[-(width - 16):] for line in lines),
              flush=True)
        if once:
            return
        if not running:
            input("\nPress Enter to close.")
            return
        time.sleep(INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass

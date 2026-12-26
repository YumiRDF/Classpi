"""Track only a foreground ClassPi process started by our wrapper, never kill by port."""

import os
import signal
import sys
from pathlib import Path


def identity(pid: int) -> str:
    # Fields after the final ')' begin with Linux proc field 3; field 22 is starttime.
    return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[19]


def matches(pid: int, ticks: str, root: Path) -> bool:
    proc = Path(f"/proc/{pid}")
    try:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        return (
            proc.stat().st_uid == os.getuid()
            and identity(pid) == ticks
            and (proc / "cwd").resolve(strict=True) == root
            and args == [os.fsencode(root / ".venv/bin/python"), b"-m", b"smart_classroom", b""]
        )
    except (OSError, ValueError, IndexError):
        return False


def main() -> int:
    action, directory, source, *extra = sys.argv[1:]
    root = Path(source)
    receipt = Path(directory) / "classpi-process"
    if receipt.is_symlink() or (
        receipt.exists() and (not receipt.is_file() or receipt.stat().st_uid != os.getuid())
    ):
        print("ClassPi stopped: unexpected process receipt.", file=sys.stderr)
        return 1
    if action == "preflight":
        # An older foreground start may not have a wrapper receipt. Leave it
        # and its environment untouched; the user must stop it explicitly.
        for proc in Path("/proc").iterdir():
            if not proc.name.isdecimal():
                continue
            try:
                if matches(int(proc.name), identity(int(proc.name)), root):
                    print(
                        "ClassPi stopped: this checkout already has a running server.",
                        file=sys.stderr,
                    )
                    return 1
            except (OSError, ValueError, IndexError):
                continue
        return 0
    if action == "record":
        pid = int(extra[0])
        temporary = receipt.with_name(f"classpi-process.{pid}.tmp")
        with temporary.open("x", encoding="ascii") as output:
            output.write(f"{pid} {identity(pid)}\n")
        temporary.replace(receipt)
        return 0
    try:
        pid_text, ticks = receipt.read_text(encoding="ascii").split()
        pid = int(pid_text)
        if pid <= 1:
            raise ValueError
        # A pidfd refers to the same process even if the numeric PID is reused.
        descriptor = os.pidfd_open(pid)
    except (OSError, ValueError, AttributeError):
        print("ClassPi: no managed foreground server found; an older server may be separate.")
        return 0 if action == "status" else 1
    try:
        if not matches(pid, ticks, root):
            print("ClassPi: no matching managed server; no process was stopped.")
            return 0 if action == "status" else 1
        if action == "status":
            print(
                f"ClassPi: managed server process is running (PID {pid}). Check the displayed URL."
            )
        else:
            signal.pidfd_send_signal(descriptor, signal.SIGTERM)
            print("ClassPi: stop requested. Check status again to confirm.")
        return 0
    except ProcessLookupError:
        print("ClassPi: server has already stopped.")
        return 0
    finally:
        os.close(descriptor)


if __name__ == "__main__":
    raise SystemExit(main())

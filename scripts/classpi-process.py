"""Track only a foreground ClassPi process started by our wrapper, never kill by port."""

import fcntl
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


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()


def possible_writer(proc: Path, root: Path) -> bool:
    # Any same-checkout Python or Uvicorn process is conservative evidence
    # that the environment might be in use, even with alternate argv.
    if int(proc.name) == os.getpid():
        return False
    try:
        if proc.stat().st_uid != os.getuid():
            return False
        args = (proc / "cmdline").read_bytes().split(b"\0")
        if not args or not args[0]:
            return False
        executable = Path(os.fsdecode(args[0])).name
        looks_python = executable.startswith("python") or executable.startswith("uvicorn")
        if not looks_python:
            return False
        cwd = (proc / "cwd").resolve(strict=True)
        return cwd == root or any(item.startswith(os.fsencode(root) + b"/") for item in args)
    except FileNotFoundError:
        return False  # process exited
    except PermissionError:
        # A same-user inaccessible process cannot be safely ruled out.
        return True
    except (OSError, ValueError):
        return True


def state_available(state: Path) -> bool:
    lock = state / "collector.lock"
    if lock.is_symlink():
        return False
    if not lock.exists():
        return True
    try:
        if not lock.is_file() or lock.stat().st_uid != os.getuid():
            return False
        fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        finally:
            os.close(fd)
    except OSError:
        return False


def main() -> int:
    os.umask(0o077)
    action, directory, source, *extra = sys.argv[1:]
    root = Path(source)
    receipt = Path(directory) / "classpi-process"
    if receipt.is_symlink() or (
        receipt.exists()
        and (
            not receipt.is_file()
            or receipt.stat().st_uid != os.getuid()
            or receipt.stat().st_mode & 0o777 != 0o600
        )
    ):
        print("ClassPi stopped: unexpected process receipt.", file=sys.stderr)
        return 1
    if action == "preflight":
        if extra and not state_available(Path(extra[0])):
            print("ClassPi stopped: state collector lock is in use or unknown.", file=sys.stderr)
            return 1
        for proc in Path("/proc").iterdir():
            if proc.name.isdecimal() and possible_writer(proc, root):
                print(
                    "ClassPi stopped: this checkout may already have a Python server.",
                    file=sys.stderr,
                )
                return 1
        return 0
    if action == "record":
        pid = int(extra[0])
        temporary = receipt.with_name(f"classpi-process.{pid}.tmp")
        with temporary.open("x", encoding="ascii") as output:
            output.write(f"{boot_id()} {pid} {identity(pid)}\n")
        temporary.replace(receipt)
        return 0
    try:
        saved_boot, pid_text, ticks = receipt.read_text(encoding="ascii").split()
        if saved_boot != boot_id():
            raise ValueError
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

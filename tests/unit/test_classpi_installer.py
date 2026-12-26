"""Installer checks run on an isolated throwaway Git checkout, never on a Pi."""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True).strip()


@pytest.fixture
def checkout(tmp_path):
    root = tmp_path / "Classpi"
    root.mkdir()
    git(root, "init", "-q")
    git(root, "config", "user.email", "fixture@example.invalid")
    git(root, "config", "user.name", "Fixture")
    scripts = root / "scripts"
    scripts.mkdir()
    for name in ("classpi.sh", "classpi-source.sh", "classpi-process.py"):
        shutil.copyfile(ROOT / "scripts" / name, scripts / name)
    # A stand-in for the guarded installer/start entry points: no real install.
    (scripts / "install-pi.sh").write_text(
        "#!/bin/bash\nset -e\nsource scripts/classpi-source.sh\n"
        "classpi_approved_sha >/dev/null\n"
        '[[ "${1-}" == --dry-run ]] || printf installed > .git/setup-observed\n'
    )
    (scripts / "start-pi.sh").write_text(
        "#!/bin/bash\nset -e\nsource scripts/classpi-source.sh\n"
        "classpi_approved_sha >/dev/null\n"
        '[[ " $* " == *" --dry-run "* ]] || printf started > .git/start-observed\n'
    )
    git(root, "add", ".")
    git(root, "commit", "-qm", "test fixture")
    return root, git(root, "rev-parse", "HEAD")


def cli(root, *args):
    env = os.environ.copy()
    env.pop("CLASSPI_APPROVED_SHA", None)
    return subprocess.run(
        ["bash", "scripts/classpi.sh", *args],
        cwd=root,
        env=env,
        text=True,
        capture_output=True,
        timeout=15,
    )


@pytest.mark.skipif(os.geteuid() == 0, reason="wrapper intentionally refuses root")
def test_setup_dry_run_and_repeat(checkout):
    root, sha = checkout
    receipt = root / ".git/classpi-approved-source"
    assert cli(root, "setup", "--approved-sha", sha, "--dry-run").returncode == 0
    assert not receipt.exists()
    assert not (root / ".git/setup-observed").exists()
    assert cli(root, "setup", "--approved-sha", sha, "--lan").returncode == 0
    assert receipt.read_text().strip() == sha
    assert (root / ".git/setup-observed").read_text() == "installed"
    assert (root / ".git/start-observed").read_text() == "started"
    assert cli(root, "setup", "--approved-sha", sha).returncode == 0
    assert cli(root, "start", "--lan").returncode == 0
    assert cli(root, "setup", "--approved-sha", "0" * 40).returncode != 0
    assert receipt.read_text().strip() == sha


@pytest.mark.skipif(os.geteuid() == 0, reason="wrapper intentionally refuses root")
def test_clean_exact_source_required(checkout):
    root, sha = checkout
    assert cli(root, "setup", "--approved-sha", "0" * 40, "--dry-run").returncode != 0
    assert cli(root, "start").returncode != 0
    (root / "untracked").write_text("keep this")
    assert cli(root, "setup", "--approved-sha", sha).returncode != 0
    assert (root / "untracked").read_text() == "keep this"
    assert not (root / ".git/setup-observed").exists()


@pytest.mark.skipif(
    not hasattr(os, "pidfd_open") or sys.platform != "linux", reason="Linux Pi process identity"
)
def test_stop_refuses_unrelated_or_reused_pid(tmp_path):
    root = tmp_path / "Classpi"
    root.mkdir()
    helper = ROOT / "scripts/classpi-process.py"
    meta = tmp_path / "meta"
    meta.mkdir()
    sleeper = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(30)"], cwd=root)
    try:
        proc_args = [sys.executable, "-I", str(helper)]
        subprocess.run([*proc_args, "record", str(meta), str(root), str(sleeper.pid)], check=True)
        result = subprocess.run([*proc_args, "stop", str(meta), str(root)], capture_output=True)
        assert result.returncode != 0
        assert sleeper.poll() is None
        receipt = meta / "classpi-process"
        receipt.write_text(f"{sleeper.pid} 0\n")
        assert subprocess.run([*proc_args, "stop", str(meta), str(root)]).returncode != 0
        assert sleeper.poll() is None
    finally:
        sleeper.terminate()
        sleeper.wait(timeout=5)


@pytest.mark.skipif(
    not hasattr(os, "pidfd_open") or sys.platform != "linux", reason="Linux Pi process identity"
)
def test_exact_managed_process_can_stop(tmp_path):
    root = tmp_path / "Classpi"
    root.mkdir()
    python = root / ".venv/bin/python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    (root / "smart_classroom.py").write_text("import time\ntime.sleep(30)\n")
    meta = tmp_path / "meta"
    meta.mkdir()
    server = subprocess.Popen([str(python), "-m", "smart_classroom"], cwd=root)
    proc_args = [sys.executable, "-I", str(ROOT / "scripts/classpi-process.py")]
    try:
        # Wait until the child command has been installed by exec.
        for _ in range(50):
            args = Path(f"/proc/{server.pid}/cmdline").read_bytes()
            if b"smart_classroom" in args:
                break
            time.sleep(0.01)
        subprocess.run([*proc_args, "record", str(meta), str(root), str(server.pid)], check=True)
        status = subprocess.run(
            [*proc_args, "status", str(meta), str(root)], capture_output=True, text=True
        )
        assert "managed server process is running" in status.stdout
        assert subprocess.run([*proc_args, "preflight", str(meta), str(root)]).returncode != 0
        subprocess.run([*proc_args, "stop", str(meta), str(root)], check=True)
        server.wait(timeout=5)
    finally:
        if server.poll() is None:
            server.terminate()
            server.wait(timeout=5)

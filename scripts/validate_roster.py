"""Validate the versioned worker roster against its Markdown instructions."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def validate():
    roster = json.loads((ROOT / "agents/manifest.json").read_text())
    assert SEMVER.fullmatch(roster["baseline_version"]), "invalid common version"
    baseline = ROOT / roster["baseline_file"]
    assert hashlib.sha256(baseline.read_bytes()).hexdigest() == roster["baseline_sha256"]
    workers = roster["workers"]
    index = {x["id"]: x for x in workers}
    assert len(index) == len(workers), "duplicate ID"
    assert index["kiwi"]["parent_id"] is None, "invalid root"
    paths = set()
    for worker in workers:
        ident = worker["id"]
        assert re.fullmatch(r"[a-z0-9_-]+", ident), f"invalid ID: {ident}"
        assert SEMVER.fullmatch(worker["instruction_version"]), f"invalid version: {ident}"
        assert worker["membership"] in ("active", "retired"), "invalid membership"
        path = (ROOT / worker["instruction_file"]).resolve()
        assert path.is_relative_to(ROOT / "agents") and path.is_file(), (
            f"missing instruction: {ident}"
        )
        assert path not in paths, f"duplicate instruction file: {ident}"
        paths.add(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == worker["instruction_sha256"], (
            f"hash mismatch: {ident}"
        )
        if ident != "kiwi":
            parent = worker["parent_id"]
            visited = {ident}
            while parent is not None:
                assert parent in index and parent not in visited, (
                    f"missing parent or cycle for {ident}"
                )
                visited.add(parent)
                parent = index[parent]["parent_id"]
            assert "kiwi" in visited, f"worker not rooted at overseer: {ident}"
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/update_team_rundown.py"), "--check"],
        check=True,
    )
    print(f"Roster verified: {len(workers)} workers, baseline {roster['baseline_version']}")


if __name__ == "__main__":
    validate()

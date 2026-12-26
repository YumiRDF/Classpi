"""Validate only the public educational role summaries and roster."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def validate():
    roster = json.loads((ROOT / "agents/manifest.json").read_text(encoding="utf-8"))
    assert set(roster) == {"schema_version", "baseline_version", "workers"}
    assert roster["schema_version"] == 2
    assert SEMVER.fullmatch(roster["baseline_version"])
    workers = roster["workers"]
    index = {x["id"]: x for x in workers}
    assert len(index) == len(workers) and index["kiwi"]["parent_id"] is None
    paths = set()
    for w in workers:
        assert set(w) == {
            "id",
            "display_name",
            "role",
            "parent_id",
            "membership",
            "role_file",
            "role_version",
        }, "public roster contains unexpected fields"
        ident = w["id"]
        assert re.fullmatch(r"[a-z0-9_-]+", ident)
        assert w["membership"] in {"active", "retired"}
        assert SEMVER.fullmatch(w["role_version"])
        path = (ROOT / w["role_file"]).resolve()
        assert path.is_relative_to(ROOT / "agents") and path.is_file() and path not in paths
        assert f"v{w['role_version']}" in path.read_text(encoding="utf-8").splitlines()[0]
        paths.add(path)
        if ident != "kiwi":
            parent = w["parent_id"]
            visited = {ident}
            while parent is not None:
                assert parent in index and parent not in visited
                visited.add(parent)
                parent = index[parent]["parent_id"]
            assert "kiwi" in visited
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/update_team_rundown.py"), "--check"], check=True
    )
    print(f"Public role summaries verified: {len(workers)} workers, v{roster['baseline_version']}")


if __name__ == "__main__":
    validate()

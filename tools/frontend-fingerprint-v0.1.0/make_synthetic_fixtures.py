"""Create new local synthetic fixtures from the exact reviewed frontend; no HTTP."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fingerprint import CAPTURE_SCHEMA, inspect_source, reference


def create(source, target, *, mismatch=False):
    manifest = reference()
    if not all(row["result"] == "MATCH" for row in inspect_source(source, manifest)):
        raise ValueError("source not reviewed frontend")
    target.mkdir(parents=True, exist_ok=False)
    responses = []
    for row in manifest["entries"]:
        data = (source / row["source_path"]).read_bytes()
        if mismatch and row["request_path"] == "/assets/dashboard.js":
            # Same length, one byte differs; root and other assets still match.
            assert data
            data = data[:-1] + bytes([data[-1] ^ 1])
        body = target / row["body_path"]
        body.parent.mkdir(parents=True, exist_ok=True)
        body.write_bytes(data)
        responses.append({"path": row["request_path"], "status": 200})
    (target / "capture.json").write_text(
        json.dumps(
            {
                "schema": CAPTURE_SCHEMA,
                "body_representation": "decoded_full_http_body",
                "capture_kind": "synthetic_fixture",
                "responses": responses,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    create(args.source_root, args.output / "matching")
    create(args.source_root, args.output / "mixed-assets-mismatch", mismatch=True)

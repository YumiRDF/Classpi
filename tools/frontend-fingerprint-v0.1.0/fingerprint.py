"""Offline exact-byte comparison. Never captures a response or contacts a server."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

VERSION = "RITSU-FE-FP-001 v0.1.0"
REFERENCE = Path(__file__).with_name("reviewed-frontend.json")
EXPECTED_REFERENCE_SHA256 = (
    "e8e35b9dbae9694e34e4dd5d3f20022095032fdb0654d811c8dac37562f1a200"
)
CAPTURE_SCHEMA = "classpi-saved-frontend-v1"
LIMITATION = (
    "Saved-byte identity only; capture provenance, live target, backend/API, "
    "hardware, physical operation, installation and release acceptance are NOT VERIFIED."
)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("ascii")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def git_blob(data):
    return hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    ).hexdigest()


def read_json(path):
    def no_duplicate_keys(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON key")
            result[key] = value
        return result

    return json.loads(
        path.read_text(encoding="utf-8"), object_pairs_hook=no_duplicate_keys
    )


def reference():
    manifest = read_json(REFERENCE)
    if sha256(canonical(manifest)) != EXPECTED_REFERENCE_SHA256:
        raise ValueError("reviewed manifest fingerprint differs")
    if (
        manifest["schema"] != "classpi-reviewed-frontend-v1"
        or manifest["reference_version"] != VERSION
    ):
        raise ValueError("unsupported reviewed manifest")
    return manifest


def inspect_source(source_root, manifest):
    result = []
    for entry in manifest["entries"]:
        try:
            data = (source_root / entry["source_path"]).read_bytes()
        except OSError:
            result.append(
                {"path": entry["request_path"], "result": "SOURCE_BODY_MISSING"}
            )
            continue
        actual = sha256(data)
        match = (
            len(data) == entry["bytes"]
            and actual == entry["sha256"]
            and git_blob(data) == entry["git_blob"]
        )
        result.append(
            {
                "path": entry["request_path"],
                "result": "MATCH" if match else "SOURCE_MISMATCH",
                "actual_sha256": actual,
                "actual_bytes": len(data),
            }
        )
    return result


def capture_metadata(capture_dir, expected_paths):
    manifest = read_json(capture_dir / "capture.json")
    if not isinstance(manifest, dict) or set(manifest) != {
        "schema",
        "body_representation",
        "capture_kind",
        "responses",
    }:
        raise ValueError("unexpected capture metadata format")
    if (
        manifest["schema"] != CAPTURE_SCHEMA
        or manifest["body_representation"] != "decoded_full_http_body"
    ):
        raise ValueError("unsupported capture schema or body representation")
    if manifest["capture_kind"] not in (
        "synthetic_fixture",
        "saved_response_unverified_origin",
    ):
        raise ValueError("unsupported capture kind")
    if not isinstance(manifest["responses"], list):
        raise TypeError("responses must be a list")
    responses = {}
    for row in manifest["responses"]:
        if not isinstance(row, dict) or set(row) != {"path", "status"}:
            raise ValueError("response rows must contain exactly path and HTTP status")
        path, status = row["path"], row["status"]
        if not isinstance(path, str) or path not in expected_paths or path in responses:
            raise ValueError("unexpected or duplicate response path")
        if type(status) is not int or not 100 <= status <= 599:
            raise ValueError("invalid HTTP status")
        responses[path] = status
    return manifest["capture_kind"], responses


def inspect_capture(capture_dir, manifest):
    expected_paths = {entry["request_path"] for entry in manifest["entries"]}
    kind, responses = capture_metadata(capture_dir, expected_paths)
    rows = []
    for entry in manifest["entries"]:
        path = entry["request_path"]
        row = {
            "path": path,
            "expected_sha256": entry["sha256"],
            "expected_bytes": entry["bytes"],
            "status": responses.get(path),
        }
        if path not in responses:
            row["result"] = "MISSING_RESPONSE"
        elif responses[path] != 200:
            row["result"] = "NON_200_RESPONSE"
        else:
            try:
                saved = (capture_dir / entry["body_path"]).read_bytes()
            except OSError:
                row["result"] = "MISSING_BODY"
            else:
                row.update(actual_sha256=sha256(saved), actual_bytes=len(saved))
                row["result"] = (
                    "MATCH"
                    if row["actual_sha256"] == entry["sha256"]
                    and len(saved) == entry["bytes"]
                    else "BODY_MISMATCH"
                )
        rows.append(row)
    return kind, rows


def evaluate(source_root, capture_dir):
    try:
        manifest = reference()
    except (OSError, ValueError, UnicodeError):
        return {
            "helper_version": VERSION,
            "result": "INVALID_REFERENCE_MANIFEST",
            "reviewed_frontend_source_verified": False,
            "limitation": LIMITATION,
            "physical_acceptance": "NOT VERIFIED",
            "target_provenance": "NOT VERIFIED",
            "live_target_tested": False,
        }
    report = {
        "helper_version": VERSION,
        "reviewed_source_repository": manifest["source_repository"],
        "reviewed_source_commit": manifest["source_commit"],
        "reviewed_manifest_sha256": sha256(canonical(manifest)),
        "expected_response_count": len(manifest["entries"]),
        "limitation": LIMITATION,
        "reviewed_frontend_source_verified": False,
        "physical_acceptance": "NOT VERIFIED",
        "target_provenance": "NOT VERIFIED",
        "live_target_tested": False,
    }
    source_rows = inspect_source(source_root, manifest)
    report["source_results"] = source_rows
    if any(row["result"] != "MATCH" for row in source_rows):
        return {**report, "result": "INVALID_REFERENCE_SOURCE"}
    report["reviewed_frontend_source_verified"] = True
    try:
        kind, rows = inspect_capture(capture_dir, manifest)
    except OSError:
        return {
            **report,
            "result": "INVALID_CAPTURE",
            "capture_error": "capture metadata missing or unreadable",
        }
    except (ValueError, UnicodeError, TypeError) as exc:
        return {**report, "result": "INVALID_CAPTURE", "capture_error": str(exc)}
    counts = {
        state: sum(row["result"] == state for row in rows)
        for state in (
            "MATCH",
            "BODY_MISMATCH",
            "MISSING_RESPONSE",
            "NON_200_RESPONSE",
            "MISSING_BODY",
        )
    }
    incomplete = sum(
        counts[state]
        for state in ("MISSING_RESPONSE", "NON_200_RESPONSE", "MISSING_BODY")
    )
    state = (
        "MISMATCH_REVIEWED_FRONTEND"
        if counts["BODY_MISMATCH"]
        else "INCOMPLETE_CAPTURE"
        if incomplete
        else "MATCH_REVIEWED_FRONTEND"
    )
    return {
        **report,
        "capture_kind": kind,
        "result": state,
        "counts": counts,
        "capture_complete": incomplete == 0,
        "responses": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-root",
        type=Path,
        required=True,
        help="local reviewed source checkout; verified against pinned frontend manifest",
    )
    parser.add_argument(
        "--capture",
        type=Path,
        required=True,
        help="local saved bodies and minimal response-status metadata",
    )
    args = parser.parse_args(argv)
    report = evaluate(args.source_root, args.capture)
    print(json.dumps(report, indent=2, sort_keys=True))
    return {
        "MATCH_REVIEWED_FRONTEND": 0,
        "MISMATCH_REVIEWED_FRONTEND": 1,
        "INCOMPLETE_CAPTURE": 2,
        "INVALID_CAPTURE": 2,
        "INVALID_REFERENCE_SOURCE": 3,
        "INVALID_REFERENCE_MANIFEST": 3,
    }[report["result"]]


if __name__ == "__main__":
    sys.exit(main())

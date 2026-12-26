#!/usr/bin/env python3
"""Recompute the governance-event integrity-digest vectors from the published recipes."""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RECIPES = ROOT / "semantics" / "governance_event"
VECTORS = ROOT / "test-vectors" / "semantics"
# Evidence names v1 by this hash, so its bytes never change.
V1_HASH = "7d3f447e215ca53dd5add04b4a62b4223d28ad22210b5a3df8fcbc85f5dbe440"
ADDED_IN_V2 = ["session_id", "caller_event_id"]


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256(value: Any) -> str:
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _event_hash(event: dict[str, Any], fields: list[str]) -> str:
    material = {name: event.get(name) for name in fields}
    payload = event.get("payload_json")
    material["payload_json"] = payload if isinstance(payload, dict) else {}
    return _sha256(material)


def main() -> int:
    errors: list[str] = []

    def expect(ok: bool, message: str) -> None:
        if not ok:
            errors.append(message)

    v1_path = RECIPES / "integrity_digest_v1.json"
    expect(
        hashlib.sha256(v1_path.read_bytes()).hexdigest() == V1_HASH,
        "integrity_digest_v1.json changed; publish a new version instead",
    )
    v1, v2 = (
        _load(RECIPES / f"integrity_digest_{version}.json")["body"] for version in ("v1", "v2")
    )
    v1_fields = v1["event_integrity_hash"]["material_order"]
    v2_fields = v2["event_integrity_hash"]["material_order"]
    expect(
        [name for name in v2_fields if name not in ADDED_IN_V2] == v1_fields
        and sorted(set(v2_fields) - set(v1_fields)) == sorted(ADDED_IN_V2),
        "v2 must hash the v1 fields and only session_id and caller_event_id besides",
    )
    expect(
        v1["audit_integrity_digest"] == v2["audit_integrity_digest"],
        "the rules for the digest event differ between v1 and v2",
    )

    v1_vector = _load(VECTORS / "governance_event_integrity_digest_v1.json")
    cases = [("v1", v1_vector, v1_fields)]
    cases += [
        (f"v2 {case['name']}", case, v2_fields)
        for case in _load(VECTORS / "governance_event_integrity_digest_v2.json")["cases"]
    ]
    for name, case, fields in cases:
        event, output = case["input"]["event"], case["output"]
        covered = case["input"]["covered_events"]
        expect(_event_hash(event, fields) == output["event_hash"], f"{name}: event_hash")
        expect(covered[0]["event_hash"] == output["event_hash"], f"{name}: covered event_hash")
        expect(_sha256(covered) == output["batch_hash"], f"{name}: batch_hash")
        if "event_hash_under_v1" in output:
            other = _event_hash(event, v1_fields)
            expect(other == output["event_hash_under_v1"], f"{name}: event_hash_under_v1")
            expect(other != output["event_hash"], f"{name}: v1 and v2 give the same hash")

    for error in errors:
        print(f"FAIL: {error}", file=sys.stderr)
    if not errors:
        print(f"integrity digest recipes: {len(cases)} vectors OK")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())

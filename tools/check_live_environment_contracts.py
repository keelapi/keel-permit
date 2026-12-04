#!/usr/bin/env python3
"""Check the live-capable v2 exact-action contracts.

- committed bytes equal a fresh build (no hand edits, no stale artifacts);
- every v2 vector validates or fails against its schema exactly as declared:
  sandbox and live fact sets pass, a live fact set keeping a demo value fails,
  a v2 fact set carrying the v1 version fails;
- selector v25 is v24 with in-scope selectors replaced in place (same match,
  so selection stays exactly-one) and names only profiles v22 defines;
- fact profiles v22 keep every v21 profile byte-for-byte and pin the digest of
  the v2 schema they name;
- out-of-scope actions (healthcare, benefits, physical, paper trading, Keel-built
  demo connectors) keep their v1 selectors.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_live_environment_registries as builder  # noqa: E402


def _load(path: str):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def validate_live_environment_contracts() -> None:
    errors: list[str] = []
    outputs = builder.build()
    for path, text in outputs.items():
        target = ROOT / path
        if not target.exists() or target.read_text(encoding="utf-8") != text:
            errors.append(f"{path} differs from a fresh build")

    schemas: dict[str, dict] = {}
    for case in _load(builder.VECTORS_PATH)["cases"]:
        schema = schemas.setdefault(case["schema"], _load(case["schema"]))
        try:
            jsonschema.validate(case["facts"], schema)
            ok = True
        except jsonschema.ValidationError:
            ok = False
        if ok != case["valid"]:
            errors.append(
                f"{case['action']} {case['environment']} vector expected valid={case['valid']}"
            )

    previous = _load(f"fact_profiles/v{builder.FACTS_PREVIOUS}.json")["profiles"]
    current = _load(f"fact_profiles/v{builder.FACTS_NEXT}.json")["profiles"]
    if current[: len(previous)] != previous:
        errors.append("fact profiles v22 rewrote a v21 profile")
    profiles = {profile["fact_profile_id"]: profile for profile in current}
    for profile in current[len(previous) :]:
        text = (ROOT / profile["facts_schema"]).read_text(encoding="utf-8")
        digest = "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()
        if profile["facts_schema_digest"] != digest:
            errors.append(f"{profile['fact_profile_id']} pins a stale schema digest")

    selectors = _load(f"semantic_registry/v{builder.SEMANTIC_NEXT}.json")["entries"]
    previous_selectors = _load(f"semantic_registry/v{builder.SEMANTIC_PREVIOUS}.json")["entries"]
    if len(selectors) != len(previous_selectors):
        errors.append("selector v25 must replace selectors in place, not add or drop them")
    for old, new in zip(previous_selectors, selectors, strict=False):
        if old == new:
            continue
        expected = dict(old)
        expected["semantic_id"] = builder._bump(old["semantic_id"])
        expected["fact_profile_id"] = builder._bump(old["fact_profile_id"])
        if new != expected:
            errors.append(f"{old['semantic_id']} changed beyond its v2 identifiers")
    for entry in selectors:
        if entry.get("fact_profile_id") and entry["fact_profile_id"] not in profiles:
            errors.append(f"{entry['semantic_id']} names unknown profile {entry['fact_profile_id']}")

    in_scope = {row[1] for row in builder._scope()}
    for family in builder.FAMILIES:
        schema = _load(builder._v1_schema_path(family))
        for action, (_key, definition) in builder._action_definitions(schema).items():
            v1_profile = definition["properties"]["fact_profile_id"]["const"]
            names = {
                entry.get("fact_profile_id")
                for entry in selectors
                if action in entry["match"].get("action_names", [])
            }
            expected = builder._bump(v1_profile) if action in in_scope else v1_profile
            if expected not in names:
                errors.append(f"{action} should select {expected}, selectors name {sorted(names)}")

    if errors:
        raise ValueError("live-environment contract: " + "; ".join(errors))


def main() -> int:
    try:
        validate_live_environment_contracts()
    except ValueError as exc:
        print(exc)
        return 1
    print("Live-environment v2 contracts are consistent.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

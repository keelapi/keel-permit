#!/usr/bin/env python3
"""Validate the delegate exact facts v2 selector, profile and schema."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SEMANTIC = "keel.action.agent_delegate.v1"
V1_PROFILE = "keel.facts.delegate_exact.v1"
V2_PROFILE = "keel.facts.delegate_exact.v2"
SCHEMA = "schemas/delegate-exact-facts-v2.schema.json"


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _validate_semantic_registry():
    before = load("semantic_registry/v26.json")
    after = load("semantic_registry/v27.json")
    jsonschema.Draft202012Validator(load("semantic_registry/v27.schema.json")).validate(after)
    require(len(before["entries"]) == len(after["entries"]), "selector v27 adds or drops a selector")
    changed = [(old, new) for old, new in zip(before["entries"], after["entries"], strict=True) if old != new]
    require(len(changed) == 1, "selector v27 must change only the delegate selector")
    ((old, new),) = changed
    require(old["semantic_id"] == SEMANTIC and old["fact_profile_id"] == V1_PROFILE, "wrong selector changed")
    require(new == {**old, "fact_profile_id": V2_PROFILE}, "the delegate selector changed more than its facts")


def _validate_fact_profiles():
    before = load("fact_profiles/v23.json")
    after = load("fact_profiles/v24.json")
    jsonschema.Draft202012Validator(load("fact_profiles/v24.schema.json")).validate(after)
    require(after["profiles"][:-1] == before["profiles"], "fact profiles v24 rewrote v23 or added more than one")
    require(after["disclosure_contract"] == before["disclosure_contract"], "disclosure contract changed")
    profile = after["profiles"][-1]
    require(profile["fact_profile_id"] == V2_PROFILE, "wrong v2 fact profile id")
    require(profile["semantic_ids"] == [SEMANTIC], "v2 profile names the wrong semantic")
    require(profile["material_request_fact_paths"] == ["/request_digest"], "v2 must bind the request digest")
    schema_digest = "sha256:" + hashlib.sha256((ROOT / SCHEMA).read_bytes()).hexdigest()
    require(
        profile["facts_schema"] == SCHEMA and profile["facts_schema_digest"] == schema_digest,
        "delegate v2 facts schema pin mismatch",
    )
    schema = load(SCHEMA)
    constants = {"version", "fact_profile_id", "action"}
    listed = {field["path"][1:]: field["required_for_authorization"] for field in profile["fields"]}
    require(set(listed) == set(schema["properties"]) - constants, "profile fields differ from the schema")
    require(
        {name for name, required in listed.items() if required} == set(schema["required"]) - constants,
        "profile required fields differ from the schema",
    )
    require("budget_minor" not in schema["properties"], "v2 must not carry budget_minor")


def _validate_schema():
    validator = jsonschema.Draft202012Validator(load(SCHEMA), format_checker=jsonschema.FormatChecker())
    vectors = load("fact_profiles/test-vectors/delegate-v2.json")
    for case in vectors["valid"]:
        validator.validate(case["facts"])
    for case in vectors["invalid"]:
        require(not validator.is_valid(case["facts"]), f"invalid facts accepted: {case['name']}")


def validate_delegate_v2_contract():
    _validate_semantic_registry()
    _validate_fact_profiles()
    _validate_schema()
    built = subprocess.run(
        [sys.executable, str(ROOT / "tools/build_delegate_v2_registries.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    require(built.returncode == 0, "delegate v2 artifacts differ from a fresh build: " + built.stdout)


if __name__ == "__main__":
    validate_delegate_v2_contract()
    print("Delegate v2 selector, profile and schema checks passed.")

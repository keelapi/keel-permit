#!/usr/bin/env python3
"""Validate the Generate Text v2 selector, profile, presentation and schema."""

from __future__ import annotations

import copy
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
ACTION = "ai.generate"
OPERATION = "generate.text"
V1_SEMANTIC = "keel.action.generate_text.v1"
V2_SEMANTIC = "keel.action.generate_text.v2"
V1_PROFILE = "keel.facts.generate_text_exact.v1"
V2_PROFILE = "keel.facts.generate_text_exact.v2"
SCHEMA = "schemas/generate-text-exact-facts-v2.schema.json"
VECTORS = "fact_profiles/test-vectors/generate-text-v2.json"


def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def _by(items, identity):
    return {item[identity]: item for item in items}


def _validate_semantic_registry():
    before = load("semantic_registry/v25.json")
    after = load("semantic_registry/v26.json")
    jsonschema.Draft202012Validator(load("semantic_registry/v26.schema.json")).validate(after)
    previous = _by(before["entries"], "semantic_id")
    current = _by(after["entries"], "semantic_id")
    require(len(current) == len(after["entries"]), "semantic v26: duplicate identity")
    require(V1_SEMANTIC not in current, "selector v26 still selects Generate Text v1")
    require(
        set(current) == (set(previous) - {V1_SEMANTIC}) | {V2_SEMANTIC},
        "selector v26 adds or drops more than the Generate Text successor",
    )
    for semantic_id, entry in previous.items():
        if semantic_id != V1_SEMANTIC:
            require(current[semantic_id] == entry, f"selector v26 reinterpreted {semantic_id}")
    successor = current[V2_SEMANTIC]
    predecessor = previous[V1_SEMANTIC]
    require(successor["fact_profile_id"] == V2_PROFILE, "v2 selector names the wrong fact profile")
    for key in ("semantic_kind", "trusted_source_kinds", "match", "excluded_permit_products", "release_state"):
        require(successor[key] == predecessor[key], f"v2 selector changed {key}")
    require(successor["match"]["action_names"] == [ACTION], "v2 selector must bind only ai.generate")
    require(successor["match"]["operations"] == [OPERATION], "v2 selector must bind only generate.text")
    require("cost_permit" in successor["excluded_permit_products"], "cost authority expanded")
    # Exactly one selector can match a Generate Text request.
    matching = [
        entry
        for entry in after["entries"]
        if ACTION in entry["match"].get("action_names", [])
        and OPERATION in entry["match"].get("operations", [])
    ]
    require(len(matching) == 1, "selector v26 is ambiguous for Generate Text")


def _validate_fact_profiles():
    before = load("fact_profiles/v22.json")
    after = load("fact_profiles/v23.json")
    registry_schema = load("fact_profiles/v23.schema.json")
    validator = jsonschema.Draft202012Validator(registry_schema)
    validator.validate(after)
    # v22's profiles still need at least one request fact; a sealed-source
    # profile may list none, and must list none.
    for profile in before["profiles"]:
        bare = copy.deepcopy(after)
        bare["profiles"] = [dict(profile, material_request_fact_paths=[])]
        require(not validator.is_valid(bare), "a v22-style profile without request facts validated")
    require(after["profiles"][: len(before["profiles"])] == before["profiles"], "fact profiles v23 rewrote v22")
    added = after["profiles"][len(before["profiles"]) :]
    require(len(added) == 1, "fact profiles v23: expected exactly one addition")
    require(after["disclosure_contract"] == before["disclosure_contract"], "disclosure contract changed")
    (profile,) = added
    require(profile["fact_profile_id"] == V2_PROFILE, "wrong v2 fact profile id")
    require(profile["semantic_ids"] == [V2_SEMANTIC], "v2 profile names the wrong semantic")
    require(profile["authorized_action"] == ACTION, "v2 profile must bind only ai.generate")
    require(profile["target_fact_paths"] == ["/provider", "/model"], "v2 target facts changed")
    require(profile["material_request_fact_paths"] == [], "v2 must list no request fact")
    require(
        profile.get("material_request_source") == "sealed_final_request_hash",
        "v2 must bind its exact request at the pre-dispatch seal",
    )
    for profile_before in before["profiles"]:
        require("material_request_source" not in profile_before, "v22 profile carries a source")
    sealed_with_fact = copy.deepcopy(after)
    sealed_with_fact["profiles"][-1]["material_request_fact_paths"] = ["/model"]
    require(not validator.is_valid(sealed_with_fact), "a sealed-source profile listed a request fact")
    paths = {field["path"] for field in profile["fields"]}
    require("/certification_id" not in paths, "v2 must not carry a certification claim")
    require({"/provider", "/model", "/adapter_id", "/adapter_version"} <= paths, "v2 field missing")
    require("/request_digest" not in paths, "v2 must not carry an issuance-time request digest")
    digest = "sha256:" + hashlib.sha256((ROOT / SCHEMA).read_bytes()).hexdigest()
    require(
        profile["facts_schema"] == SCHEMA and profile["facts_schema_digest"] == digest,
        "Generate Text v2 facts schema pin mismatch",
    )
    v1 = _by(before["profiles"], "fact_profile_id")[V1_PROFILE]
    require(_by(after["profiles"], "fact_profile_id")[V1_PROFILE] == v1, "v1 fact profile changed")


def _validate_presentation():
    before = load("presentation_registry/v27.json")
    after = load("presentation_registry/v28.json")
    require(after["profiles"][: len(before["profiles"])] == before["profiles"], "presentation v28 rewrote v27")
    require(
        after["semantic_registry_version"] == "keel.semantic_selector_registry.v26",
        "presentation v28 must be scoped to selector v26",
    )
    added = after["profiles"][len(before["profiles"]) :]
    require(len(added) == 1, "presentation v28: expected exactly one addition")
    (profile,) = added
    v1 = _by(before["profiles"], "presentation_profile_id")["permit_to_generate_text.r2"]
    require(profile["semantic_id"] == V2_SEMANTIC, "v28 profile names the wrong semantic")
    require(profile["customer_title"] == v1["customer_title"], "Generate Text v2 changed its title")
    require(profile["acronym"] == v1["acronym"] == "AI-PTGT", "Generate Text v2 changed its acronym")
    require("certified adapter" not in profile["type_definition"].lower(), "v2 claims a certified adapter")
    require("certified_adapter_boundary" in profile["does_not_establish"], "v2 omits its certification limit")
    require(set(v1["does_not_establish"]) <= set(profile["does_not_establish"]), "v2 dropped a v1 limit")


def _validate_schema():
    schema = load(SCHEMA)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    cases = load(VECTORS)["cases"]
    require(len(cases) == 3, "expected one example per managed adapter")
    for case in cases:
        require(case["action"] == ACTION, "schema example omits the action")
        validator.validate(case["facts"])
    facts = cases[0]["facts"]
    for key in schema["required"]:
        missing = copy.deepcopy(facts)
        missing.pop(key)
        require(not validator.is_valid(missing), f"missing {key} accepted")
    for key, value in (
        ("version", "keel.generate_text_exact_facts.v1"),
        ("fact_profile_id", V1_PROFILE),
        ("action", "ai.generate.image"),
        ("operation", "generate.image"),
        ("enforcement_mode", "observed"),
        ("provider", ""),
        ("model", ""),
        ("adapter_id", "byo.custom.adapter"),
        ("adapter_version", ""),
    ):
        wrong = copy.deepcopy(facts)
        wrong[key] = value
        require(not validator.is_valid(wrong), f"malformed {key}={value!r} accepted")
    for name, value in (("request_digest", "sha256:" + "e" * 64),):
        early = copy.deepcopy(facts)
        early[name] = value
        require(not validator.is_valid(early), "an issuance-time request digest was accepted")
    extra = copy.deepcopy(facts)
    extra["certification_id"] = "cert_managed_anthropic_messages"
    require(not validator.is_valid(extra), "a certification claim was accepted on v2 facts")
    prompt = copy.deepcopy(facts)
    prompt["prompt"] = "raw prompt text"
    require(not validator.is_valid(prompt), "raw prompt accepted as an extra fact")


def validate_generate_text_v2_contract():
    _validate_semantic_registry()
    _validate_fact_profiles()
    _validate_presentation()
    _validate_schema()
    built = subprocess.run(
        [sys.executable, str(ROOT / "tools/build_generate_text_v2_registries.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    require(built.returncode == 0, "Generate Text v2 artifacts differ from a fresh build: " + built.stdout)


if __name__ == "__main__":
    validate_generate_text_v2_contract()
    print("Generate Text v2 selector, profile, presentation and schema checks passed.")

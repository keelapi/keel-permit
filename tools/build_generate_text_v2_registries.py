#!/usr/bin/env python3
"""Build the Generate Text v2 exact-action artifacts.

Generate Text v1 (``keel.action.generate_text.v1``) names a model call exactly
only when the request crosses a certified adapter boundary: its facts carry a
``certification_id`` and its consequence claim requires
``permit.enforced_at_certified_boundary.v1``. Every later exact action instead
binds its request the way the gateway enforces it: the exact request digest,
sealed onto the Permit before dispatch and re-checked at the final gate.

Generate Text v2 needs no certified adapter. A model call's request body is
not final when its Permit is issued: the gateway clamps it to the Permit's
signed limits, sets the streaming flag and adds provider options afterwards.
So v2 facts bind what is final at issuance (provider, model and the managed
adapter that shapes the request), and the exact request is the final request
hash the gateway signs onto the Permit decision at the pre-dispatch seal
(``final_request_hash``). The fact profile says so with
``material_request_source: sealed_final_request_hash`` and lists no request
fact. v1 and its certified-boundary claim are unchanged; a certified
deployment can keep issuing v1 from the selectors that still name it.

The builder is deterministic and never rewrites historical bytes:

- ``schemas/generate-text-exact-facts-v2.schema.json`` (new)
- ``semantic_registry/v26.json`` = v25 with the Generate Text v1 selector
  replaced by its v2 successor (the v25 precedent for superseded selectors)
- ``fact_profiles/v23.json`` = every v22 profile byte-for-byte + one profile;
  its schema adds the optional profile field ``material_request_source``
- ``presentation_registry/v28.json`` = every v27 profile byte-for-byte + one
  profile, scoped to selector v26; same title and acronym as v1
- ``fact_profiles/test-vectors/generate-text-v2.json``
- the matching ``artifact-manifests/permit-to-x-v1.json`` entries

Run with ``--check`` to prove the committed artifacts equal a fresh build.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

ACTION = "ai.generate"
OPERATION = "generate.text"
V1_SEMANTIC_ID = "keel.action.generate_text.v1"
SEMANTIC_ID = "keel.action.generate_text.v2"
V1_FACT_PROFILE_ID = "keel.facts.generate_text_exact.v1"
FACT_PROFILE_ID = "keel.facts.generate_text_exact.v2"
FACTS_VERSION = "keel.generate_text_exact_facts.v2"
V1_PRESENTATION_PROFILE_ID = "permit_to_generate_text.r2"
PRESENTATION_PROFILE_ID = "permit_to_generate_text.r3"
SCHEMA_PATH = "schemas/generate-text-exact-facts-v2.schema.json"
VECTORS_PATH = "fact_profiles/test-vectors/generate-text-v2.json"
SEMANTIC_PREVIOUS, SEMANTIC_NEXT = 25, 26
FACTS_PREVIOUS, FACTS_NEXT = 22, 23
PRESENTATION_PREVIOUS, PRESENTATION_NEXT = 27, 28

#: Managed adapters whose request shaping Keel owns. An adapter outside this
#: set cannot produce a v2 fact set.
MANAGED_ADAPTERS = (
    "managed.anthropic.messages",
    "managed.google.generate-content",
    "managed.openai.chat_completions",
)

TYPE_DEFINITION = (
    "Exact text-generation authorization for one provider and model; the exact "
    "request is sealed onto the Permit before dispatch"
)
#: What a v2 Permit does not establish. v1's limits stand, and v2 adds the one
#: claim it deliberately does not make.
CERTIFIED_BOUNDARY_LIMIT = "certified_adapter_boundary"

MATERIAL_REQUEST_SOURCES = ("authorization_facts", "sealed_final_request_hash")

# (path, schema, value_type, classification, in target, in material)
_FIELDS: tuple[tuple[str, dict[str, Any], str, str, bool, bool], ...] = (
    ("version", {"const": FACTS_VERSION}, "string", "operational", False, False),
    ("fact_profile_id", {"const": FACT_PROFILE_ID}, "string", "operational", False, False),
    ("action", {"const": ACTION}, "string", "operational", False, False),
    ("operation", {"const": OPERATION}, "string", "operational", False, False),
    ("enforcement_mode", {"const": "enforced_in_path"}, "string", "operational", False, False),
    (
        "provider",
        {"type": "string", "minLength": 1, "maxLength": 128},
        "string",
        "operational",
        True,
        False,
    ),
    (
        "model",
        {"type": "string", "minLength": 1, "maxLength": 256},
        "string",
        "operational",
        True,
        False,
    ),
    ("adapter_id", {"enum": list(MANAGED_ADAPTERS)}, "string", "operational", False, False),
    (
        "adapter_version",
        {"type": "string", "minLength": 1, "maxLength": 128},
        "string",
        "operational",
        False,
        False,
    ),
)

# Constants every exact profile omits from its field list.
_PROFILE_OMITTED = frozenset({"version", "fact_profile_id", "action", "operation", "enforcement_mode"})


def _load(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_schema() -> dict[str, Any]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/keelapi/keel-permit/schemas/generate-text-exact-facts-v2.schema.json",
        "title": "Generate Text exact authorization facts v2",
        "type": "object",
        "additionalProperties": False,
        "required": [path for path, *_ in _FIELDS],
        "properties": {path: copy.deepcopy(schema) for path, schema, *_ in _FIELDS},
    }


def _field(path: str, value_type: str, classification: str) -> dict[str, Any]:
    return {
        "path": f"/{path}",
        "value_type": value_type,
        "required_for_authorization": True,
        "classification": classification,
        "low_entropy_possible": value_type != "digest",
        "disclosure": {
            "verifier_safe": "cleartext",
            "authorized": "cleartext",
            "private": "cleartext",
        },
        "retention": {
            "class": "permit_evidence",
            "max_days": None,
            "erasable": False,
            "erasure_action": "retain_signed_value",
        },
        "commitment_method": "signed_cleartext",
    }


def build_profile(schema_text: str) -> dict[str, Any]:
    return {
        "fact_profile_id": FACT_PROFILE_ID,
        "semantic_ids": [SEMANTIC_ID],
        "authorized_action": ACTION,
        "facts_schema": SCHEMA_PATH,
        "facts_schema_digest": "sha256:" + _sha256(schema_text),
        "target_fact_paths": [f"/{path}" for path, *rest in _FIELDS if rest[3]],
        "material_request_fact_paths": [],
        "material_request_source": "sealed_final_request_hash",
        "fields": [
            _field(path, value_type, classification)
            for path, _, value_type, classification, _, _ in _FIELDS
            if path not in _PROFILE_OMITTED
        ],
        "release_state": "eligible",
    }


def build_semantic_registry() -> str:
    registry = _load(f"semantic_registry/v{SEMANTIC_PREVIOUS}.json")
    entries = []
    replaced = 0
    for entry in registry["entries"]:
        if entry["semantic_id"] == V1_SEMANTIC_ID:
            successor = copy.deepcopy(entry)
            successor["semantic_id"] = SEMANTIC_ID
            successor["fact_profile_id"] = FACT_PROFILE_ID
            entries.append(successor)
            replaced += 1
        else:
            entries.append(entry)
    if replaced != 1:
        raise SystemExit(f"expected exactly one {V1_SEMANTIC_ID} selector in v{SEMANTIC_PREVIOUS}")
    registry["$schema"] = f"./v{SEMANTIC_NEXT}.schema.json"
    registry["version"] = f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}"
    registry["entries"] = entries
    return _dump(registry)


def build_presentation() -> str:
    registry = _load(f"presentation_registry/v{PRESENTATION_PREVIOUS}.json")
    (predecessor,) = [
        profile
        for profile in registry["profiles"]
        if profile["presentation_profile_id"] == V1_PRESENTATION_PROFILE_ID
    ]
    taken = {profile["presentation_profile_id"] for profile in registry["profiles"]}
    if PRESENTATION_PROFILE_ID in taken:
        raise SystemExit(f"{PRESENTATION_PROFILE_ID} already exists")
    successor = copy.deepcopy(predecessor)
    successor["semantic_id"] = SEMANTIC_ID
    successor["presentation_profile_id"] = PRESENTATION_PROFILE_ID
    successor["type_definition"] = TYPE_DEFINITION
    limits = list(successor["does_not_establish"])
    if CERTIFIED_BOUNDARY_LIMIT not in limits:
        limits.append(CERTIFIED_BOUNDARY_LIMIT)
    successor["does_not_establish"] = limits
    registry["$schema"] = f"./v{PRESENTATION_NEXT}.schema.json"
    registry["version"] = f"keel.presentation_registry.v{PRESENTATION_NEXT}"
    registry["semantic_registry_version"] = f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}"
    registry["profiles"] = [*registry["profiles"], successor]
    return _dump(registry)


def _successor_schema(directory: str, previous: int, nxt: int, label: str, version_prefix: str) -> str:
    text = (ROOT / f"{directory}/v{previous}.schema.json").read_text(encoding="utf-8")
    replacements = (
        (f"{directory}/v{previous}.schema.json", f"{directory}/v{nxt}.schema.json"),
        (f"{label} v{previous}", f"{label} v{nxt}"),
        (f'"{version_prefix}.v{previous}"', f'"{version_prefix}.v{nxt}"'),
    )
    for old, new in replacements:
        if text.count(old) != 1:
            raise SystemExit(f"{directory} v{previous} schema: expected exactly one {old!r}")
        text = text.replace(old, new)
    return text


def build_fact_profile_schema() -> str:
    """v22's registry schema, renamed to v23, plus ``material_request_source``.

    A profile that omits the field keeps the v22 meaning (the exact request is
    in its listed request facts, at least one). ``sealed_final_request_hash``
    means the exact request is the decision's signed ``final_request_hash``
    and the profile lists no request fact.
    """

    schema = json.loads(
        _successor_schema(
            "fact_profiles",
            FACTS_PREVIOUS,
            FACTS_NEXT,
            "Keel Permit fact profile registry",
            "keel.fact_profile_registry",
        )
    )
    profile = schema["$defs"]["profile"]
    properties = profile["properties"]
    material = properties["material_request_fact_paths"]
    if material.pop("minItems", None) != 1:
        raise SystemExit("fact profile schema v22: material_request_fact_paths lost minItems 1")
    properties["material_request_source"] = {
        "enum": list(MATERIAL_REQUEST_SOURCES),
        "default": "authorization_facts",
    }
    profile["allOf"] = [
        {
            "if": {
                "required": ["material_request_source"],
                "properties": {
                    "material_request_source": {"const": "sealed_final_request_hash"}
                },
            },
            "then": {"properties": {"material_request_fact_paths": {"maxItems": 0}}},
            "else": {"properties": {"material_request_fact_paths": {"minItems": 1}}},
        }
    ]
    return _dump(schema)


def build_vectors() -> str:
    cases = []
    for adapter, provider, model in (
        ("managed.anthropic.messages", "anthropic", "claude-haiku-4-5"),
        ("managed.openai.chat_completions", "openai", "gpt-4.1-mini"),
        ("managed.google.generate-content", "google", "gemini-2.5-flash"),
    ):
        cases.append(
            {
                "action": ACTION,
                "facts": {
                    "version": FACTS_VERSION,
                    "fact_profile_id": FACT_PROFILE_ID,
                    "action": ACTION,
                    "operation": OPERATION,
                    "enforcement_mode": "enforced_in_path",
                    "provider": provider,
                    "model": model,
                    "adapter_id": adapter,
                    "adapter_version": "v1",
                },
            }
        )
    return _dump(
        {
            "scope": (
                "synthetic schema-validation examples; not issued Permits, provider "
                "evidence or a live authorization result"
            ),
            "cases": cases,
        }
    )


def build() -> dict[str, str]:
    schema_text = _dump(build_schema())
    facts = _load(f"fact_profiles/v{FACTS_PREVIOUS}.json")
    facts["$schema"] = f"./v{FACTS_NEXT}.schema.json"
    facts["version"] = f"keel.fact_profile_registry.v{FACTS_NEXT}"
    facts["profiles"] = [*facts["profiles"], build_profile(schema_text)]
    outputs = {
        SCHEMA_PATH: schema_text,
        f"semantic_registry/v{SEMANTIC_NEXT}.schema.json": _successor_schema(
            "semantic_registry",
            SEMANTIC_PREVIOUS,
            SEMANTIC_NEXT,
            "Keel Permit semantic selector registry",
            "keel.semantic_selector_registry",
        ),
        f"semantic_registry/v{SEMANTIC_NEXT}.json": build_semantic_registry(),
        f"fact_profiles/v{FACTS_NEXT}.schema.json": build_fact_profile_schema(),
        f"fact_profiles/v{FACTS_NEXT}.json": _dump(facts),
        f"presentation_registry/v{PRESENTATION_NEXT}.schema.json": _successor_schema(
            "presentation_registry",
            PRESENTATION_PREVIOUS,
            PRESENTATION_NEXT,
            "Keel Permit presentation registry",
            "keel.presentation_registry",
        ),
        f"presentation_registry/v{PRESENTATION_NEXT}.json": build_presentation(),
        VECTORS_PATH: build_vectors(),
    }
    manifest_ids = {
        f"semantic_registry/v{SEMANTIC_NEXT}.json": f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}",
        f"semantic_registry/v{SEMANTIC_NEXT}.schema.json": (
            f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}.schema"
        ),
        f"fact_profiles/v{FACTS_NEXT}.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}",
        f"fact_profiles/v{FACTS_NEXT}.schema.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}.schema",
        f"presentation_registry/v{PRESENTATION_NEXT}.json": f"keel.permit.presentation_registry.v{PRESENTATION_NEXT}",
        f"presentation_registry/v{PRESENTATION_NEXT}.schema.json": (
            f"keel.permit.presentation_registry.v{PRESENTATION_NEXT}.schema"
        ),
        SCHEMA_PATH: "keel.permit.generate_text_exact_facts.v2.schema",
        VECTORS_PATH: "keel.permit.generate_text_exact_facts.v2.test_vectors",
    }
    manifest = _load("artifact-manifests/permit-to-x-v1.json")
    by_path = {entry["path"]: entry for entry in manifest["artifacts"]}
    for path, artifact_id in manifest_ids.items():
        entry = {"id": artifact_id, "path": path, "sha256": _sha256(outputs[path])}
        if path in by_path:
            by_path[path].clear()
            by_path[path].update(entry)
        else:
            manifest["artifacts"].append(entry)
    outputs["artifact-manifests/permit-to-x-v1.json"] = _dump(manifest)
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed bytes differ")
    args = parser.parse_args()
    outputs = build()
    stale = []
    for path, text in outputs.items():
        target = ROOT / path
        current = target.read_text(encoding="utf-8") if target.exists() else None
        if current == text:
            continue
        if args.check:
            stale.append(path)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
            print(f"wrote {path}")
    if stale:
        print("stale Generate Text v2 artifacts: " + ", ".join(stale))
        return 1
    if args.check:
        print("Generate Text v2 artifacts match a fresh build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

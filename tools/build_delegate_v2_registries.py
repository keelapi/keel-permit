#!/usr/bin/env python3
"""Build the delegate exact facts v2 registry artifacts.

Delegate facts v1 put USD micros in ``budget_minor``, state ``maximum_uses`` 1
when nobody asked for a limit, and never state the call limit. v2 names both
limits plainly and says whether the delegation carries a budget at all
(``has_budget_partition``), so a limit nobody asked for is never mistaken for
one that was lost. It does the same for the tools the grant allows
(``has_tool_limits``, ``delegated_tools``).

The facts schema is written by hand. From it this deterministic builder makes,
without rewriting historical bytes:

- ``semantic_registry/v27.json`` = v26 with the delegate selector naming the v2
  fact profile. The semantic, ``keel.action.agent_delegate.v1``, is unchanged,
  so no presentation registry changes.
- ``fact_profiles/v24.json`` = every v23 profile unchanged + one profile
- ``fact_profiles/test-vectors/delegate-v2.json``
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

SEMANTIC_ID = "keel.action.agent_delegate.v1"
V1_PROFILE_ID = "keel.facts.delegate_exact.v1"
PROFILE_ID = "keel.facts.delegate_exact.v2"
FACTS_VERSION = "keel.delegate_exact_facts.v2"
SCHEMA_PATH = "schemas/delegate-exact-facts-v2.schema.json"
VECTORS_PATH = "fact_profiles/test-vectors/delegate-v2.json"
MANIFEST_PATH = "artifact-manifests/permit-to-x-v1.json"
SEMANTIC_PREVIOUS, SEMANTIC_NEXT = 26, 27
FACTS_PREVIOUS, FACTS_NEXT = 23, 24

# (name, value_type, always present, classification). Fields v1 also has keep
# v1's exact entry.
_NEW_FIELDS: tuple[tuple[str, str, bool, str], ...] = (
    ("has_tool_limits", "boolean", True, "operational"),
    ("delegated_tools", "array", False, "operational"),
    ("has_budget_partition", "boolean", True, "operational"),
    ("allocated_usd_micros", "integer", False, "financial"),
    ("budget_currency", "string", False, "financial"),
    ("allocated_calls", "integer", False, "operational"),
    ("maximum_depth", "integer", True, "operational"),
    ("maximum_uses", "integer", False, "operational"),
    ("not_before", "timestamp", False, "operational"),
    ("expires_at", "timestamp", True, "operational"),
    ("required_identity_assurance", "string", False, "operational"),
)


def _load(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _successor_schema(directory: str, previous: int, nxt: int, label: str, prefix: str) -> str:
    text = (ROOT / f"{directory}/v{previous}.schema.json").read_text(encoding="utf-8")
    for old, new in (
        (f"{directory}/v{previous}.schema.json", f"{directory}/v{nxt}.schema.json"),
        (f"{label} v{previous}", f"{label} v{nxt}"),
        (f'"{prefix}.v{previous}"', f'"{prefix}.v{nxt}"'),
    ):
        if text.count(old) != 1:
            raise SystemExit(f"{directory} v{previous} schema: expected exactly one {old!r}")
        text = text.replace(old, new)
    return text


def build_profile(v1: dict[str, Any], schema_text: str) -> dict[str, Any]:
    kept = {field["path"]: field for field in v1["fields"]}
    digest_field = kept["/request_digest"]
    fields = [copy.deepcopy(field) for field in v1["fields"] if field is not digest_field]
    for name, value_type, required, classification in _NEW_FIELDS:
        field = copy.deepcopy(digest_field)
        field.update(
            path=f"/{name}",
            value_type=value_type,
            required_for_authorization=required,
            classification=classification,
            low_entropy_possible=True,
        )
        fields.append(field)
    profile = copy.deepcopy(v1)
    profile.update(
        fact_profile_id=PROFILE_ID,
        facts_schema=SCHEMA_PATH,
        facts_schema_digest="sha256:" + _sha256(schema_text),
        fields=[*fields, copy.deepcopy(digest_field)],
    )
    return profile


def build_semantic_registry() -> str:
    registry = _load(f"semantic_registry/v{SEMANTIC_PREVIOUS}.json")
    entries = [entry for entry in registry["entries"] if entry["semantic_id"] == SEMANTIC_ID]
    if len(entries) != 1 or entries[0]["fact_profile_id"] != V1_PROFILE_ID:
        raise SystemExit(f"expected exactly one {SEMANTIC_ID} selector naming {V1_PROFILE_ID}")
    entries[0]["fact_profile_id"] = PROFILE_ID
    registry["$schema"] = f"./v{SEMANTIC_NEXT}.schema.json"
    registry["version"] = f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}"
    return _dump(registry)


def build_vectors() -> str:
    base = {
        "version": FACTS_VERSION,
        "fact_profile_id": PROFILE_ID,
        "action": "agent.delegate",
        "parent_principal_id": "10000000-0000-4000-8000-000000000001",
        "intended_child_reference_commitment": {
            "method": "keel.salted_sha256_jcs.v1",
            "digest": "sha256:" + "a" * 64,
        },
        "delegated_actions": ["mcp.tool.call"],
        "delegated_resources": [],
        "delegated_endpoints": [],
        "has_tool_limits": False,
        "has_budget_partition": True,
        "maximum_depth": 0,
        "expires_at": "2027-01-01T00:00:00+00:00",
        "request_digest": "sha256:" + "b" * 64,
    }
    money = {"allocated_usd_micros": 1000, "budget_currency": "USD"}
    inspect = {"connector": "bayline", "tool": "sim.inspect"}
    limited = {**base, **money, "has_tool_limits": True}

    def limit(argument, values):
        return {"argument": argument, "values": values}

    contract = {"destination_sha256": "c" * 64, "schema_sha256": "d" * 64, "financial": "none"}
    sample = {"argument": "sample", "minimum": 1, "maximum": 100}
    valid = {
        "tools": {**limited, "delegated_tools": [inspect]},
        "tools_with_argument_values": {
            **limited,
            "delegated_tools": [
                {**inspect, "limits": [limit("panel", ["east", "west"]), limit("level", [1]), limit("dry_run", [True])]}
            ],
        },
        "tools_with_a_contract_and_a_range": {
            **limited, "delegated_tools": [{**inspect, "contract": contract, "limits": [sample]}]},
        "money_and_calls": {**base, **money, "allocated_calls": 2},
        "calls_only": {**base, **money, "allocated_usd_micros": 0, "allocated_calls": 2},
        "money_without_call_limit": {**base, **money},
        "no_budget_requested": {**base, "has_budget_partition": False},
        "requested_uses_and_start": {
            **base,
            **money,
            "allocated_calls": 2,
            "maximum_uses": 1,
            "not_before": "2026-12-31T00:00:00+00:00",
        },
    }
    without = {key: value for key, value in base.items() if key != "has_budget_partition"}
    unstated = {key: value for key, value in {**base, **money}.items() if key != "has_tool_limits"}
    invalid = {
        "tool_limits_not_stated": unstated,
        "tool_limits_stated_but_missing": limited,
        "tool_limits_denied_but_present": {**base, **money, "delegated_tools": [inspect]},
        "tool_limits_empty": {**limited, "delegated_tools": []},
        "tool_name_with_a_space": {**limited, "delegated_tools": [{**inspect, "tool": "sim.inspect "}]},
        "tool_name_not_ascii": {**limited, "delegated_tools": [{**inspect, "tool": "sim.\u0456nspect"}]},
        "tool_without_connector": {**limited, "delegated_tools": [{"tool": "sim.inspect"}]},
        "tool_argument_without_values": {
            **limited, "delegated_tools": [{**inspect, "limits": [limit("panel", [])]}]},
        "tool_argument_null_value": {
            **limited, "delegated_tools": [{**inspect, "limits": [limit("panel", [None])]}]},
        "tool_range_without_maximum": {
            **limited, "delegated_tools": [{**inspect, "limits": [{"argument": "sample", "minimum": 1}]}]},
        "tool_range_and_values": {
            **limited, "delegated_tools": [{**inspect, "limits": [{**sample, "values": [1]}]}]},
        "tool_contract_with_an_address": {
            **limited, "delegated_tools": [{**inspect, "contract": {**contract, "destination_sha256": "https://a.test"}}]},
        "tool_contract_with_unknown_cost": {
            **limited, "delegated_tools": [{**inspect, "contract": {**contract, "financial": "unknown"}}]},
        "tool_with_unknown_field": {**limited, "delegated_tools": [{**inspect, "max_calls": 1}]},
        "budget_presence_not_stated": {**without, **money},
        "budget_stated_but_missing": base,
        "budget_denied_but_present": {**base, **money, "has_budget_partition": False},
        "calls_without_money": {**base, "allocated_calls": 2},
        "money_without_currency": {**base, "allocated_usd_micros": 1000},
        "null_money": {**base, **money, "allocated_usd_micros": None},
        "boolean_money": {**base, **money, "allocated_usd_micros": True},
        "negative_money": {**base, **money, "allocated_usd_micros": -1},
        "zero_calls": {**base, **money, "allocated_calls": 0},
        "v1_budget_minor": {**base, **money, "budget_minor": 1000},
    }
    return _dump(
        {
            "scope": "synthetic schema-validation examples; not issued Permits or a live authorization result",
            "valid": [{"name": name, "facts": facts} for name, facts in valid.items()],
            "invalid": [{"name": name, "facts": facts} for name, facts in invalid.items()],
        }
    )


def build() -> dict[str, str]:
    schema_text = (ROOT / SCHEMA_PATH).read_text(encoding="utf-8")
    facts = _load(f"fact_profiles/v{FACTS_PREVIOUS}.json")
    (v1,) = [p for p in facts["profiles"] if p["fact_profile_id"] == V1_PROFILE_ID]
    facts["$schema"] = f"./v{FACTS_NEXT}.schema.json"
    facts["version"] = f"keel.fact_profile_registry.v{FACTS_NEXT}"
    facts["profiles"] = [*facts["profiles"], build_profile(v1, schema_text)]
    outputs = {
        f"semantic_registry/v{SEMANTIC_NEXT}.json": build_semantic_registry(),
        f"semantic_registry/v{SEMANTIC_NEXT}.schema.json": _successor_schema(
            "semantic_registry",
            SEMANTIC_PREVIOUS,
            SEMANTIC_NEXT,
            "Keel Permit semantic selector registry",
            "keel.semantic_selector_registry",
        ),
        f"fact_profiles/v{FACTS_NEXT}.json": _dump(facts),
        f"fact_profiles/v{FACTS_NEXT}.schema.json": _successor_schema(
            "fact_profiles",
            FACTS_PREVIOUS,
            FACTS_NEXT,
            "Keel Permit fact profile registry",
            "keel.fact_profile_registry",
        ),
        VECTORS_PATH: build_vectors(),
    }
    ids = {
        f"semantic_registry/v{SEMANTIC_NEXT}.json": f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}",
        f"semantic_registry/v{SEMANTIC_NEXT}.schema.json": (
            f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}.schema"
        ),
        f"fact_profiles/v{FACTS_NEXT}.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}",
        f"fact_profiles/v{FACTS_NEXT}.schema.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}.schema",
        SCHEMA_PATH: "keel.permit.delegate_exact_facts.v2.schema",
        VECTORS_PATH: "keel.permit.delegate_exact_facts.v2.test_vectors",
    }
    texts = {**outputs, SCHEMA_PATH: schema_text}
    manifest = _load(MANIFEST_PATH)
    by_path = {entry["path"]: entry for entry in manifest["artifacts"]}
    for path, artifact_id in ids.items():
        entry = {"id": artifact_id, "path": path, "sha256": _sha256(texts[path])}
        if path in by_path:
            by_path[path].update(entry)
        else:
            manifest["artifacts"].append(entry)
    outputs[MANIFEST_PATH] = _dump(manifest)
    return outputs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed bytes differ")
    args = parser.parse_args()
    stale = []
    for path, text in build().items():
        target = ROOT / path
        if target.exists() and target.read_text(encoding="utf-8") == text:
            continue
        if args.check:
            stale.append(path)
        else:
            target.write_text(text, encoding="utf-8")
            print(f"wrote {path}")
    if stale:
        print("stale delegate v2 artifacts: " + ", ".join(stale))
        return 1
    if args.check:
        print("Delegate v2 artifacts match a fresh build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

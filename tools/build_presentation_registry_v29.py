#!/usr/bin/env python3
"""Build presentation registry v29 from v28.

v29 = v28 with every profile and fallback byte-for-byte, plus the decision
mode wording for online and offline Permits in
``human_artifact_contract.decision_mode_presentation``. The verdict words are
the same in both modes; the Mode line under the Decision line and the
Decision line's provenance say who decided; offline it names the enforcer
("Signed by site enforcer {enforcer_id}"). Offline observations carry
Boundary lines: they authorize nothing online, execution is unchecked, and
continuity, rate history and accounting need the journal export. The schema
v29 also pins the selector registry v26 that v28's data already names.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DECISION_MODE_PRESENTATION = {
    "verdict_wording": "same_for_online_and_offline",
    "line_order": ["Decision", "Mode", "Context"],
    "mode_labels": {"online": "Online", "offline": "Offline"},
    "decision_provenance": {"online": "Attested by Keel", "offline": "Signed by site enforcer {enforcer_id}"},
    "decision_provenance_placeholders": {"online": [], "offline": ["enforcer_id"]},
    "revocation_unknown": "current status unknown",
    "context_statements": {
        "legacy_binding_not_recorded": "Online binding verified. Decision context was not recorded.",
        "not_recorded": "Decision context was not recorded.",
        "unknown": "Decision context unknown.",
    },
    "legacy_binding_versions": ["v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9"],
    "offline_result_text": {
        "allow": "Allowed by site under lease. Execution unchecked.",
        "deny": "Refused by site.",
        "review": "Refused offline. Human approval requires a new online request.",
        "throttle": "Refused offline by rate rule.",
    },
    "offline_observation_boundary": {
        "boundary": "Keel's signed record shows it accepted this site decision. It authorizes nothing online.",
        "does_not_prove": (
            "that the action ran, the lease's current revocation status, the site journal's "
            "continuity, its rate history or its accounting."
        ),
        "requires_journal_export": "continuity, rate history, accounting",
        "evidence_answer": (
            "Keel's signed record that it accepted this site decision. It authorizes nothing online; "
            "continuity, rate history and accounting require the journal export."
        ),
    },
}


def _const_schema(value):
    if isinstance(value, dict):
        return {
            "type": "object",
            "additionalProperties": False,
            "required": list(value),
            "properties": {key: _const_schema(item) for key, item in value.items()},
        }
    return {"const": value}


def build_registry() -> dict:
    registry = json.loads((ROOT / "presentation_registry/v28.json").read_text(encoding="utf-8"))
    registry["$schema"] = "./v29.schema.json"
    registry["version"] = "keel.presentation_registry.v29"
    contract = registry["human_artifact_contract"]
    contract["decision_mode_presentation"] = copy.deepcopy(DECISION_MODE_PRESENTATION)
    return registry


def build_schema() -> dict:
    schema = json.loads((ROOT / "presentation_registry/v28.schema.json").read_text(encoding="utf-8"))
    schema["$id"] = "https://github.com/keelapi/keel-permit/presentation_registry/v29.schema.json"
    schema["title"] = "Keel Permit presentation registry v29"
    schema["properties"]["version"] = {"const": "keel.presentation_registry.v29"}
    schema["properties"]["semantic_registry_version"] = {"const": "keel.semantic_selector_registry.v26"}
    contract = schema["$defs"]["humanArtifactContract"]
    contract["required"].append("decision_mode_presentation")
    contract["properties"]["decision_mode_presentation"] = _const_schema(DECISION_MODE_PRESENTATION)
    return schema


def main() -> None:
    (ROOT / "presentation_registry/v29.json").write_text(
        json.dumps(build_registry(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (ROOT / "presentation_registry/v29.schema.json").write_text(
        json.dumps(build_schema(), indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()

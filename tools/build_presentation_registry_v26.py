#!/usr/bin/env python3
"""Build presentation registry v26: v25 plus required acronyms, change fields and SIP.

The AI Permit output spec (keel-verifier 3.38.0) renders every Permit from
registry data, never from per-type renderer code. v26 adds what that needs:

* Every profile and fallback carries an ``acronym``. The pattern widens to
  ``^AI-P(T[A-Z]{1,6}|-[A-Z]{2,4})?$`` so non Permit-to titles get a short
  ``AI-P-`` form (realtime session ``AI-P-RS``, SIP ``AI-P-SIP``) and the
  fallbacks get ``AI-P``. Profiles that v23-v25 left without an acronym
  because they alias an owner's title now share that owner's acronym; only
  the exact allowlisted alias sets may share one (see
  ``validate_identity_collisions``).
* Every profile and fallback carries ``change_fields``: explicit stage names
  (``observed_before``, ``authorized``, ``expected_after``, ``observed_after``,
  ``provider_attested_after``) holding the profile's own fact pointers. An
  empty list means the profile has no specified change mapping.
* One new profile, ``sip.r1`` ("AI Permit — SIP"). The signed selector
  registry has no SIP entry, so a historical unclassified record cannot
  acquire a SIP title from unsigned metadata.

Every v25 profile keeps its content and order; ``semantic_registry_version``
stays v23. v25 stays published and byte-identical.
"""

from __future__ import annotations

import copy
import re

from build_presentation_acronym_registry import ALIAS_ACRONYM_OWNER
from build_presentation_identity_registry import TITLE_ALIAS_ALLOWLIST, validate_identity_collisions
from build_transactional_cx_registries import load, sha256, write

NUMBER = 26
SOURCE = "presentation_registry/v25.json"
SOURCE_SCHEMA = "presentation_registry/v25.schema.json"
TARGET = f"presentation_registry/v{NUMBER}.json"
TARGET_SCHEMA = f"presentation_registry/v{NUMBER}.schema.json"
VERSION = f"keel.presentation_registry.v{NUMBER}"
ACRONYM_PATTERN = r"^AI-P(T[A-Z]{1,6}|-[A-Z]{2,4})?$"

# Acronyms for v25 profiles that had none (an alias of an owner's title shares
# the owner's acronym; non Permit-to titles take the AI-P- form).
ACRONYMS = {
    "permit_to_refund_payment.r1": "AI-PTRP",
    "realtime_session.r1": "AI-P-RS",
    "calendar_event_create_gateway.r1": "AI-PTCCE",
}

FALLBACK_ACRONYM = "AI-P"

CHANGE_FIELDS: dict[str, list[dict[str, str]]] = {
    "permit_to_pay.r1": [
        {"label": "Amount (minor units)", "authorized": "amount_minor"},
        {"label": "Currency", "authorized": "currency"},
        {"label": "Recipient", "authorized": "recipient_reference_commitment"},
    ],
    "permit_to_refund_payment.r1": [
        {"label": "Refund (minor units)", "authorized": "refund_amount_minor"},
        {"label": "Currency", "authorized": "currency"},
        {"label": "Original payment", "observed_before": "original_payment_amount_minor"},
        {
            "label": "Refunded amount",
            "observed_before": "already_refunded_minor",
            "expected_after": "projected_refunded_minor",
        },
        {"label": "Refundable remaining", "observed_before": "refundable_remaining_minor"},
    ],
    "database_rows_delete.r1": [
        {"label": "Rows", "observed_before": "matching_row_count", "expected_after": "expected_row_count"},
        {"label": "Predicate", "authorized": "predicate_commitment"},
    ],
    "payment_refund_execute.r1": [
        {"label": "Refund (minor units)", "authorized": "refund_amount_minor"},
        {"label": "Currency", "authorized": "currency"},
        {"label": "Original payment", "observed_before": "original_payment_amount_minor"},
        {
            "label": "Refunded amount",
            "observed_before": "already_refunded_minor",
            "expected_after": "projected_refunded_minor",
        },
        {"label": "Refundable remaining", "observed_before": "refundable_remaining_minor"},
    ],
    "deployment_commit_deploy.r1": [
        {"label": "Image digest", "observed_before": "current_image_digest", "authorized": "target_image_digest"},
        {"label": "Commit", "observed_before": "current_commit_sha", "authorized": "source_commit_sha"},
    ],
    "identity_group_access_grant.r1": [
        {"label": "User", "authorized": "user_reference_commitment"},
        {"label": "Group", "authorized": "group_reference_commitment"},
        {"label": "Group membership", "observed_before": "current_membership", "expected_after": "target_membership"},
        {
            "label": "Group size",
            "observed_before": "current_group_member_count",
            "expected_after": "projected_group_member_count",
        },
        {"label": "Group class", "observed_before": "group_privilege_class"},
    ],
    "identity_group_access_remove.r1": [
        {"label": "User", "authorized": "user_reference_commitment"},
        {"label": "Group", "authorized": "group_reference_commitment"},
        {"label": "Group membership", "observed_before": "current_membership", "expected_after": "target_membership"},
        {
            "label": "Group size",
            "observed_before": "current_group_member_count",
            "expected_after": "projected_group_member_count",
        },
        {"label": "Group class", "observed_before": "group_privilege_class"},
    ],
    "crm_customer_record_update.r1": [
        {"label": "Property", "observed_before": "value_before_commitment", "authorized": "value_after_commitment"},
    ],
    "stripe_connect_transfer_send.r1": [
        {"label": "Amount (minor units)", "authorized": "amount_minor"},
        {"label": "Currency", "authorized": "currency"},
        {"label": "Destination", "authorized": "destination_reference_commitment"},
        {"label": "Daily total", "observed_before": "daily_total_minor", "expected_after": "projected_daily_total_minor"},
        {"label": "Daily cap", "authorized": "daily_cap_minor"},
    ],
}

SIP_PROFILE = {
    "semantic_id": "keel.context.sip.v1",
    "presentation_profile_id": "sip.r1",
    "customer_title": "AI Permit — SIP",
    "type_definition": "Bounded SIP session authority",
    "leading_fields": [
        {"field": "session_id", "label": "Session"},
        {"field": "provider", "label": "Provider"},
        {"field": "model", "label": "Model"},
    ],
    "evidence_sections": [
        "record_identity",
        "authorization",
        "limits",
        "dispatch",
        "provider_outcome",
        "evidence_scope",
    ],
    "does_not_establish": [
        "participant_identity",
        "recording_consent",
        "authority_to_represent",
        "business_job_completion",
        "comprehensive_runtime_recording",
    ],
    "fallback_profile": "generic_ai_permit",
    "release_state": "generic_qualified",
    "acronym": "AI-P-SIP",
    "change_fields": [],
}

_STAGES = ["observed_before", "authorized", "expected_after", "observed_after", "provider_attested_after"]

CHANGE_FIELD_DEF = {
    "type": "object",
    "additionalProperties": False,
    "required": ["label"],
    "anyOf": [{"required": [stage]} for stage in _STAGES],
    "properties": {
        "label": {"type": "string", "minLength": 1},
        **{stage: {"type": "string", "minLength": 1} for stage in _STAGES},
    },
}


def build_registry() -> dict:
    registry = copy.deepcopy(load(SOURCE))
    registry["$schema"] = f"./v{NUMBER}.schema.json"
    registry["version"] = VERSION
    for profile in registry["profiles"]:
        profile_id = profile["presentation_profile_id"]
        if profile_id in ACRONYMS:
            if profile.get("acronym"):
                raise RuntimeError(f"{profile_id} already has an acronym")
            profile["acronym"] = ACRONYMS[profile_id]
        profile["change_fields"] = copy.deepcopy(CHANGE_FIELDS.get(profile_id, []))
    registry["profiles"].append(copy.deepcopy(SIP_PROFILE))
    for fallback in registry["fallback_profiles"]:
        fallback["acronym"] = FALLBACK_ACRONYM
        fallback["change_fields"] = []
    validate_v26(registry)
    return registry


def validate_v26(registry: dict) -> None:
    """Every profile has a well-formed acronym; only allowlisted aliases share one."""

    if registry.get("version") != VERSION:
        raise RuntimeError(f"registry version {registry.get('version')!r} != {VERSION!r}")
    validate_identity_collisions(registry)
    pattern = re.compile(ACRONYM_PATTERN)
    for profile in registry["profiles"] + registry["fallback_profiles"]:
        profile_id = profile["presentation_profile_id"]
        acronym = profile.get("acronym")
        if not acronym or not pattern.match(acronym):
            raise RuntimeError(f"{profile_id}: acronym {acronym!r} does not match {ACRONYM_PATTERN}")
        if not isinstance(profile.get("change_fields"), list):
            raise RuntimeError(f"{profile_id}: change_fields must be a list")
    by_id = {profile["presentation_profile_id"]: profile for profile in registry["profiles"]}
    for title, owner in ALIAS_ACRONYM_OWNER.items():
        owner_acronym = by_id[owner]["acronym"]
        for alias in TITLE_ALIAS_ALLOWLIST[title]:
            if by_id[alias]["acronym"] != owner_acronym:
                raise RuntimeError(f"{alias}: alias of {title!r} must share its owner's acronym {owner_acronym!r}")


def build_schema() -> dict:
    schema = copy.deepcopy(load(SOURCE_SCHEMA))
    schema["$id"] = f"https://github.com/keelapi/keel-permit/presentation_registry/v{NUMBER}.schema.json"
    schema["title"] = f"Keel Permit presentation registry v{NUMBER}"
    schema["properties"]["version"]["const"] = VERSION
    defs = schema["$defs"]
    profile = defs["profile"]
    profile["required"] = [*profile["required"], "acronym", "change_fields"]
    profile["properties"]["acronym"]["pattern"] = ACRONYM_PATTERN
    profile["properties"]["change_fields"] = {"type": "array", "items": {"$ref": "#/$defs/changeField"}}
    fallback = defs["fallback"]
    fallback["required"] = [*fallback["required"], "acronym", "change_fields"]
    fallback["properties"]["acronym"] = {"type": "string", "pattern": ACRONYM_PATTERN}
    fallback["properties"]["change_fields"] = {"type": "array", "items": {"$ref": "#/$defs/changeField"}}
    defs["changeField"] = copy.deepcopy(CHANGE_FIELD_DEF)
    return schema


def main() -> None:
    write(TARGET, build_registry())
    write(TARGET_SCHEMA, build_schema())
    manifest_path = "artifact-manifests/permit-to-x-v1.json"
    manifest = load(manifest_path)
    existing = {item["path"]: item for item in manifest["artifacts"]}
    for artifact_id, path in (
        (f"keel.permit.presentation_registry.v{NUMBER}", TARGET),
        (f"keel.permit.presentation_registry.v{NUMBER}.schema", TARGET_SCHEMA),
    ):
        value = {"id": artifact_id, "path": path, "sha256": sha256(path)}
        if path in existing:
            existing[path].update(value)
        else:
            manifest["artifacts"].append(value)
    write(manifest_path, manifest)


if __name__ == "__main__":
    main()

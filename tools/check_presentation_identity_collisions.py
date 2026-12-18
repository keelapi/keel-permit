#!/usr/bin/env python3
"""Fail when canonical Permit presentation identities collide."""

import copy
import string

import build_presentation_registry_v26 as v26_builder
import build_presentation_registry_v29 as v29_builder
import jsonschema
from build_presentation_acronym_registry import (
    V23,
    V24,
    acronym_for,
    validate_acronyms,
    validate_v23_acronyms,
    validate_v24_acronyms,
)
from build_presentation_identity_registry import validate_identity_collisions
from build_presentation_registry_v25 import ADDED_PROFILES, SEMANTIC_REGISTRY_VERSION, V25
from build_transactional_cx_registries import load


def expect_failure(check, registry: dict, needle: str, message: str) -> None:
    try:
        check(registry)
    except RuntimeError as exc:
        assert needle in str(exc), str(exc)
    else:
        raise AssertionError(message)


def check_v22() -> None:
    registry = load("presentation_registry/v22.json")
    validate_identity_collisions(registry)

    acronym_collision = copy.deepcopy(registry)
    profiles = acronym_collision["profiles"]
    profiles[0]["acronym"] = "AI-PTZ"
    profiles[1]["acronym"] = "AI-PTZ"
    expect_failure(
        validate_identity_collisions,
        acronym_collision,
        "acronym collisions",
        "Duplicate acronyms must fail validation",
    )

    title_collision = copy.deepcopy(registry)
    title_profiles = title_collision["profiles"]
    title_profiles[0]["customer_title"] = "AI Permit-to-Collide"
    title_profiles[1]["customer_title"] = "AI Permit-to-Collide"
    expect_failure(
        validate_identity_collisions,
        title_collision,
        "title collisions",
        "Unallowlisted duplicate titles must fail validation",
    )


def check_v23() -> None:
    registry = load("presentation_registry/v23.json")
    validate_v23_acronyms(registry)

    # Every profile's stored acronym is exactly the one the rule gives it.
    for profile in registry["profiles"]:
        assert profile.get("acronym") == acronym_for(profile, V23.prefix), profile["presentation_profile_id"]

    stale = copy.deepcopy(registry)
    work = next(p for p in stale["profiles"] if p["presentation_profile_id"] == "permit_to_work.r1")
    work["acronym"] = "AI-PTW"
    expect_failure(validate_v23_acronyms, stale, "v23 rule", "A v22-style acronym must fail v23 validation")

    alias = copy.deepcopy(registry)
    refund_v1 = next(p for p in alias["profiles"] if p["presentation_profile_id"] == "permit_to_refund_payment.r1")
    refund_v1["acronym"] = "AI-P2RPV"
    expect_failure(validate_v23_acronyms, alias, "v23 rule", "A second acronym on a shared title must fail")

    clash = copy.deepcopy(registry)
    machine = next(p for p in clash["profiles"] if p["customer_title"] == "AI Permit-to-Restart-Machine")
    machine["acronym"] = "AI-P2RM"
    expect_failure(validate_v23_acronyms, clash, "AI-P2RM", "A clashing acronym must fail v23 validation")


def check_v24() -> None:
    registry = load("presentation_registry/v24.json")
    validate_v24_acronyms(registry)

    for profile in registry["profiles"]:
        assert profile.get("acronym") == acronym_for(profile, V24.prefix), profile["presentation_profile_id"]

    # v24 keeps the three acronyms v22 published.
    v22 = {p["presentation_profile_id"]: p.get("acronym") for p in load("presentation_registry/v22.json")["profiles"]}
    for profile in registry["profiles"]:
        published = v22.get(profile["presentation_profile_id"])
        if published:
            assert profile["acronym"] == published, profile["presentation_profile_id"]

    # Only the acronym (and the registry's own version) differ from v23.
    v23 = load("presentation_registry/v23.json")
    for old, new in zip(v23["profiles"], registry["profiles"], strict=True):
        assert {k: v for k, v in old.items() if k != "acronym"} == {
            k: v for k, v in new.items() if k != "acronym"
        }, new["presentation_profile_id"]

    stale = copy.deepcopy(registry)
    work = next(p for p in stale["profiles"] if p["presentation_profile_id"] == "permit_to_work.r1")
    work["acronym"] = "AI-P2W"
    expect_failure(validate_v24_acronyms, stale, "v24 rule", "A v23-style acronym must fail v24 validation")

    alias = copy.deepcopy(registry)
    refund_v1 = next(p for p in alias["profiles"] if p["presentation_profile_id"] == "permit_to_refund_payment.r1")
    refund_v1["acronym"] = "AI-PTRPV"
    expect_failure(validate_v24_acronyms, alias, "v24 rule", "A second acronym on a shared title must fail")

    clash = copy.deepcopy(registry)
    machine = next(p for p in clash["profiles"] if p["customer_title"] == "AI Permit-to-Restart-Machine")
    machine["acronym"] = "AI-PTRM"
    expect_failure(validate_v24_acronyms, clash, "AI-PTRM", "A clashing acronym must fail v24 validation")


def check_v25() -> None:
    registry = load("presentation_registry/v25.json")
    validate_acronyms(registry, V25)

    # v25 is v24 plus the three Aidbox profiles, appended in order.
    v24 = load("presentation_registry/v24.json")
    kept = registry["profiles"][: len(v24["profiles"])]
    assert kept == v24["profiles"], "v25 must keep every v24 profile unchanged"
    added = registry["profiles"][len(v24["profiles"]) :]
    assert [p["semantic_id"] for p in added] == [p["semantic_id"] for p in ADDED_PROFILES]
    assert registry["semantic_registry_version"] == SEMANTIC_REGISTRY_VERSION
    for key in ("allowed_leading_fields", "allowed_evidence_sections", "human_artifact_contract", "fallback_profiles"):
        assert registry[key] == v24[key], key

    # Each added profile names a semantic of semantic registry v23 that no
    # earlier profile titles, and uses only allowed fields and sections.
    semantics = {e["semantic_id"] for e in load("semantic_registry/v23.json")["entries"]}
    titled = {p["semantic_id"] for p in v24["profiles"]}
    for profile in added:
        where = profile["presentation_profile_id"]
        assert profile["semantic_id"] in semantics, where
        assert profile["semantic_id"] not in titled, where
        assert {f["field"] for f in profile["leading_fields"]} <= set(registry["allowed_leading_fields"]), where
        assert set(profile["evidence_sections"]) <= set(registry["allowed_evidence_sections"]), where
        assert "immutable" not in profile["type_definition"].lower(), where
        assert profile["acronym"] == acronym_for(profile, V25.prefix), where

    clash = copy.deepcopy(registry)
    clash["profiles"][-1]["acronym"] = "AI-PTRP"
    expect_failure(
        lambda r: validate_acronyms(r, V25), clash, "acronym collisions", "A reused acronym must fail v25 validation"
    )


def check_v26() -> None:
    registry = load("presentation_registry/v26.json")
    v26_builder.validate_v26(registry)

    # The committed bytes are exactly what the builder produces from v25.
    assert registry == v26_builder.build_registry(), "v26.json must match build_presentation_registry_v26"
    assert load("presentation_registry/v26.schema.json") == v26_builder.build_schema(), "v26 schema drifted"

    # v26 keeps every v25 profile in order, adds acronyms and change_fields, and appends SIP.
    v25 = load("presentation_registry/v25.json")
    assert len(registry["profiles"]) == len(v25["profiles"]) + 1
    for old, new_profile in zip(v25["profiles"], registry["profiles"][: len(v25["profiles"])], strict=True):
        stripped = {k: v for k, v in new_profile.items() if k != "change_fields"}
        if old.get("acronym") is None:
            stripped.pop("acronym")
        assert stripped == old, new_profile["presentation_profile_id"]
    assert registry["profiles"][-1]["presentation_profile_id"] == "sip.r1"
    unchanged = (
        "allowed_leading_fields",
        "allowed_evidence_sections",
        "human_artifact_contract",
        "semantic_registry_version",
    )
    for key in unchanged:
        assert registry[key] == v25[key], key

    # An allowlisted alias may share its owner's acronym (v26 passes above);
    # any other duplicate acronym still fails.
    non_alias = copy.deepcopy(registry)
    target = next(p for p in non_alias["profiles"] if p["presentation_profile_id"] == "sip.r1")
    target["acronym"] = "AI-PTRP"
    expect_failure(
        v26_builder.validate_v26, non_alias, "acronym collisions", "A non-alias duplicate acronym must fail v26"
    )

    # An alias sharing a different (non-owner) acronym fails.
    wrong_owner = copy.deepcopy(registry)
    alias = next(p for p in wrong_owner["profiles"] if p["presentation_profile_id"] == "permit_to_refund_payment.r1")
    alias["acronym"] = "AI-PTZZ"
    expect_failure(
        v26_builder.validate_v26,
        wrong_owner,
        "must share its owner's acronym",
        "An alias must share its owner's acronym",
    )

    # A partial alias set (a third profile joins the shared acronym) fails.
    partial = copy.deepcopy(registry)
    extra = next(p for p in partial["profiles"] if p["presentation_profile_id"] == "realtime_session.r1")
    extra["acronym"] = "AI-PTRP"
    expect_failure(v26_builder.validate_v26, partial, "acronym collisions", "Only the exact alias set may share")

    # Every profile and fallback needs an acronym in v26.
    missing = copy.deepcopy(registry)
    missing["profiles"][0].pop("acronym")
    expect_failure(v26_builder.validate_v26, missing, "does not match", "A missing acronym must fail v26")


def check_alias_rule_on_v22() -> None:
    """The alias exception doesn't loosen earlier registries: aliases there carry no shared acronym."""

    registry = load("presentation_registry/v22.json")
    shared = copy.deepcopy(registry)
    for profile in shared["profiles"]:
        if profile["presentation_profile_id"] in ("calendar_event_create.r1", "calendar_event_create_gateway.r1"):
            profile["acronym"] = "AI-PTCCE"
    validate_identity_collisions(shared)  # the exact allowlisted alias set may share
    shared_other = copy.deepcopy(shared)
    shared_other["profiles"][0]["acronym"] = "AI-PTCCE"
    if shared_other["profiles"][0]["presentation_profile_id"] not in (
        "calendar_event_create.r1",
        "calendar_event_create_gateway.r1",
    ):
        expect_failure(
            validate_identity_collisions, shared_other, "acronym collisions", "A non-alias joining the share must fail"
        )


def check_v27() -> None:
    """v27 = v26 + live-capable v2 profiles, scoped to selector v25.

    A v2 profile names the same action as the v1 profile it succeeds and keeps
    its title and acronym. Selector v25 selects only the v2 semantic, so within
    what v27 can reach the pair is one identity: check v27 with the superseded
    v1 profiles removed, plus that v26's profiles are unchanged.
    """

    registry = load("presentation_registry/v27.json")
    v26 = load("presentation_registry/v26.json")
    assert registry["profiles"][: len(v26["profiles"])] == v26["profiles"], "v27 rewrote a v26 profile"
    assert registry["semantic_registry_version"] == "keel.semantic_selector_registry.v25"
    selected = {entry["semantic_id"] for entry in load("semantic_registry/v25.json")["entries"]}
    added = registry["profiles"][len(v26["profiles"]) :]
    superseded = {
        profile["semantic_id"].removesuffix(".v2") + ".v1" for profile in added
    }
    assert all(profile["semantic_id"] in selected for profile in added), "v27 profile not selected by v25"
    assert not (superseded & selected), "selector v25 still selects a superseded v1 semantic"
    # Identity is continuous across the pair: a v2 profile stands in for its v1
    # predecessor, so an alias allowlisted for the predecessor still holds.
    predecessor = {
        profile["semantic_id"]: profile["presentation_profile_id"]
        for profile in v26["profiles"]
        if profile["semantic_id"] in superseded
    }
    reachable = copy.deepcopy(registry)
    reachable["profiles"] = []
    for profile in registry["profiles"]:
        if profile["semantic_id"] in superseded:
            continue
        if profile in added:
            profile = copy.deepcopy(profile)
            profile["presentation_profile_id"] = predecessor[
                profile["semantic_id"].removesuffix(".v2") + ".v1"
            ]
        reachable["profiles"].append(profile)
    validate_identity_collisions(reachable)


def check_v28() -> None:
    """v28 = v27 + the Generate Text v2 profile, scoped to selector v26.

    Generate Text v2 keeps v1's title and acronym. Selector v26 selects only
    the v2 semantic, so within what v28 can reach the pair is one identity:
    check v28 with the superseded v1 profile removed, plus that v27's profiles
    are unchanged.
    """

    registry = load("presentation_registry/v28.json")
    v27 = load("presentation_registry/v27.json")
    assert registry["profiles"][: len(v27["profiles"])] == v27["profiles"], "v28 rewrote a v27 profile"
    assert registry["semantic_registry_version"] == "keel.semantic_selector_registry.v26"
    selected = {entry["semantic_id"] for entry in load("semantic_registry/v26.json")["entries"]}
    added = registry["profiles"][len(v27["profiles"]) :]
    assert [profile["semantic_id"] for profile in added] == ["keel.action.generate_text.v2"]
    assert "keel.action.generate_text.v1" not in selected, "selector v26 still selects Generate Text v1"
    # Every v2 profile (v27's 53 and Generate Text) stands in for its v1
    # predecessor, which selector v26 no longer selects; an alias allowlisted
    # for the predecessor still holds.
    v26 = load("presentation_registry/v26.json")
    successors = [*v27["profiles"][len(v26["profiles"]) :], *added]
    superseded = {profile["semantic_id"].removesuffix(".v2") + ".v1" for profile in successors}
    assert not (superseded & selected), "selector v26 still selects a superseded v1 semantic"
    predecessor = {
        profile["semantic_id"]: profile["presentation_profile_id"]
        for profile in registry["profiles"]
        if profile["semantic_id"] in superseded
    }
    reachable = copy.deepcopy(registry)
    reachable["profiles"] = []
    for profile in registry["profiles"]:
        if profile["semantic_id"] in superseded:
            continue
        if profile in successors:
            profile = copy.deepcopy(profile)
            profile["presentation_profile_id"] = predecessor[
                profile["semantic_id"].removesuffix(".v2") + ".v1"
            ]
        reachable["profiles"].append(profile)
    validate_identity_collisions(reachable)


def check_v29() -> None:
    """v29 = v28 + the online/offline decision mode wording.

    Every v28 profile and fallback is unchanged, the selector stays v26, and
    the only contract change is ``decision_mode_presentation``. v29 validates
    against its own schema, and both files match the builder.
    """

    registry = load("presentation_registry/v29.json")
    schema = load("presentation_registry/v29.schema.json")
    v28 = load("presentation_registry/v28.json")
    assert registry == v29_builder.build_registry(), "v29 registry drifted from its builder"
    assert schema == v29_builder.build_schema(), "v29 schema drifted from its builder"
    jsonschema.Draft202012Validator.check_schema(schema)
    jsonschema.Draft202012Validator(schema).validate(registry)
    assert registry["profiles"] == v28["profiles"], "v29 rewrote a v28 profile"
    assert registry["fallback_profiles"] == v28["fallback_profiles"], "v29 rewrote a v28 fallback"
    assert registry["semantic_registry_version"] == "keel.semantic_selector_registry.v26"
    before = copy.deepcopy(v28)
    after = copy.deepcopy(registry)
    del after["human_artifact_contract"]["decision_mode_presentation"]
    for doc in (before, after):
        doc.pop("$schema")
        doc.pop("version")
    assert before == after, "v29 changed more than the decision mode wording"
    wording = registry["human_artifact_contract"]["decision_mode_presentation"]
    assert wording["decision_provenance"] == {
        "online": "Attested by Keel",
        "offline": "Signed by site enforcer {enforcer_id}",
    }
    for mode, template in wording["decision_provenance"].items():
        fields = [name for _, name, _, _ in string.Formatter().parse(template) if name is not None]
        assert fields == wording["decision_provenance_placeholders"][mode], f"{mode} provenance placeholders"
    assert wording["line_order"] == ["Decision", "Mode", "Context"]


def main() -> None:
    check_v22()
    check_v23()
    check_v24()
    check_v25()
    check_v26()
    check_v27()
    check_v28()
    check_v29()
    check_alias_rule_on_v22()


if __name__ == "__main__":
    main()

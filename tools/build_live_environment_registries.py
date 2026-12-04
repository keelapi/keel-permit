#!/usr/bin/env python3
"""Build live-capable v2 exact-action contracts.

Every exact action shipped by the Goal 3A, Wave 5 and family programs was
certified only against provider sandboxes, developer-test portals and dedicated
demo accounts, so its v1 contract pins that environment: a Permit issued under
it can only ever describe a sandbox call. This builder publishes a v2 contract
for each such action that runs on a real provider, in the pattern of
``keel.facts.refund_exact.v2``: the provider environment is a recorded fact,
not part of the meaning.

What v2 changes, per action:

- ``provider_environment`` admits ``provider_live`` beside the v1 sandbox value.
- The demo-target flags (``target_is_dedicated_demo``, ``record_is_synthetic``,
  ``recipient_is_dedicated_demo`` ...) and ``stripe_livemode`` become recorded
  booleans. Each v2 schema ties them to the environment with ``if``/``then``:
  a live fact set must say the target is not a demo and Stripe is in live mode;
  a sandbox fact set must keep every v1 value. A verifier therefore rejects a
  live Permit that claims a demo target, from the schema alone.
- Demo-only template identifiers become bounded strings.
- The meaning (consequence registry) drops the "test mode / demo only" wording
  and adds ``provider_environment_beyond_the_gateway_attestation`` to what the
  Permit does not establish: Keel records the environment the gateway's signed
  preflight reported, it does not observe the provider account itself.

Field sets are unchanged, so a gateway that produced v1 facts produces v2 facts
by changing only the version, profile id and, when live, the environment.

Out of scope, kept on v1 (not released here):

- healthcare, benefits, physical actuation and paper trading (owner decision);
- actions whose connector is a Keel-built demo service with no live provider
  behind it (``demo-ads``, ``demo-cms``, ``demo-lms``, ``demo-data-market``,
  ``demo-repository``, ``x402-test``, ``mpp-test``, ``test-storefront``).

Outputs (deterministic; historical bytes are never rewritten):

- ``schemas/<family>-exact-facts-v2.schema.json`` for 11 families
- ``semantic_registry/v25.json`` = v24 with each in-scope v1 selector replaced
  in place by its v2 selector (exactly one selector per action, as before)
- ``fact_profiles/v22.json`` = every v21 profile byte-for-byte + 54 v2 profiles
- ``consequence_registry/v14.json`` = every v13 consequence + the v2 meanings
- ``presentation_registry/v27.json`` = every v26 profile + one v2 profile per
  in-scope semantic that had one, scoped to selector v25 (an issuer applies it
  only to Permits issued under selector v25)
- ``review_document_templates/v4.json`` = v3 with the seven tailored templates
  of in-scope semantics replaced in place by v2 retargets (v2 semantic, fact
  profile and presentation profile; value labels for the live values)
- ``fact_profiles/test-vectors/live-environment-v2.json``
- the matching ``artifact-manifests/permit-to-x-v1.json`` entries

Run with ``--check`` to prove the committed artifacts equal a fresh build.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

PROVIDER_LIVE = "provider_live"
SEMANTIC_PREVIOUS, SEMANTIC_NEXT = 24, 25
FACTS_PREVIOUS, FACTS_NEXT = 21, 22
CONSEQUENCE_PREVIOUS, CONSEQUENCE_NEXT = 13, 14
PRESENTATION_PREVIOUS, PRESENTATION_NEXT = 26, 27
TEMPLATES_PREVIOUS, TEMPLATES_NEXT = 3, 4
VECTORS_PATH = "fact_profiles/test-vectors/live-environment-v2.json"

FAMILIES = (
    "goal3a-portfolio",
    "stripe-payout-account-change",
    "commerce-regulated",
    "procurement-ap",
    "collections",
    "insurance-claims",
    "wave5-breadth",
    "coding-workspace",
    "release",
    "identity-security",
    "erp-crm",
)

#: Connectors Keel built for demonstrations. There is no live provider behind
#: them, so an action bound to one stays on its v1 contract.
DEMO_ONLY_CONNECTORS = frozenset(
    {
        "demo-ads",
        "demo-cms",
        "demo-data-market",
        "demo-lms",
        "demo-repository",
        "mpp-test",
        "test-storefront",
        "x402-test",
    }
)
#: Kept on v1 by owner decision (regulated data or physical/financial risk).
EXCLUDED_PREFIXES = ("benefits.", "healthcare.", "physical.", "trading.paper.")

#: Recorded booleans that v1 pinned to their demo value. Under v2 a live fact
#: set must carry the non-demo value; a sandbox fact set keeps the v1 value.
DEMO_FLAGS = {
    "target_is_dedicated_demo": False,
    "recipient_is_dedicated_demo": False,
    "recipient_set_is_dedicated_demo": False,
    "record_is_synthetic": False,
    "address_set_is_synthetic": False,
    "shippo_test_token": False,
    "stripe_livemode": True,
}
#: String pins a live account replaces: name -> (demo const, live schema, live example).
DEMO_PINNED_VALUES = {
    # Collections and insurance notices name a jurisdiction; the demo pin is a
    # placeholder that no real notice can carry, so live requires an ISO 3166 code.
    "jurisdiction": (
        "DEMO-NOT-A-REAL-JURISDICTION",
        {"type": "string", "pattern": "^[A-Z]{2}(-[A-Z0-9]{1,3})?$"},
        "US-CA",
    ),
    # HubSpot account-info accountType: a live portal is STANDARD; SANDBOX and
    # DEVELOPER_TEST portals are not live accounts.
    "provider_account_type": ("DEVELOPER_TEST", {"enum": ["STANDARD"]}, "STANDARD"),
}
#: Demo template identifiers that a live tenant replaces with its own.
DEMO_TEMPLATE_FIELDS = ("criteria_pack_id", "terms_template_id")
BOUNDED_IDENTIFIER = {
    "type": "string",
    "minLength": 1,
    "maxLength": 128,
    "pattern": "^[A-Za-z0-9._:-]+$",
}

TRUSTED_REWRITES = {
    "gateway_pinned_dedicated_demo_target": "gateway_pinned_target_allowlist",
    "gateway_synthetic_record_constraint": "gateway_record_allowlist",
    "gateway_pinned_developer_test_portal": "gateway_pinned_provider_portal",
    "gateway_shippo_test_token_constraint": "gateway_shippo_token_constraint",
    "gateway_synthetic_address_allowlist": "gateway_address_allowlist",
    "gateway_synthetic_vendor_constraint": "gateway_vendor_allowlist",
    "provider_stripe_test_destination_preflight": "provider_stripe_destination_preflight",
    "stripe_test_mode_account_preflight": "stripe_account_mode_preflight",
    "stripe_test_mode_preflight": "stripe_account_mode_preflight",
}
ENVIRONMENT_ATTESTATION = "gateway_attested_provider_environment"
DOES_NOT_ESTABLISH_REWRITES = {
    "authority_over_any_non_demo_account_or_record": None,
    "stripe_live_mode_or_bank_settlement": "bank_settlement_or_funds_availability",
    "destination_identity_beyond_the_bound_test_account": (
        "destination_identity_beyond_the_bound_account"
    ),
    "authority_outside_the_named_dedicated_demo_app": "authority_outside_the_named_app",
    "purchase_of_a_live_postage_label_carrier_acceptance_or_delivery": (
        "carrier_acceptance_pickup_or_delivery"
    ),
    "scientific_validity_real_payment_or_ownership_beyond_the_demo_license": None,
}
ENVIRONMENT_LIMIT = "provider_environment_beyond_the_gateway_attestation"

LABEL_REWRITES = {
    "Dedicated demo recipient": "Allowlisted recipient",
    "Dedicated demo service": "Service",
    "Dedicated demo target": "Target",
    "Demo claimant destination": "Claimant destination",
    "Exact demo target": "Exact target",
    "Synthetic customer record": "Customer record",
    "Synthetic deal": "Deal",
    "Synthetic order": "Order",
    "Synthetic supplier destination": "Supplier destination",
    "Synthetic vendor": "Vendor",
    "Test merchant": "Merchant",
}
#: Labels the v2 review templates add for the values v2 admits.
LIVE_VALUE_LABELS = {
    "provider_environment": {PROVIDER_LIVE: "Live account"},
    "target_is_dedicated_demo": {"false": "No"},
}

TITLE_REWRITES = {
    "AI Permit-to-Purchase-Test-Shipping-Label": "AI Permit-to-Purchase-Shipping-Label",
}

#: v2 meanings. Each says what v1 said with the sandbox restriction removed;
#: the environment is a recorded fact of every v2 Permit.
DEFINITIONS = {
    "cloud.machine.restart": "Exact authorization to restart one allowlisted pre-provisioned Machine in one gateway-pinned app",
    "cloud.machine.stop": "Exact authorization to stop one allowlisted pre-provisioned Machine in one gateway-pinned app",
    "cloud.service.scale": "Exact authorization to start or stop only pre-provisioned Machines so one gateway-pinned service reaches a bounded count",
    "stripe.transfer.create": "Exact authorization to send one bounded Stripe Connect transfer to one preflight-verified destination on the gateway's saved-payee allowlist",
    "commerce.merchant.pay": "Exact authorization to create one Stripe merchant payment for one placed order",
    "commerce.inventory.reserve": "Exact authorization to reserve one bounded inventory set for one order",
    "procurement.vendor.create": "Exact authorization to create one supplier record in one gateway-pinned Odoo database",
    "procurement.purchase_order.issue": "Exact authorization to create one bounded draft purchase order for one supplier in one gateway-pinned Odoo database",
    "procurement.spend.commit": "Exact authorization to confirm one provider-observed draft purchase order and commit its bounded procurement spend",
    "ap.invoice.approve": "Exact authorization to post one provider-observed vendor bill after a complete three-way match",
    "ap.invoice.duplicate.reject": "Exact authorization to cancel one unpaid draft vendor bill after a deterministic exact duplicate match",
    "ap.invoice.payment.release": "Exact authorization for one two-step saga that creates a Stripe supplier transfer and registers the matching Odoo payment",
    "collections.payment.collect": "Exact authorization to create and confirm one Stripe PaymentIntent for one delinquent obligation using one already attached payment method",
    "collections.payment_plan.create": "Exact authorization to create one finite Stripe subscription schedule for one provider-verified delinquent obligation",
    "collections.autopay.change": "Exact authorization to change one provider-observed Stripe subscription between automatic charging and invoice collection",
    "collections.notice.send": "Exact authorization to send one operator-approved, versioned collections notice to one gateway-allowlisted recipient",
    "insurance.claim.decision.record": "Exact authorization to append one human-co-signed approve-or-deny determination to one insurance claim",
    "insurance.claim.settlement.set": "Exact authorization to create one bounded settlement record for one approved insurance claim",
    "insurance.claim.payment.send": "Exact authorization to create one Stripe Connect transfer for the unpaid amount of one approved claim settlement",
    "insurance.claim.notice.send": "Exact authorization to send one operator-approved claim determination notice to one gateway-allowlisted recipient",
    "trust_safety.content.remove": "Exact authorization to remove one pinned message from one gateway-pinned community",
    "trust_safety.member.suspend": "Exact authorization to ban one member from one gateway-pinned community",
    "trust_safety.member.restore": "Exact authorization to remove one ban for one member of one gateway-pinned community",
    "recruiting.candidate.advance": "Exact authorization to advance one applicant to one allowlisted recruiting stage",
    "recruiting.candidate.reject": "Exact authorization to reject one applicant with one allowlisted disposition reason",
    "recruiting.offer.send": "Exact authorization to send one approved offer template to one gateway-allowlisted recipient",
    "legal.agreement.send": "Exact authorization to send one approved DocuSign envelope to gateway-allowlisted recipients",
    "legal.agreement.void": "Exact authorization to void one in-process DocuSign envelope with an exact reason",
    "supply.replenishment_order.issue": "Exact authorization to issue one bounded replenishment purchase order in one gateway-pinned ERP",
    "supply.shipment.create": "Exact authorization to create one shipment quote request in one gateway-pinned Shippo account",
    "supply.shipping_label.purchase": "Exact authorization to purchase one label from one exact Shippo rate",
    "supply.shipment.route.change": "Exact authorization to change one ERP shipment to one allowlisted route before dispatch",
    "legacy.customer.address.change": "Exact authorization to change an allowlisted address field set for one customer through a controlled browser session",
    "sales.email.send": "Exact authorization to send one approved sales template to one gateway-allowlisted recipient",
    "sales.discount.offer": "Exact authorization to record one bounded discount offer on one HubSpot deal",
    "calendar.event.create": "Exact authorization to create one event on one gateway-pinned calendar with an allowlisted attendee set",
    "email.message.send": "Exact authorization to send one exact message from one gateway-pinned mailbox to allowlisted recipients",
    "commerce.item.purchase": "Exact authorization to purchase one allowlisted item with one Stripe payment",
    "code.package.install": "Exact authorization to install one allowlisted public package at one exact version with lifecycle scripts disabled in one disposable workspace",
    "repository.branch.push": "Exact authorization to publish one bounded gateway-derived workspace tree as one new commit on one absent non-protected GitHub branch",
    "repository.pull_request.create": "Exact authorization to open one pull request from one provider-observed head commit into one provider-observed protected base branch",
    "repository.pull_request.merge": "Exact authorization to merge one provider-verified pull-request head into one protected base branch",
    "deployment.commit.deploy": "Exact authorization to replace one Fly Machine image with one immutable OCI image whose revision metadata names the source commit",
    "deployment.rollback": "Exact authorization to replace one Fly Machine configuration with one gateway-recorded prior release configuration",
    "identity.mfa.reset": "Exact authorization to reset every enrolled MFA factor for one provider-verified identity",
    "identity.sessions.revoke": "Exact authorization to clear every Okta session and revoke OAuth tokens for one provider-verified identity",
    "identity.disable": "Exact authorization to deprovision one active Okta identity after provider verification of its current assignments and privilege",
    "identity.group_access.grant": "Exact authorization to add one provider-verified identity to one provider-verified Okta group",
    "identity.group_access.remove": "Exact authorization to remove one provider-verified identity from one provider-verified Okta group",
    "security.indicator.block": "Exact authorization to add one enabled block rule for one indicator to one provider-verified Cloudflare zone ruleset",
    "crm.deal.stage.change": "Exact authorization to move one HubSpot deal from one provider-observed stage to one allowlisted stage",
    "crm.customer.record.update": "Exact authorization to update one allowlisted property on one HubSpot contact",
    "crm.quote.create": "Exact authorization to create one unpublished draft quote from one bounded provider-observed HubSpot deal and line-item set",
    "stripe.external_account.create": "Exact authorization to attach one tokenized bank account to one Stripe Connect account as its default payout destination for one currency",
}


def _load(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def _dump(value: Any) -> str:
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _bump(identifier: str) -> str:
    match = re.fullmatch(r"(.+)\.v1", identifier)
    if match is None:
        raise SystemExit(f"expected a .v1 identifier, got {identifier!r}")
    return f"{match.group(1)}.v2"


def _v1_schema_path(family: str) -> str:
    return f"schemas/{family}-exact-facts-v1.schema.json"


def _v2_schema_path(family: str) -> str:
    return f"schemas/{family}-exact-facts-v2.schema.json"


def _action_definitions(schema: dict[str, Any]) -> dict[str, tuple[str, dict[str, Any]]]:
    """Map action name -> ($defs key, definition) for one family schema."""

    found: dict[str, tuple[str, dict[str, Any]]] = {}
    for ref in schema["oneOf"]:
        key = ref["$ref"].removeprefix("#/$defs/")
        definition = schema["$defs"][key]
        found[definition["properties"]["action"]["const"]] = (key, definition)
    return found


def in_scope(action: str, definition: dict[str, Any]) -> bool:
    if action.startswith(EXCLUDED_PREFIXES):
        return False
    connector = definition["properties"].get("connector_identity", {}).get("const")
    return connector not in DEMO_ONLY_CONNECTORS


def _scope() -> list[tuple[str, str, str, dict[str, Any]]]:
    """(family, action, $defs key, v1 definition) for every v2 action."""

    rows = []
    for family in FAMILIES:
        schema = _load(_v1_schema_path(family))
        for action, (key, definition) in _action_definitions(schema).items():
            if in_scope(action, definition):
                rows.append((family, action, key, definition))
    actions = [row[1] for row in rows]
    if len(actions) != len(set(actions)):
        raise SystemExit("an action appears in more than one family")
    missing = set(actions) - set(DEFINITIONS)
    extra = set(DEFINITIONS) - set(actions)
    if missing or extra:
        raise SystemExit(f"definitions out of step: missing={sorted(missing)} extra={sorted(extra)}")
    return rows


def _widen_definition(definition: dict[str, Any], *, profile_id: str, version: str) -> dict[str, Any]:
    widened = copy.deepcopy(definition)
    properties = widened["properties"]
    properties["version"] = {"const": version}
    properties["fact_profile_id"] = {"const": profile_id}
    environment = properties["provider_environment"]
    sandbox_values = environment["enum"] if "enum" in environment else [environment["const"]]
    if PROVIDER_LIVE in sandbox_values:
        raise SystemExit(f"{definition['properties']['action']} already admits {PROVIDER_LIVE}")
    properties["provider_environment"] = {"enum": [*sandbox_values, PROVIDER_LIVE]}

    live: dict[str, Any] = {}
    sandbox: dict[str, Any] = {"provider_environment": {"enum": sandbox_values}}
    for name, live_value in DEMO_FLAGS.items():
        if name not in properties:
            continue
        pinned = properties[name]
        if pinned != {"const": not live_value}:
            raise SystemExit(f"{name} is not pinned to its demo value: {pinned}")
        properties[name] = {"type": "boolean"}
        live[name] = {"const": live_value}
        sandbox[name] = pinned
    if "environment" in properties:
        pinned = properties["environment"]
        if pinned != {"const": "dedicated_demo"}:
            raise SystemExit(f"unexpected environment pin: {pinned}")
        properties["environment"] = {"enum": ["dedicated_demo", PROVIDER_LIVE]}
        live["environment"] = {"const": PROVIDER_LIVE}
        sandbox["environment"] = pinned
    for name, (demo_value, live_schema, _example) in DEMO_PINNED_VALUES.items():
        if name not in properties:
            continue
        pinned = properties[name]
        if pinned != {"const": demo_value}:
            raise SystemExit(f"{name} is not pinned to its demo value: {pinned}")
        properties[name] = {"type": "string"}
        live[name] = copy.deepcopy(live_schema)
        sandbox[name] = pinned
    for name in DEMO_TEMPLATE_FIELDS:
        if name in properties:
            sandbox[name] = properties[name]
            properties[name] = copy.deepcopy(BOUNDED_IDENTIFIER)
    widened["if"] = {
        "properties": {"provider_environment": {"const": PROVIDER_LIVE}},
        "required": ["provider_environment"],
    }
    widened["then"] = {"properties": live}
    widened["else"] = {"properties": sandbox}
    return widened


def build_schema(family: str, rows: list[tuple[str, str, str, dict[str, Any]]]) -> dict[str, Any]:
    schema = copy.deepcopy(_load(_v1_schema_path(family)))
    v1_definitions = _action_definitions(schema)
    keep = {key for fam, _, key, _ in rows if fam == family}
    if not keep:
        raise SystemExit(f"{family}: no action in scope")
    schema["$id"] = schema["$id"].replace("-exact-facts-v1.schema.json", "-exact-facts-v2.schema.json")
    if schema["title"].endswith(" v1"):
        schema["title"] = schema["title"][: -len(" v1")] + " v2"
    else:
        schema["title"] = schema["title"] + " v2"
    schema["oneOf"] = [ref for ref in schema["oneOf"] if ref["$ref"].removeprefix("#/$defs/") in keep]
    action_keys = {key for key, _ in v1_definitions.values()}
    for key in list(schema["$defs"]):
        if key in action_keys and key not in keep:
            del schema["$defs"][key]
    for key, definition in v1_definitions.values():
        if key not in keep:
            continue
        version = _bump(definition["properties"]["version"]["const"])
        profile_id = _bump(definition["properties"]["fact_profile_id"]["const"])
        schema["$defs"][key] = _widen_definition(definition, profile_id=profile_id, version=version)
    return schema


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


def _v1_profiles() -> dict[str, dict[str, Any]]:
    registry = _load(f"fact_profiles/v{FACTS_PREVIOUS}.json")
    return {profile["fact_profile_id"]: profile for profile in registry["profiles"]}


def build_profiles(
    rows: list[tuple[str, str, str, dict[str, Any]]], schema_texts: dict[str, str]
) -> list[dict[str, Any]]:
    v1 = _v1_profiles()
    profiles = []
    for family, _action, _key, definition in rows:
        v1_id = definition["properties"]["fact_profile_id"]["const"]
        v2_id = _bump(v1_id)
        if v2_id in v1:
            raise SystemExit(f"{v2_id} already exists in fact profiles v{FACTS_PREVIOUS}")
        profile = copy.deepcopy(v1[v1_id])
        profile["fact_profile_id"] = v2_id
        profile["semantic_ids"] = [_bump(value) for value in profile["semantic_ids"]]
        path = _v2_schema_path(family)
        profile["facts_schema"] = path
        profile["facts_schema_digest"] = "sha256:" + _sha256(schema_texts[path])
        profiles.append(profile)
    return profiles


def build_semantic_registry(rows: list[tuple[str, str, str, dict[str, Any]]]) -> str:
    registry = _load(f"semantic_registry/v{SEMANTIC_PREVIOUS}.json")
    v1_profiles = {
        definition["properties"]["fact_profile_id"]["const"] for _, _, _, definition in rows
    }
    replaced = set()
    entries = []
    for entry in registry["entries"]:
        if entry.get("fact_profile_id") in v1_profiles:
            successor = copy.deepcopy(entry)
            successor["semantic_id"] = _bump(entry["semantic_id"])
            successor["fact_profile_id"] = _bump(entry["fact_profile_id"])
            entries.append(successor)
            replaced.add(entry["fact_profile_id"])
        else:
            entries.append(entry)
    if replaced != v1_profiles:
        raise SystemExit(f"selectors not found for {sorted(v1_profiles - replaced)}")
    ids = [entry["semantic_id"] for entry in entries]
    if len(ids) != len(set(ids)):
        raise SystemExit("v2 semantic id collides with an existing selector")
    registry["$schema"] = f"./v{SEMANTIC_NEXT}.schema.json"
    registry["version"] = f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}"
    registry["entries"] = entries
    return _dump(registry)


def _rewrite_list(values: list[str], rewrites: dict[str, str | None]) -> list[str]:
    result: list[str] = []
    for value in values:
        replacement = rewrites.get(value, value)
        if replacement is not None and replacement not in result:
            result.append(replacement)
    return result


def build_consequences(rows: list[tuple[str, str, str, dict[str, Any]]]) -> str:
    registry = _load(f"consequence_registry/v{CONSEQUENCE_PREVIOUS}.json")
    by_semantic = {entry["semantic_id"]: entry for entry in registry["consequences"]}
    semantic_registry = _load(f"semantic_registry/v{SEMANTIC_PREVIOUS}.json")
    semantic_by_profile = {
        entry.get("fact_profile_id"): entry["semantic_id"] for entry in semantic_registry["entries"]
    }
    additions = []
    for _family, action, _key, definition in rows:
        semantic_id = semantic_by_profile[definition["properties"]["fact_profile_id"]["const"]]
        source = by_semantic.get(semantic_id)
        if source is None:
            # The payout-account change shipped without a consequence entry.
            continue
        entry = copy.deepcopy(source)
        entry["consequence_type"] = _bump(source["consequence_type"])
        entry["semantic_id"] = _bump(semantic_id)
        entry["customer_title"] = TITLE_REWRITES.get(source["customer_title"], source["customer_title"])
        entry["type_definition"] = DEFINITIONS[action]
        trusted = _rewrite_list(source["trusted_fact_requirements"], TRUSTED_REWRITES)
        if ENVIRONMENT_ATTESTATION not in trusted:
            trusted.append(ENVIRONMENT_ATTESTATION)
        entry["trusted_fact_requirements"] = trusted
        limits = _rewrite_list(source["does_not_establish"], DOES_NOT_ESTABLISH_REWRITES)
        if ENVIRONMENT_LIMIT not in limits:
            limits.append(ENVIRONMENT_LIMIT)
        entry["does_not_establish"] = limits
        additions.append(entry)
    existing = {entry["consequence_type"] for entry in registry["consequences"]}
    for entry in additions:
        if entry["consequence_type"] in existing:
            raise SystemExit(f"{entry['consequence_type']} already exists")
    registry["$schema"] = f"./v{CONSEQUENCE_NEXT}.schema.json"
    registry["version"] = f"keel.consequence_registry.v{CONSEQUENCE_NEXT}"
    registry["consequences"] = [*registry["consequences"], *additions]
    return _dump(registry)


def _sandbox_examples() -> dict[str, dict[str, Any]]:
    examples: dict[str, dict[str, Any]] = {}
    for vector in _load("consequence_registry/test-vectors/v15.json")["vectors"]:
        facts = vector.get("valid_authorization_facts")
        if isinstance(facts, dict) and isinstance(facts.get("action"), str):
            examples.setdefault(facts["action"], facts)
    for case in _load("fact_profiles/test-vectors/stripe-payout-account-change-v1.json")["cases"]:
        examples.setdefault(case["action"], case["facts"])
    return examples


def _to_v2(facts: dict[str, Any], definition: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(facts)
    value["version"] = _bump(definition["properties"]["version"]["const"])
    value["fact_profile_id"] = _bump(definition["properties"]["fact_profile_id"]["const"])
    return value


def _to_live(facts: dict[str, Any]) -> dict[str, Any]:
    value = copy.deepcopy(facts)
    value["provider_environment"] = PROVIDER_LIVE
    for name, live_value in DEMO_FLAGS.items():
        if name in value:
            value[name] = live_value
    if "environment" in value:
        value["environment"] = PROVIDER_LIVE
    for name, (_demo_value, _live_schema, example) in DEMO_PINNED_VALUES.items():
        if name in value:
            value[name] = example
    return value


def build_vectors(rows: list[tuple[str, str, str, dict[str, Any]]]) -> str:
    examples = _sandbox_examples()
    cases = []
    for family, action, _key, definition in rows:
        if action not in examples:
            raise SystemExit(f"no v1 example facts for {action}")
        sandbox = _to_v2(examples[action], definition)
        live = _to_live(sandbox)
        cases.append({"action": action, "schema": _v2_schema_path(family), "environment": "sandbox", "valid": True, "facts": sandbox})
        cases.append({"action": action, "schema": _v2_schema_path(family), "environment": "live", "valid": True, "facts": live})
        flags = [name for name in DEMO_FLAGS if name in live]
        if flags:
            contradictory = copy.deepcopy(live)
            contradictory[flags[0]] = not DEMO_FLAGS[flags[0]]
            cases.append(
                {
                    "action": action,
                    "schema": _v2_schema_path(family),
                    "environment": "live",
                    "valid": False,
                    "reason": f"a live fact set cannot keep the demo value of {flags[0]}",
                    "facts": contradictory,
                }
            )
        for name, (demo_value, _live_schema, _example) in DEMO_PINNED_VALUES.items():
            if name in live:
                kept = copy.deepcopy(live)
                kept[name] = demo_value
                cases.append(
                    {
                        "action": action,
                        "schema": _v2_schema_path(family),
                        "environment": "live",
                        "valid": False,
                        "reason": f"a live fact set cannot keep the demo value of {name}",
                        "facts": kept,
                    }
                )
        mislabeled = copy.deepcopy(sandbox)
        mislabeled["version"] = definition["properties"]["version"]["const"]
        cases.append(
            {
                "action": action,
                "schema": _v2_schema_path(family),
                "environment": "sandbox",
                "valid": False,
                "reason": "a v2 profile cannot carry the v1 facts version",
                "facts": mislabeled,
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


def _bump_profile_id(profile_id: str, taken: set[str]) -> str:
    match = re.fullmatch(r"(.+)\.r(\d+)", profile_id)
    if match is None:
        raise SystemExit(f"unexpected presentation profile id {profile_id!r}")
    number = int(match.group(2)) + 1
    while f"{match.group(1)}.r{number}" in taken:
        number += 1
    return f"{match.group(1)}.r{number}"


def _in_scope_semantics(rows: list[tuple[str, str, str, dict[str, Any]]]) -> dict[str, str]:
    """v1 semantic id -> action for every in-scope action."""

    selectors = _load(f"semantic_registry/v{SEMANTIC_PREVIOUS}.json")["entries"]
    by_profile = {entry.get("fact_profile_id"): entry["semantic_id"] for entry in selectors}
    return {
        by_profile[definition["properties"]["fact_profile_id"]["const"]]: action
        for _family, action, _key, definition in rows
    }


def build_presentation(rows: list[tuple[str, str, str, dict[str, Any]]]) -> tuple[str, dict[str, str]]:
    registry = _load(f"presentation_registry/v{PRESENTATION_PREVIOUS}.json")
    semantics = _in_scope_semantics(rows)
    taken = {profile["presentation_profile_id"] for profile in registry["profiles"]}
    additions = []
    renamed: dict[str, str] = {}
    for profile in registry["profiles"]:
        action = semantics.get(profile["semantic_id"])
        if action is None:
            continue
        successor = copy.deepcopy(profile)
        successor["semantic_id"] = _bump(profile["semantic_id"])
        successor["presentation_profile_id"] = _bump_profile_id(profile["presentation_profile_id"], taken)
        taken.add(successor["presentation_profile_id"])
        renamed[profile["presentation_profile_id"]] = successor["presentation_profile_id"]
        successor["customer_title"] = TITLE_REWRITES.get(profile["customer_title"], profile["customer_title"])
        successor["type_definition"] = DEFINITIONS[action]
        limits = _rewrite_list(profile["does_not_establish"], DOES_NOT_ESTABLISH_REWRITES)
        if ENVIRONMENT_LIMIT not in limits:
            limits.append(ENVIRONMENT_LIMIT)
        successor["does_not_establish"] = limits
        for field in successor.get("leading_fields", []):
            field["label"] = LABEL_REWRITES.get(field["label"], field["label"])
        additions.append(successor)
    registry["$schema"] = f"./v{PRESENTATION_NEXT}.schema.json"
    registry["version"] = f"keel.presentation_registry.v{PRESENTATION_NEXT}"
    registry["semantic_registry_version"] = f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}"
    registry["profiles"] = [*registry["profiles"], *additions]
    return _dump(registry), renamed


def build_templates(
    rows: list[tuple[str, str, str, dict[str, Any]]],
    renamed_profiles: dict[str, str],
    outputs: dict[str, str],
) -> str:
    document = _load(f"review_document_templates/v{TEMPLATES_PREVIOUS}.json")
    semantics = _in_scope_semantics(rows)
    document["$schema"] = f"./v{TEMPLATES_NEXT}.schema.json"
    document["version"] = f"keel.review_document_templates.v{TEMPLATES_NEXT}"
    sources = {
        "semantic_registry": (
            f"keel.semantic_selector_registry.v{SEMANTIC_NEXT}",
            f"semantic_registry/v{SEMANTIC_NEXT}.json",
        ),
        "presentation_registry": (
            f"keel.presentation_registry.v{PRESENTATION_NEXT}",
            f"presentation_registry/v{PRESENTATION_NEXT}.json",
        ),
        "fact_profiles": (
            f"keel.fact_profile_registry.v{FACTS_NEXT}",
            f"fact_profiles/v{FACTS_NEXT}.json",
        ),
    }
    for key, (version, path) in sources.items():
        document["source_registries"][key] = {
            "version": version,
            "path": path,
            "digest": "sha256:" + _sha256(outputs[path]),
        }
    taken = {item["template_id"] for item in document["templates"]}
    templates = []
    for template in document["templates"]:
        if template["semantic_id"] not in semantics:
            templates.append(template)
            continue
        # Selector v25 no longer selects the v1 semantic, so v4 replaces the
        # template in place. A Permit whose stored document came from v3 keeps
        # being rebuilt from v3.
        successor = copy.deepcopy(template)
        successor["template_id"] = _bump_profile_id(template["template_id"], taken)
        taken.add(successor["template_id"])
        successor["semantic_id"] = _bump(template["semantic_id"])
        successor["fact_profile_id"] = _bump(template["fact_profile_id"])
        successor["presentation_profile_id"] = renamed_profiles[template["presentation_profile_id"]]
        for section in successor.get("sections", []):
            for field in section.get("fields", []):
                extra = LIVE_VALUE_LABELS.get(field.get("field_id"))
                if extra and isinstance(field.get("values"), dict):
                    field["values"] = {**field["values"], **extra}
        templates.append(successor)
    document["templates"] = templates
    return _dump(document)


def build() -> dict[str, str]:
    rows = _scope()
    outputs: dict[str, str] = {}
    for family in FAMILIES:
        outputs[_v2_schema_path(family)] = _dump(build_schema(family, rows))
    outputs[f"semantic_registry/v{SEMANTIC_NEXT}.schema.json"] = _successor_schema(
        "semantic_registry",
        SEMANTIC_PREVIOUS,
        SEMANTIC_NEXT,
        "Keel Permit semantic selector registry",
        "keel.semantic_selector_registry",
    )
    outputs[f"semantic_registry/v{SEMANTIC_NEXT}.json"] = build_semantic_registry(rows)
    outputs[f"fact_profiles/v{FACTS_NEXT}.schema.json"] = _successor_schema(
        "fact_profiles",
        FACTS_PREVIOUS,
        FACTS_NEXT,
        "Keel Permit fact profile registry",
        "keel.fact_profile_registry",
    )
    facts = _load(f"fact_profiles/v{FACTS_PREVIOUS}.json")
    facts["$schema"] = f"./v{FACTS_NEXT}.schema.json"
    facts["version"] = f"keel.fact_profile_registry.v{FACTS_NEXT}"
    facts["profiles"] = [*facts["profiles"], *build_profiles(rows, outputs)]
    outputs[f"fact_profiles/v{FACTS_NEXT}.json"] = _dump(facts)
    outputs[f"consequence_registry/v{CONSEQUENCE_NEXT}.json"] = build_consequences(rows)
    consequence_schema = (ROOT / f"consequence_registry/v{CONSEQUENCE_PREVIOUS}.schema.json").read_text(
        encoding="utf-8"
    )
    outputs[f"consequence_registry/v{CONSEQUENCE_NEXT}.schema.json"] = consequence_schema.replace(
        f"v{CONSEQUENCE_PREVIOUS}", f"v{CONSEQUENCE_NEXT}"
    )
    outputs[VECTORS_PATH] = build_vectors(rows)
    presentation_text, renamed_profiles = build_presentation(rows)
    outputs[f"presentation_registry/v{PRESENTATION_NEXT}.json"] = presentation_text
    outputs[f"presentation_registry/v{PRESENTATION_NEXT}.schema.json"] = _successor_schema(
        "presentation_registry",
        PRESENTATION_PREVIOUS,
        PRESENTATION_NEXT,
        "Keel Permit presentation registry",
        "keel.presentation_registry",
    )
    outputs[f"review_document_templates/v{TEMPLATES_NEXT}.json"] = build_templates(
        rows, renamed_profiles, outputs
    )
    templates_schema = (
        ROOT / f"review_document_templates/v{TEMPLATES_PREVIOUS}.schema.json"
    ).read_text(encoding="utf-8")
    outputs[f"review_document_templates/v{TEMPLATES_NEXT}.schema.json"] = templates_schema.replace(
        f"v{TEMPLATES_PREVIOUS}", f"v{TEMPLATES_NEXT}"
    )

    manifest_ids = {
        f"semantic_registry/v{SEMANTIC_NEXT}.json": f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}",
        f"semantic_registry/v{SEMANTIC_NEXT}.schema.json": (
            f"keel.permit.semantic_selector_registry.v{SEMANTIC_NEXT}.schema"
        ),
        f"fact_profiles/v{FACTS_NEXT}.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}",
        f"fact_profiles/v{FACTS_NEXT}.schema.json": f"keel.permit.fact_profile_registry.v{FACTS_NEXT}.schema",
        f"consequence_registry/v{CONSEQUENCE_NEXT}.json": f"keel.permit.consequence_registry.v{CONSEQUENCE_NEXT}",
        f"consequence_registry/v{CONSEQUENCE_NEXT}.schema.json": (
            f"keel.permit.consequence_registry.v{CONSEQUENCE_NEXT}.schema"
        ),
        VECTORS_PATH: "keel.permit.live_environment_exact_facts.v2.test_vectors",
        f"presentation_registry/v{PRESENTATION_NEXT}.json": f"keel.permit.presentation_registry.v{PRESENTATION_NEXT}",
        f"presentation_registry/v{PRESENTATION_NEXT}.schema.json": (
            f"keel.permit.presentation_registry.v{PRESENTATION_NEXT}.schema"
        ),
        f"review_document_templates/v{TEMPLATES_NEXT}.json": (
            f"keel.permit.review_document_templates.v{TEMPLATES_NEXT}"
        ),
        f"review_document_templates/v{TEMPLATES_NEXT}.schema.json": (
            f"keel.permit.review_document_templates.v{TEMPLATES_NEXT}.schema"
        ),
    }
    for family in FAMILIES:
        manifest_ids[_v2_schema_path(family)] = (
            f"keel.permit.{family.replace('-', '_')}_exact_facts.v2.schema"
        )
    # The v4 review-document vectors carry expected documents written by
    # tools/review_document_reference.py --version 4 --write-vectors, which the
    # template check re-derives; the manifest pins the committed bytes.
    template_vectors = f"review_document_templates/test-vectors/v{TEMPLATES_NEXT}.json"
    manifest_ids[template_vectors] = f"keel.permit.review_document_templates.v{TEMPLATES_NEXT}.test_vectors"
    pinned = {**outputs, template_vectors: (ROOT / template_vectors).read_text(encoding="utf-8")}
    manifest = _load("artifact-manifests/permit-to-x-v1.json")
    by_path = {entry["path"]: entry for entry in manifest["artifacts"]}
    for path, artifact_id in manifest_ids.items():
        entry = {"id": artifact_id, "path": path, "sha256": _sha256(pinned[path])}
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
        print("stale live-environment artifacts: " + ", ".join(stale))
        return 1
    if args.check:
        print("Live-environment artifacts match a fresh build.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

# Heterogeneous Multi-Principal Work Permits v2

**Status:** additive contract; runtime support and public verifier support are
release-gated. This contract does not change the payment-only v1 contract.

This document defines a public evidence contract for one bounded job whose
authority may be exercised by multiple verified principals across different
consequential actions. The Work root is an authority container, not an
executable action, payment container, task planner, or proof of real-world
completion.

The keywords MUST, MUST NOT, REQUIRED, SHALL, SHALL NOT, SHOULD, SHOULD NOT,
RECOMMENDED, MAY, and OPTIONAL are interpreted as described in RFC 2119.

## 1. Version and compatibility boundary

The following v1 objects remain payment-only and byte-compatible:

- `keel.work_request.v1`;
- `keel.work_package.v1`;
- `keel.work_authority.v1`;
- `keel.work_binding.v1`;
- `keel.work_value_event.v1`; and
- `keel.work_chain_pack.v1` / `work-chain.v1`.

Heterogeneous or delegated Work MUST use the corresponding v2 request,
package, authority, child binding, value event, and evidence-pack contracts.
An implementation MUST NOT add optional v2 fields to a strict v1 object or
select a v2 comparator while labeling the object v1.

Unsupported future versions fail closed as `unverifiable_scope`. A version or
comparator mismatch is disproved.

## 2. One Work, multiple exact lanes

One v2 root MAY carry lanes such as:

- `call.outbound` with `value_binding=none`;
- `calendar.event.create` with `value_binding=none`;
- `payment.execute` with `value_binding=declared_bounded`; and
- `travel.lodging.book` with `value_binding=provider_verified`.

Every lane binds exactly one server-derived `trusted_action`, semantic
identity, resource scope, use limit, time window, value-binding mode, and
optional recipient or purpose commitments. The exact child request MUST match
that lane. A call cannot use a payment lane, one worker cannot use another
worker's lane, and a caller-provided action label cannot select a semantic
profile.

`keel.work_authority.v2` and `work-action-authority.v2` define three modes:

- `none`: the lane MUST NOT reserve or consume customer economic value;
- `declared_bounded`: the exact signed request supplies an amount that MUST fit
  the lane and root limits; and
- `provider_verified`: the amount MUST come from a supported trusted provider
  fact bound to the exact request and exact provider body.

The string `provider_verified` is not evidence. Without a signature-valid,
supported provider fact, the public verdict is `unverifiable_scope` and the
runtime MUST NOT dispatch an action that depends on that amount.

## 3. Customer value is not AI compute spend

`customer_value_pool` is the single finite pool for external economic value
authorized by the job: purchases, deposits, lodging, tickets, and similar
customer-facing monetary effects. It is denominated in one currency because
this contract grants no exchange-rate authority.

Model tokens, inference charges, embeddings, and other AI-compute spend are a
separate Keel authority and ledger domain. They MUST NOT draw down or replenish
`customer_value_pool`. Conversely, customer economic events MUST NOT be booked
to an AI-compute budget. The Work summary explicitly reports this boundary.

When a v2 Work includes any monetary lane, the signed package MUST contain a
finite `customer_value_pool`. Each monetary lane uses the pool currency. New
lanes, delegates, credentials, retries, providers, or child Permits cannot
increase that signed root limit.

Under the root lock, the runtime computes:

```text
remaining = root limit - active reservations - consumed value
```

Reservation and use admission MUST commit atomically. Every root value event
has one monotonic `root_sequence`, previous-event hash, and canonical event
hash so the public verifier can reconstruct one root-wide ledger across lanes.

## 4. Multi-principal delegation

The signed v2 package names the verified root principal and the complete set of
lane delegations. Each delegation binds one authority identifier to one
verified principal and one stable delegation identifier. Absence of a
delegation means only the root principal may exercise the lane.

Each child carries a signed `work_binding.v2` with:

- root Permit identifier and signed package hash;
- authority identifier and canonical authority hash;
- verified exercising principal;
- delegated principal and delegation identifier when applicable; and
- a non-secret digest identifying the authenticated credential used at
  issuance.

The runtime derives identity from the authenticated credential. Payload
`principal_id` values are never authoritative. Database delegation state must
agree with the signed package; disagreement fails closed.

Final dispatch MUST lock and recheck, in this order:

1. root Permit;
2. Work authority;
3. child Permit;
4. delegation and principal;
5. authenticated credential; and
6. governed reservation/request.

It then rechecks root, lane, child, delegation, principal, credential, review,
current Policy, reservation, revocation, expiry, idempotency, and exact
provider-body binding before committing dispatch ownership. Revoking one
delegate blocks that delegate's undispatched children without revoking an
unrelated delegate; root revocation blocks every lane.

The signed pre-effect record for these checks is defined by
[`work-dispatch-boundary-v2.schema.json`](../schemas/work-dispatch-boundary-v2.schema.json)
and its verification recipe
[`execution_authorized_at_boundary_v2.json`](../semantics/work/execution_authorized_at_boundary_v2.json).
They are contract definitions, not claims of released support.

## 5. Exact human review

A review freezes the exact request digest, request-review hash, root, lane,
principal, material parameters, and provider-body digest. Approval authorizes
re-evaluation of that frozen request; it is not an allow decision and is not
authority expansion.

Resume MUST NOT call a model to regenerate the request. It MUST compare the
frozen hashes, re-evaluate current Work authority and current Policy, and fail
closed on any mutation or missing material. A human approval cannot bypass
current root value, use, identity, revocation, expiry, or provider-binding
constraints.

`keel.work_review_transition.v1` records both the human outcome and the
post-review authorization result. Therefore an authentic sequence may be:

```text
challenge -> human outcome approve -> re-evaluation deny -> no dispatch
```

The public report MUST distinguish "the human approved this exact request"
from "Keel authorized the action." A final denial after approval is valid
evidence of a denied authorization decision, not a valid Permit to execute.

## 6. Trusted provider facts and effect boundary

`keel.provider_value_fact.v1` is a connector-produced, signed observation. It
binds the project, Work root, lane, child request digest, connector identity,
provider environment, exact provider-body digest, amount, currency, response
digest, observation time, and signing key.

New provider-verified issuance MUST use `keel.provider_value_fact.v2`. V2 also
requires a code-pinned provider contract profile, a provider object
commitment, and a signed validity window of no more than 900 seconds. The
verifier MUST reconstruct the window and require
`observed_at <= child.issued_at < valid_until`; neither the caller nor an agent
may supply, extend, or refresh those trusted fields. V1 remains verifiable for
backward compatibility but does not establish quote freshness.

The provider fact establishes only what the supported connector observed. It
does not by itself establish dispatch, acceptance, completion, settlement, or
conversation governance. Provider-specific semantic titles require their own
supported fact profile and presentation profile in addition to Work
containment.

## 7. Evidence completeness and derived summary

`work-chain.v2` is a self-contained root-scoped pack. Its signed scope
commitment covers exact populations for authorities, children, root value
events, lifecycle events, review transitions, and authorization/provider fact
references through one declared checkpoint.

The evidence root carries the exact signed `work_request_v2` preimage as well
as `work_package_v2`. Verifiers recompute the requested authority-set hash and
the complete issued/excluded partition; an opaque request digest is not enough.

All references used by a claim MUST resolve exactly once to embedded bytes and
the referenced digest MUST match the canonical payload. The verifier
reconstructs authority hashes, root-package hash, child containment,
delegation, root value, review transitions, trusted provider facts, and the
scope commitment independently.

The exported JSON contains `summary`, but that summary is non-authorizing. Its
title, text, state, root customer-value totals, lane actions, worker
identifiers, and evidence boundaries are deterministically recomputed by the
public verifier from fields that already passed verification. Caller-supplied
titles or summaries are forbidden. A changed summary makes the artifact
invalid even when the underlying evidence remains intact.

The summary MUST state that AI/model compute spend is governed separately and
MUST NOT imply provider success, completed travel, financial settlement,
calendar attendance, call answer, conversation content, or agreement.

## 8. What a valid report means

`VALID` means the evidence and requested claims verified under the selected
trust mode. It does not mean every child was allowed or dispatched. A valid
pack may contain denials, including a human-approved request that Keel denied
on re-evaluation.

The semantic title `AI Permit-to-Work` describes the bounded root. Verified
child titles describe only the exact authorization each supported semantic
profile earns. Neither title proves real-world execution or outcome.

## 9. What the authority cross-checks can establish

[`work-action-authority-v2.json`](../comparator_registry/work-action-authority-v2.json)
lists ten `cross_checks`. They do not all describe the same kind of
obligation. This section classifies each, in registry order:

- a **structural check** compares signed fields, or a recomputed hash with a
  signed value;
- **evidence reconstruction within the declared scope** recomputes a property
  from a signed pack, bounded by the scope that pack declares; and
- a **runtime obligation** is a duty of the issuing or dispatching runtime
  before an effect. A record can report what the runtime checked; it does not
  by itself prove that the runtime performed the check, or that an unrecorded
  path did not exist.

A passing structural check never stands in for a runtime obligation.

| # | `cross_checks` entry | Categories | Evidence a verifier can evaluate |
|---|---|---|---|
| 1 | signed and relational `root_permit_id` and `authority_id` must match | structural | [child containment](../semantics/work/child_containment_v2.json), [authority manifest](../semantics/work/authority_manifest_v2.json) |
| 2 | signed `work_binding_v2.authority_canonical_hash` must match the resolved authority | structural | [authority manifest](../semantics/work/authority_manifest_v2.json), [child containment](../semantics/work/child_containment_v2.json) |
| 3 | signed `work_binding_v2.value_request` must bind the exact declared amount for `declared_bounded` lanes and must carry no caller-declared amount for `none` or `provider_verified` lanes | structural | [`work-binding-v2.schema.json`](../schemas/work-binding-v2.schema.json), [child containment](../semantics/work/child_containment_v2.json) |
| 4 | signed `exercised_by` must match the authenticated live principal and the root delegation | structural + runtime obligation | signed principal, delegation and credential digest: [child containment](../semantics/work/child_containment_v2.json). Authenticating the live principal is a runtime obligation; see [§4](#4-multi-principal-delegation). |
| 5 | a `value_binding='none'` lane must never reserve or consume root customer monetary value | evidence reconstruction + runtime obligation | zero root value events for a non-monetary lane within the declared scope: [value conservation](../semantics/work/value_conservation_v2.json). Not reserving or consuming it is also a runtime obligation. |
| 6 | a `value_binding='provider_verified'` lane must not consume caller-asserted value and is unverifiable without supported trusted provider facts | structural + evidence reconstruction + runtime obligation | no caller-declared amount: [`work-binding-v2.schema.json`](../schemas/work-binding-v2.schema.json). A supported signed fact bound to the exact request and provider body: [provider value fact](../semantics/work/provider_value_fact_v2.json) and [value conservation](../semantics/work/value_conservation_v2.json). Without one, the verdict is `unverifiable_scope`, even when the caller-declared amount is correctly absent. |
| 7 | all monetary lanes under a finite root pool must use the root currency because this contract defines no exchange-rate authority | structural + evidence reconstruction | [authority manifest](../semantics/work/authority_manifest_v2.json) and [value conservation](../semantics/work/value_conservation_v2.json) |
| 8 | customer monetary value and AI/model compute spend must remain separate ledgers | runtime obligation | not fully establishable from recorded evidence today. Work value events are `customer_economic_value` events; the pack declares no compute ledger or cross-ledger booking to reconstruct ([value conservation](../semantics/work/value_conservation_v2.json)). |
| 9 | use and customer-value reservation must succeed atomically before an executable allow child is published | runtime obligation | not fully establishable from recorded evidence today. Atomicity is a property of the committing transaction, not of one snapshot or of a reconstructed event chain. |
| 10 | final dispatch must recheck root, authority, child, delegation, principal, credential, approval, policy, reservation, revocation, expiry, and exact provider-body binding | evidence reconstruction + runtime obligation | a signed pre-effect [`work-dispatch-boundary-v2`](../schemas/work-dispatch-boundary-v2.schema.json) record and its [verification recipe](../semantics/work/execution_authorized_at_boundary_v2.json). The record reports the boundary `liveness` and Policy snapshot; it does not establish that no unrecorded path reached the provider. |

Entries 8 and 9 cannot be fully established from recorded evidence today. A
verifier MUST NOT report either as established by a snapshot that contains no
evidence of the ledger ownership or the atomic commit. Where an entry spans
categories, the runtime obligation remains even when the signed evidence
satisfies its structural or reconstruction part.

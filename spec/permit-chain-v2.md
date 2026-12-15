# Permit Chain v2 — conserved helper allocations

## 1. What a parent can give away

With `KEEL_R4_ALLOCATION_ENFORCE=enforce`, a helper that receives part of a
parent's budget takes that amount out of the parent's available balance.
If a parent has 100 microdollars and 10 calls and gives one helper 60 and 6,
only 40 and 4 remain for the parent and its other helpers. The first helper
can divide its own 60 and 6 again. The same rule applies at each level.
Retrying the same grant or restarting the helper does not create another slice.

A parent can also limit how many direct children it creates. That limit is
checked when granting authority. It is not a third balance in the signed
ledger. An offline reader can verify the recorded money and call movements
against a trusted signed head. The reader cannot infer how many helpers ran,
whether every real action was recorded, or whether an external effect occurred.

This profile describes the existing `budget.partition_ledger.v2` claim in
claim registry v10. It covers the allocation evidence in a bundle body.
It does not change the Permit wire version or define multi-party signatures.

## 2. Which limits apply

| Limit | Rule at the issuing boundary | Offline v2 replay |
|---|---|---|
| Money | Allocate positive integer millionths of a US dollar within the child envelope and the immediate parent's available balance. | Track `usd_micros`. |
| Calls | A finite parent call cap requires a positive child call allocation within its remaining calls. A missing cap is not zero. | Track `calls` for finite paired budgets. |
| Child count | When set, `max_children` bounds direct grants per project and parent edge. Count existing grants, including inactive ones, before adding one. A child policy cannot increase the parent's bound. | No count field or count verdict. |
| Scopes, tools, data classes, domains and hours | Preserve existing authority comparisons. Narrow allowed sets, retain or extend domain denials and keep allowed hours inside the parent interval in the same time zone. | No balance or new comparator. |

The grant path applies allocation enforcement only in the mode above, for a
child with a parent edge and a budget partition. Child-count policy is a
separate grant check. The root must have a call cap for paired conservation
events. No token balance is introduced. Keep the customer value pool in
[Permit to Work v2 §3](permit-to-work-v2.md) separate from AI compute spend.

## 3. Taking, spending and returning a slice

At child grant creation, lock the allocation tree root and read the parent
under lock. For each finite dimension compute

```text
available = cap − own reservations − own spend
            − sum(full caps of live direct children)
            − sum(subtree spend of inactive direct children)
```

Refuse a slice exceeding either available amount. Within the project, look
up an existing allocation by child envelope and delegate principal before
taking a new slice. Reattach only if the parent allocation, money cap, call
cap and authority edge digest match. A mismatch is
`agent_child_allocation_conflict`. A retry or restart with the same grant
therefore leaves the original slice and its spend intact.

Spend consumes the child's remainder. When authority expires or is revoked,
only unused amounts become available again. Descendant spend stays charged.
Reconciliation processes inactive lineages deepest first, including on
export. The release row records the unused pair once. Its timestamp need
not be the expiry instant. Replay consumes the recorded releases and does
not infer them from a local clock.

## 4. Export and event format

`KEEL_R4_RESERVATION_LEDGER=emit` independently enables ledger recording and
export. With recording off, enforcement alone supplies no signed ledger.
The export document contains `budget_allocation_events` (an array of project
rows) and, when available, `budget_partition_ledger_head` (one object).
A head requires at least one conservation payload and a stored hash on
every row. Multiple roots can share a project sequence.

### 4.1 Event object

The table describes emitted JSON. Section 6 specifies which fields affect
the verdict. UUIDs are strings. A pair is an object with `usd_micros` and
`calls`, both nonnegative JSON integers. Booleans are not integers. A digest
is `sha256:` followed by 64 lowercase hexadecimal digits.

| Field | Type and emitted meaning |
|---|---|
| `id` | UUID of the event |
| `project_id` | UUID of the project |
| `envelope_id` | UUID of the affected budget envelope |
| `allocation_id` | UUID or null. For a partition row, the affected allocation |
| `permit_id`, `reservation_id` | UUID or null and string or null, respectively. Both null on partition rows |
| `is_active` | Boolean or null. False on partition release, true on other partition movements |
| `seq` | Positive integer in the project sequence |
| `transition` | String. For a partition row, `partition_` followed by the movement kind |
| `metric`, `unit` | Strings. Partition rows use `conserved_limits` and `limits` |
| `amount` | Integer. Partition rows copy the movement's money component, including zero for calls alone |
| `idempotency_key` | String identifying the recording operation |
| `ts` | ISO 8601 timestamp string, or null if absent. Naive database times are treated as UTC |
| `previous_event_hash`, `event_hash` | Digests for the preceding and current rows in a signed chain |
| `conservation` | Object below. Omitted when no conservation payload exists |

### 4.2 Conservation object

| Field | Type and meaning |
|---|---|
| `version` | String `keel.budget_partition_event.v2` |
| `root_allocation_id`, `root_budget_envelope_id` | UUIDs of the tree root and its envelope |
| `root_budget` | Original root pair, repeated on every movement |
| `parent_allocation_id`, `parent_agent_id` | Immediate parent's allocation and principal UUIDs, both null at the root |
| `child_allocation_id`, `child_agent_id` | Affected allocation and principal UUIDs, including the root itself on creation |
| `movement` | Pair with one additional string field `kind`, one of `root`, `allocate`, `spend`, `release` |
| `parent_remainder` | Immediate parent's pair after the movement, null at root creation |
| `child_remainder` | Affected allocation's pair after the movement |

### 4.3 Ordering and idempotency

The writer serializes project appends with a transaction advisory lock on
PostgreSQL. It returns an existing row for the same idempotency key before
assigning a sequence number. The lookup is by key alone. Otherwise use 1
for the first row or the preceding project sequence plus one. Include cap,
reservation and other non-partition rows in this same sequence.

Partition keys begin with `r4-ledger:partition-`. Append one of
`root:{id}`, `allocate:{id}`, `release:{id}`,
`spend-calls:{id}:{total}` or `spend-money:{id}:{total}`.
Here `id` is the affected allocation UUID and `total` is the new cumulative
spend in the named dimension, in decimal. The movement records the delta.
A verifier never deduplicates rows by this key.

## 5. Hashes, signed head and trust

Define `H(x)` as the digest string for SHA-256 of the UTF-8 bytes of the
[RFC 8785](https://www.rfc-editor.org/rfc/rfc8785) serialization of JSON
value `x`. Preserve nulls, extra fields and timestamp strings. Do not hash
pretty-printed JSON. The first predecessor is `sha256:` followed by 64
zeroes. Each next predecessor is the preceding row's `event_hash`.
Compute `event_hash` as H of the whole row excluding only `event_hash`.

| Head field | Type and value |
|---|---|
| `version` | String `keel.budget_partition_ledger_head.v2` |
| `project_id` | Project UUID |
| `first_seq`, `last_seq`, `event_count` | Integers giving first sequence, last sequence and number of all project rows |
| `head_hash` | Last row's digest |
| `signed_at` | ISO 8601 timestamp string, emitted in UTC |
| `signature_profile` | String `keel.ed25519.sha256_rfc8785.v1` |
| `issuer_key_id` | Nonempty string identifying the permit-binding signer |
| `canonical_hash` | H of the whole head excluding only `canonical_hash` and `signature` |
| `signature` | String `ed25519:` plus standard Base64 of the Ed25519 signature |

Sign the UTF-8 bytes of the **entire canonical_hash string**, including
`sha256:`. The head commits to all rows through the hash chain. Individual
events have no detached signature.

Use an independently trusted manifest with a `keys` array. The reference
reader uses an explicit manifest, otherwise a cached or bundled source.
Match exactly one entry by `key_id` equal to `issuer_key_id` and `purpose`
equal to `permit_binding_signing`. Apply these filters before counting matches.

- Parse timestamps as ISO 8601, accepting `Z` and assuming UTC if no zone
  appears. The signing time must be in the inclusive `valid_from` to
  `valid_to` interval. Missing or null bounds are open. Reject malformed
  non-null bounds.
- Exclude status `revoked` or `compromised`, and entries whose parseable
  `revoked_at` or `compromised_at` is at or before signing.
- Require a string public key. The unique match must have `public_key`
  beginning with `ed25519:`. Decode its standard Base64 suffix as a raw
  Ed25519 public key. The signature decoder also accepts bare Base64.

## 6. Offline verification

Evaluate the bundle body with its trusted manifest. The subject is
`budget_allocation_events` / `signed_conservation_chain`. Return the first
applicable result in the order below. Prefix every reason suffix in this
section with `BUDGET_PARTITION_LEDGER_V2_`. Unless otherwise stated, a
failure has verdict `disproved`.

### 6.1 Select, order and authenticate

1. Retain object rows from the array. With no object head and no row
   carrying the exact v2 conservation version, emit no v2 claim. Otherwise
   an absent object head or no retained rows gives `insufficient_evidence`
   with `HEAD_MISSING`.
2. Reject any non-integer, boolean or nonpositive `seq` with
   `SEQUENCE_INVALID`. Sort by increasing sequence. Walk from expected 1.
   A larger sequence gives `SEQUENCE_MISSING` naming the expected number.
   A smaller one gives `SEQUENCE_DUPLICATE` naming the repeated number.
3. Require integer, non-boolean `last_seq` and `event_count` or return
   `HEAD_INVALID`. If either exceeds the corresponding observed value,
   return `SEQUENCE_MISSING` naming the next sequence. Any other disagreement,
   wrong version, wrong profile or `first_seq` unequal to 1 gives
   `HEAD_INVALID`. The reference comparison for `first_seq` also treats
   JSON true and 1.0 as equal to 1.
4. Require nonempty strings for signature, canonical hash and issuer key
   ID. Check the head digest, parse signing time, select the key and verify
   the signature as in §5. Any failure gives `SIGNATURE_INVALID`.
5. Check every predecessor and recomputed row digest in sorted order,
   including rows without conservation data. Compare the last declared
   digest to `head_hash`. Any discrepancy gives `SIGNED_HEAD_MISMATCH`.

Thus removing a middle sibling exposes a gap. Appending a contiguous extra
row to an unchanged signed head gives `HEAD_INVALID`. Reusing a sequence
gives `SEQUENCE_DUPLICATE`. Editing a movement without replacing its signed
commitment gives `SIGNED_HEAD_MISMATCH`. There is no separate sibling list
against which to detect an omission or addition in a newly signed, internally
consistent history.

### 6.2 Replay the allocations

Start with empty allocation, root-budget and root-spend maps. Use allocation
IDs across the whole document. Compare and add pairs component by component.
For each authenticated row in sequence order apply these rules.

1. Without an object `conservation`, return `EVENT_INVALID` if the transition
   begins with `partition_`, otherwise skip the row. Skip objects with a
   different conservation version. Count each exact v2 object.
2. Require nonempty string root and child allocation IDs, a string child
   agent ID, outer `allocation_id` equal to the child ID, valid root budget
   and child remainder pairs, and a movement object with a valid pair.
   Failure gives `EVENT_INVALID`.
3. For `root`, require a null or absent parent allocation ID, child ID equal
   to root ID and a previously unseen allocation ID, else `EVENT_INVALID`.
   Movement and child remainder must both equal the root budget, else
   `ROOT_TOTAL_INVALID`. Store that budget, zero spend and an active root
   allocation with its agent, no parent and the full balance. Continue.
4. For all other kinds, require an existing string parent allocation ID or
   return `PARENT_MISSING`. A different root ID or root budget gives
   `ROOT_MISMATCH`. A parent agent mismatch gives `PARENT_MISSING`. A
   malformed parent remainder gives `EVENT_INVALID`.
5. Apply the movement below. Unknown kinds give `EVENT_INVALID`. After
   each movement, require both reported remainders to equal the resulting
   balances or return `REMAINDER_INVALID`.

| Kind | Checks and state changes, in order |
|---|---|
| `allocate` | Require a fresh child ID and active parent or return `EVENT_INVALID`. If either amount exceeds the parent's remaining balance, return `PARENT_EXHAUSTED`. Subtract the pair from the parent. Record an active child with this pair, root, parent and agent. |
| `spend` | Require an existing active child with matching parent and child agent or return `EVENT_INVALID`. If either amount exceeds its balance, return `SPEND_EXCEEDED`. Subtract from the child and add to cumulative root spend. Leave the parent unchanged. |
| `release` | Require the same child identity and activity checks as spend. Require the movement to equal the entire unused child pair or return `RELEASE_INVALID`. Add it to the parent, zero the child and mark it inactive. Keep all spend charged. |

For each root, sum every allocation remainder in that tree, including the
root itself, and add cumulative spend. Inequality with the original pair gives
`ROOT_TOTAL_INVALID`. Without roots or without v2 movements return
`insufficient_evidence` with `EVENTS_MISSING`. Otherwise return `supported`
with `CONSERVED`.

The reader hashes all fields but replays only the fields above. It does
not parse IDs as UUIDs, require strictly positive movements, cross-check
the outer amount against movement, or independently validate project,
envelope, grant, timestamps on rows, idempotency keys or child quotas.
Only allocation requires an active parent. No extra descendant check runs
on release. These distinctions matter when reproducing verdicts.

## 7. Compatibility with v1

[Permit Chain v1 §§2.2 and 5.3](permit-chain-v1.md) still govern v1
records. A v1 usage limit alone supplies no aggregate conservation evidence.
Existing v1 records remain valid under their original rules. Keep
[Verifier Claims v0](verifier-claims-v0.md) pack pins, reservation linkage
and `budget.partition_ledger.v1` cap replay unchanged. Evaluate the v2
claim separately when its evidence is present. A supported v2 result
does not grant authority or change any v1 verdict.

## 8. Test vectors

Each [vector](../test-vectors/permit-chain-v2/) captures a test from
`keel-verifier` revision `365efb2`, file
`tests/test_budget_partition_ledger_v2.py`. Supply `document` as the body
and `trust_root` as a separate test manifest. Compare the claim with
`expected`. The wrapper and `source` are test metadata. These are claim
inputs, not complete outer evidence packs. Never trust a signer merely
because a production document supplies its public key.

| Vector | What changes | Expected verdict and reason suffix |
|---|---|---|
| [C1](../test-vectors/permit-chain-v2/c1-clean.json) | Siblings take (60, 6) and (40, 4) from (100, 10). | supported · `CONSERVED` |
| [C2](../test-vectors/permit-chain-v2/c2-missing-sibling.json) | Remove sequence 2 and keep the head. | disproved · `SEQUENCE_MISSING` |
| [C3](../test-vectors/permit-chain-v2/c3-edited-amount.json) | Change sequence 2 movement from 60 to 61 without updating hashes. | disproved · `SIGNED_HEAD_MISMATCH` |
| [C4](../test-vectors/permit-chain-v2/c4-overallocated-grandchild.json) | Replace sequence 3 with a grandchild taking (61, 7) from (60, 6). Recompute and sign the head. | disproved · `PARENT_EXHAUSTED` |

## 9. Reserved for execution context

The optional field `execution_context` is reserved and **not yet implemented**.
It would identify the decision mode (`Online` or `Offline`), decision maker,
approval method and signed lease reference. An `Offline` decision must be
provable against that lease. This reservation defines no current wire
requirement, runtime behavior or verifier claim.

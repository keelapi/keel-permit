# Permit Chain v2 — conserved helper allocations

## 1. What a parent can give away

With `KEEL_R4_ALLOCATION_ENFORCE=enforce`, a helper that receives part of a
parent's budget takes that amount out of the parent's available balance.
If a parent has 100 microdollars and 10 calls and gives one helper 60 and 6,
only 40 and 4 remain for the parent and its other helpers. The first helper
can divide its own 60 and 6 again. The same rule applies at each level.
Retrying the same grant or restarting the helper does not create another slice.

A parent can also limit how many direct helpers it creates. Every parent in
the tree is checked against its own direct-helper limit. A recorded helper
consumes one slot, and replaying or restarting the same helper does not consume
another. Revocation and expiry do not return that slot. Child count is not a
fungible tree-wide pool: each parent has its own signed direct-helper balance.
An offline reader can verify the recorded money, call and helper movements
against a trusted signed head. The reader cannot infer whether a process was
started outside the recorded Keel path or whether an external effect occurred.

This profile describes the existing `budget.partition_ledger.v2` claim in
claim registry v10. It covers the allocation evidence in a bundle body.
It does not change the Permit wire version or define multi-party signatures.

## 2. Which limits apply

| Limit | Rule at the issuing boundary | Offline v2 replay |
|---|---|---|
| Money | Allocate positive integer millionths of a US dollar, or an explicit 0 as defined in §2.1, within the child envelope and the immediate parent's available balance. | Track `usd_micros`. |
| Calls | A finite parent call cap requires a positive child call allocation within its remaining calls. A missing cap is not zero. | Track `calls` for finite paired budgets. |
| Helper count | When set, `max_children` bounds direct grants per project and parent edge. Count existing grants, including inactive ones, before adding one. | Track optional `helpers` in the same root, movement and remainder objects. Each recorded allocation consumes one parent slot. |
| Scopes, tools, data classes, domains and hours | Preserve the existing `action_verbs`, `action_classes`, `resources`, `data_classes` and `constraints` comparisons. Tool authority is the applicable verb and resource scope, narrowed by the optional `tools` constraint in §2.2. Narrow allowed sets, retain or extend domain denials and keep allowed hours inside the parent interval in the same time zone. | No balance or new comparator. |

The grant path applies allocation enforcement only in the mode above, for a
child with a parent edge and a budget partition. Spawn-time helper enforcement
stays in the authority-grant path; the ledger records and proves that decision
rather than adding a second gate. The root must have a call cap for paired
conservation events. No token balance is introduced. Keep the customer value pool in
[Permit to Work v2 §3](permit-to-work-v2.md) separate from AI compute spend.

### 2.1 Explicit zero money, and what one call counts

A grant's budget partition has four fields: `budget_envelope_id`,
`parent_budget_envelope_id`, `allocated_usd_micros` and `allocated_calls`.
`allocated_usd_micros` equal to the integer 0, with `allocated_calls` an
integer of at least 1, is a calls-only partition: the holder may make that
many calls and may spend no money.

- Zero money is a limit of zero. It never means "unlimited" or "not limited
  here". There is no mode field and no value for unlimited money.
- Absent, null, Boolean, fractional or string money is not zero. A reader or
  issuer MUST refuse it and MUST NOT read it as 0.
- Zero money with calls absent, null or 0 grants nothing and MUST be refused.
- A child of a calls-only partition MUST also have zero money, and a call
  allocation within the parent's.
- A calls-only slice refuses any call whose cost is positive or unknown. A
  call that costs money needs a separate envelope and allocation, and leaves
  the calls-only slice unchanged.

One unit of `allocated_calls` is one authorized call: one decision by the
issuing boundary, or by a site enforcer holding a lease, to allow one request.
It is not one physical effect, one provider attempt or one item handled. A
call that is authorized and then fails still counts, and a single call may
cause many effects or none. A ledger that conserves calls therefore says
nothing about how many effects occurred.

A reader that predates this definition can require money of at least 1 and
reject a calls-only partition. That is the safe result. Issue one only to
readers known to support it.

### 2.2 Which tools a grant allows

`scope.constraints.tools` is optional. When present, the grant allows only the
tools it lists:

```json
"tools": [
  {"connector": "bayline", "tool": "sim.inspect",
   "contract": {"destination_sha256": "<64 hex>", "schema_sha256": "<64 hex>",
                "financial": "none"},
   "limits": [{"argument": "panel", "values": ["east"]},
              {"argument": "sample", "minimum": 1, "maximum": 100}]}
]
```

- Each entry has `connector` and `tool`, and may have `contract` and `limits`.
  A connector and tool pair appears once. A list has 1 to 64 entries. `limits`
  names 1 to 16 arguments, each once. A limit has either `values`, 1 to 64
  distinct values, or both `minimum` and `maximum`, safe integers that bound a
  closed range of integers, with `minimum` not above `maximum`. An entry,
  contract or limit with any other field is malformed.
- `contract` ties the entry to one tool. `destination_sha256` is the lowercase
  hexadecimal SHA-256 of the server's address in the normal form
  `scheme://host:port/path`: lowercase scheme and host, the port always
  written, `/` for an empty path, and no user information, query or fragment.
  `schema_sha256` is that of the RFC 8785 bytes of the tool's input schema.
  `financial` is `none`, the only value defined: a call costs nothing and moves
  no money. A boundary MUST compare all three with its own record of the tool,
  and MUST refuse the call when one differs or it cannot establish one.
- An issuer SHOULD require `contract` for every tool that moves no money. It
  MUST NOT sign an entry without one while two servers offer that tool under
  the same connector, and it MUST NOT sign `none` for a tool that may move
  money.
- Connector, tool and argument names are 1 to 256 printable ASCII characters
  with no spaces, so a person reviewing the grant sees exactly what is signed.
  Two arguments of one tool MUST NOT have names that differ only by case.
- A value is text of 1 to 256 characters, a Boolean or a safe integer. Comparison is exact and typed: no case folding, trimming or
  aliases, and `true` is not `1`.
- A limited argument MUST be present in the call, at the top level of its
  arguments, with a listed value or an integer in the range. An argument the entry does not name is not
  limited. The issuer of a grant is responsible for naming every argument that
  selects the target.
- A call to a tool with limited arguments MUST be refused when it carries an
  argument whose name differs from a limited one only by case (Unicode simple
  case folding), because some tools read both as one argument. Where the tool
  receives the caller's own JSON, a call that repeats a key at any depth MUST
  be refused for the same reason.
- Absent means the grant does not limit tools. An empty or malformed value
  permits nothing: an issuer MUST refuse it and a reader MUST NOT read it as
  "no limit".
- `connector` is the identity the enforcing boundary registered or pinned for
  the tool's server, never one the caller states. It can name a kind of server
  rather than one server. For an entry without `contract`, a boundary MUST
  refuse the call while two servers offer the tool under that connector. A
  boundary that cannot establish the tool, or an argument the grant limits,
  MUST refuse the call.
- A child of a grant with `tools` MUST carry `tools`. Each of its entries MUST
  match a parent entry, MUST carry the same `contract` when the parent entry
  has one, and MUST limit each argument the parent limits to the same values or
  fewer. A child may add a contract or limits.
- An agent may hold several live grants. While one that carries `tools` is
  live, the issuing boundary MUST use it before one that does not, and it MUST
  refuse an agent that has no live grant.
- Every grant in the chain applies. Beside the listed tools, such a grant
  allows only model calls and agent or authority management, and only when its
  `action_verbs` name them.

A verifier that checks the chain confirms that no child widened its parent's
list. It does not confirm which arguments an online call had: the Permit
carries their hash. A site journal carries each request, so there the
arguments are checked again.

A reader that predates this definition rejects the constraint as unknown. That
is the safe result. Issue one only to readers known to support it.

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

Helper slots have a different lifecycle because the existing grant rule counts
all direct grants, including revoked and expired grants. For a parent with a
recorded limit, `remaining_helpers = max_children - recorded direct helpers`.
An allocation retry or restart reuses its existing row and idempotency key.
Revocation or expiry records zero helper movement, leaves the parent's helper
remainder unchanged and sets the inactive child's own remaining helper
authority to zero. It does not return the parent's used slot.

The first conserved-limits branch applies those rules to child allocation,
reattachment, spend and release. The newer local allowance branch additionally
makes an ordinary fresh allowed Permit reserve from the agent's delegated
remainder, including one call when calls are finite. A
denied request takes no reservation. Revalidation of the same Permit uses the
reservation stored on that Permit instead of taking a second reservation.
This distinction matters: a normal Permit on the earlier branch did not yet
use the delegated remainder in this complete way.

That newer branch also has an experimental offline path. It reserves an
already-created helper slice before disconnection. On reconnect it charges
each verified signed allowed report once, using `inspection:` followed by the
report digest as the ledger idempotency key. Retrying reconciliation produces
no additional charge. Revocation and expiry still return only unused amounts;
money and calls already spent remain charged.

## 4. Export and event format

`KEEL_R4_RESERVATION_LEDGER=emit` independently enables ledger recording and
export. With recording off, enforcement alone supplies no signed ledger.
The export document contains `budget_allocation_events` (an array of project
rows) and, when available, `budget_partition_ledger_head` (one object).
A head requires at least one conservation payload and a stored hash on
every row. Multiple roots can share a project sequence.

Helper evidence is emitted only when the allocation can be linked
unambiguously to the `AuthorityGrant` that carries its `max_children` value.
Child allocations use their exact `authority_edge_digest`; a root is matched
by project, agent and budget envelope. Missing or ambiguous linkage leaves the
older money-and-calls shape intact. The verifier then reports helper count as
`not_recorded` rather than treating absence as zero.

### 4.1 Event object

The table describes emitted JSON. Section 6 specifies which fields affect
the verdict. UUIDs are strings. A balance is an object with `usd_micros` and
`calls`, both nonnegative JSON integers, plus optional nonnegative integer
`helpers`. Booleans are not integers. A digest is `sha256:` followed by 64
lowercase hexadecimal digits.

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
| `root_budget` | Original root balance, repeated on every movement |
| `parent_allocation_id`, `parent_agent_id` | Immediate parent's allocation and principal UUIDs, both null at the root |
| `child_allocation_id`, `child_agent_id` | Affected allocation and principal UUIDs, including the root itself on creation |
| `movement` | Balance with one additional string field `kind`, one of `root`, `allocate`, `spend`, `release` |
| `parent_remainder` | Immediate parent's balance after the movement, null at root creation |
| `child_remainder` | Affected allocation's balance after the movement |

A root movement's helper value equals its direct-helper limit. `allocate`
moves exactly one helper slot from the immediate parent while establishing the
child's own direct-helper limit in `child_remainder`. `spend` and `release`
move zero helpers. Older valid records omit `helpers` from every balance.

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
| `freshness_challenge` | Optional verifier-generated string copied from `ledger_freshness_challenge` on the export request |
| `helper_count_complete` | Optional Boolean. True only when every exact v2 partition row carries helper balances and every child authority grant in the project has a linked allocation represented by an `allocate` event in this export |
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

The signer is Keel's Permit-binding Ed25519 key, reached through the same
binding-key helper used by the Permit path. A valid signature proves that this
signer committed to the project (require the head’s `project_id` to match the bundle and rows), first and last sequence, event count, final
hash, signing time, signature profile, issuer key identifier and any optional
freshness or helper-completeness fields in the head.
Together with the row hashes, it authenticates the exact exported history. A
head without a verifier challenge does not prove that the history was newest.

### 5.1 Newest signed head

For point-in-time freshness, a verifier generates a fresh, unpredictable value
and sends it as `ledger_freshness_challenge` when requesting the export. The API
accepts 16–256 Base64url-alphabet characters. The export job preserves the
value. When the export is built, the signer takes the same per-project
transaction advisory lock used by ledger appends, reads the current rows and
adds the value as `freshness_challenge` before signing the head. The rows and
head are exported while that lock is held. The challenge is therefore covered
by `canonical_hash` and the Ed25519 signature.

The verifier receives the challenge through a separate trusted channel: the
value it generated and retained. It compares that value byte-for-byte with the
signed head. Missing or different values reject with
`FRESHNESS_CHALLENGE_MISMATCH`. A match reports `freshness: proven`: this head
was the newest one Keel API could export when it answered that challenge. It
says nothing about events written after that answer.

A verifier can instead supply a trusted lowest acceptable `last_seq`. A valid
signed head at or above the floor reports `freshness: floor_met`; a head below
it rejects with `FRESHNESS_FLOOR_NOT_MET`. The floor proves only that the
export reached that already trusted sequence. With both checks present, both
must pass and the reported value is `proven`.

If the verifier supplies neither input, completeness and conservation still
verify and the claim reports `freshness: not_checked`. It never infers
freshness merely because the head happens to carry someone else's challenge.
Existing heads and exports therefore remain valid without being silently
described as current.

The local allowance reconnect check is narrower. It first verifies a
closed signed site export, then requires the ledger to contain exactly one
matching `spend` for each signed allowed offline report. The spend key is
`inspection:` plus the signed report digest. A valid ledger captured before
the latest debit therefore fails that joined check with
`missing or changed offline debit`; duplicate or unmatched debits fail too.
This proves completeness relative to that closed site export, not that the
head is globally newest.

## 6. Offline verification

Evaluate the bundle body with its trusted manifest. The subject is
`budget_allocation_events` / `signed_conservation_chain`. Return the first
applicable result in the order below. Prefix every reason suffix in this
section with `BUDGET_PARTITION_LEDGER_V2_`. Unless otherwise stated, a
failure has verdict `disproved`.

### 6.1 Select, order and authenticate

1. Retain object rows from the array. With no object head, no row carrying the
   exact v2 conservation version and no requested challenge or floor, emit no
   v2 claim. If a challenge or floor was requested, or other v2 evidence is
   present, an absent object head or no retained rows gives
   `insufficient_evidence` with `HEAD_MISSING`.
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
6. If an expected challenge was supplied, require an exact match with the
   signed `freshness_challenge`; otherwise give
   `FRESHNESS_CHALLENGE_MISMATCH`. An expected challenge or floor with no
   ledger evidence gives `insufficient_evidence` with `HEAD_MISSING`.
7. If a minimum sequence was supplied, require a positive non-boolean integer.
   Invalid input gives `FRESHNESS_FLOOR_INVALID`. A signed `last_seq` below it
   gives `FRESHNESS_FLOOR_NOT_MET`.
8. On a supported replay, report `epistemic_state.freshness` as `proven` for a
   matched challenge, `floor_met` for a satisfied floor without a challenge,
   or `not_checked` when neither check was requested.

Thus removing a middle sibling exposes a gap. Appending a contiguous extra
row to an unchanged signed head gives `HEAD_INVALID`. Reusing a sequence
gives `SEQUENCE_DUPLICATE`. Editing a movement without replacing its signed
commitment gives `SIGNED_HEAD_MISMATCH`. There is no separate sibling list
against which to detect an omission or addition in a newly signed, internally
consistent history.

The verifier sorts rows by `seq` before these checks. Merely changing the JSON
array order does not fail. Changing sequence values so that they duplicate,
skip or conflict with the signed chain fails with `SEQUENCE_DUPLICATE`,
`SEQUENCE_MISSING` or `SIGNED_HEAD_MISMATCH`, as applicable.

### 6.2 Replay the allocations

Start with empty allocation, root-budget and root-spend maps. Use allocation
IDs across the whole document. Compare and add money and calls component by
component. Before replay, inspect every exact v2 conservation row. Helper count
is `recorded` only if the signed head contains `helper_count_complete: true`
and every such row carries nonnegative integer `helpers` in root budget,
movement and child remainder, and in parent remainder whenever a parent
exists. At export time, Keel API sets the signed completeness field true only
after comparing every child authority grant in the project with its exact
authority-linked allocation and an `allocate` event for that allocation.
Otherwise replay money and calls normally and report helper count as
`not_recorded`; never infer a zero helper limit. For each authenticated row in
sequence order apply these rules.

1. Without an object `conservation`, return `EVENT_INVALID` if the transition
   begins with `partition_`, otherwise skip the row. Skip objects with a
   different conservation version. Count each exact v2 object.
2. Require nonempty string root and child allocation IDs, a string child
   agent ID, outer `allocation_id` equal to the child ID, valid root budget
   and child remainder balances, and a movement object with valid money and
   calls.
   Failure gives `EVENT_INVALID`.
3. For `root`, require a null or absent parent allocation ID, child ID equal
   to root ID and a previously unseen allocation ID, else `EVENT_INVALID`.
   Movement and child remainder must both equal the root budget, else
   `ROOT_TOTAL_INVALID`. When helper count is recorded, its root movement and
   child remainder must also equal the root helper limit, else
   `HELPER_BALANCE_INVALID`. Store that budget, zero spend and an active root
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
| `allocate` | Require a fresh child ID and active parent or return `EVENT_INVALID`. If money or calls exceed the parent's remaining balance, return `PARENT_EXHAUSTED`. When helper count is recorded, require movement `helpers` equal to 1, at least one parent helper remaining and the child's helper limit no greater than its parent's limit; otherwise return `HELPER_LIMIT_EXCEEDED` or `HELPER_BALANCE_INVALID`. Subtract money, calls and one parent helper slot. Record the child's own helper limit. |
| `spend` | Require an existing active child with matching parent and child agent or return `EVENT_INVALID`. If money or calls exceed its balance, return `SPEND_EXCEEDED`. Subtract from the child and add to cumulative root spend. Helper movement must be zero and both helper remainders unchanged, or return `HELPER_BALANCE_INVALID`. |
| `release` | Require the same child identity and activity checks as spend. Require money and calls to equal the entire unused child pair or return `RELEASE_INVALID`. Add them to the parent, zero the child and mark it inactive. Helper movement must be zero, the parent's helper remainder must stay unchanged and the inactive child's remaining helper authority must become zero, or return `HELPER_BALANCE_INVALID`. Keep all spend and the parent's used helper slot charged. |

For each root, sum every allocation remainder in that tree, including the
root itself, and add cumulative spend. Inequality with the original pair gives
`ROOT_TOTAL_INVALID`. Without roots or without v2 movements return
`insufficient_evidence` with `EVENTS_MISSING`. Otherwise return `supported`
with `CONSERVED`. A supported claim reports
`epistemic_state.helper_count` as `recorded` or `not_recorded`. When recorded,
`helper_count_summary` is the sum of direct helpers used across allocations
followed by the sum of their local limits, for example `3 of 3 used`.

The reader hashes all fields but replays only the fields above. It does
not parse IDs as UUIDs, require strictly positive movements, cross-check
the outer amount against movement, or independently validate project,
envelope, grant, timestamps on rows or idempotency keys.
Only allocation requires an active parent. No extra descendant check runs
on release. These distinctions matter when reproducing verdicts.

## 7. Compatibility with v1

[Permit Chain v1 §§2.2 and 5.3](permit-chain-v1.md) still govern v1
records. A v1 usage limit alone supplies no aggregate conservation evidence.
Existing v1 records remain valid under their original rules. Keep
[Verifier Claims v0](verifier-claims-v0.md) pack pins, reservation linkage
and `budget.partition_ledger.v1` cap replay unchanged. Evaluate the v2
claim separately when its evidence is present. A supported v2 result
does not grant authority or change any v1 verdict. A v2 export created before
helper balances were emitted still verifies its money and calls, with
`epistemic_state.helper_count: not_recorded`; it never silently gains a helper
count proof.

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

The freshness vectors derive from `keel-verifier` tests at revision `298d017`
and the implementation at `285469d`. They reuse C1's rows and throwaway trust
root. F1 supplies its replacement signed head; F2 uses that same head with a
different retained challenge; F4 uses the original C1 head with no freshness
input.

| Vector | Verification input | Expected result |
|---|---|---|
| [F1](../test-vectors/permit-chain-v2/f1-freshness-proven.json) | Exact challenge carried in the signed replacement head. | supported · `freshness: proven` |
| [F2](../test-vectors/permit-chain-v2/f2-challenge-mismatch.json) | Different expected challenge against F1's signed head. | disproved · `FRESHNESS_CHALLENGE_MISMATCH` |
| [F4](../test-vectors/permit-chain-v2/f4-freshness-not-checked.json) | Original clean head; no challenge or floor requested. | supported · `freshness: not_checked` |

The helper-count vectors derive from the tests-first API revision `ed0a44425`
and verifier revision `0f0aa13`, with verifier behavior implemented at
`45de1d6`. G1 is the real verifier fixture and throwaway public test key. G2
records the actual authority-grant refusal and absence of a fourth allocation
event. G4 applies the two mutations used by the parametrized verifier test.

| Vector | Source and change | Expected result |
|---|---|---|
| [G1](../test-vectors/permit-chain-v2/g1-helper-count-clean.json) | A parent with helper limit 3 records three distinct child allocations. | supported · `helper_count: recorded` · `3 of 3 used` |
| [G2](../test-vectors/permit-chain-v2/g2-fourth-helper-refused.json) | The API retries a fourth, well-formed grant after three direct helpers. | grant refused with `authority_chain.max_children_exceeds_parent`; signed ledger remains at three helper allocations |
| [G4](../test-vectors/permit-chain-v2/g4-helper-tampering.json) | Remove one helper event, or edit the signed helper limit from 3 to 4. | disproved · `SEQUENCE_MISSING` or `SIGNED_HEAD_MISMATCH` |

Two additional scenario vectors document the experimental reconnect join.
They are not standalone `budget.partition_ledger.v2` claim bodies: the named
acceptance test generates its signed ledger, closed site export, trust object
and key manifest at runtime.

| Vector | Source and change | Expected result |
|---|---|---|
| [R1](../test-vectors/permit-chain-v2/r1-stale-ledger-before-debit.json) | Local acceptance test `test_three_helpers_conserve_one_allowance` at `keel-agents` revision `0c551e0`; give `verify_allowance` the genuine signed ledger captured before reconciliation. | joined reconnect verification rejects it with `missing or changed offline debit` |
| [R2](../test-vectors/permit-chain-v2/r2-duplicate-offline-report.json) | The same test and the inspection collector behavior added at `keel-api` revision `f5cf9dcda`; repeat an allocation-backed signed report or reconciliation. | repeated upload is rejected as `duplicate allocation report`; reconciliation retry records zero new debits |

## 9. Reserved for execution context

The optional field `execution_context` is reserved and **not yet normative or
implemented in the Permit format**. It may identify the decision mode
(`Online` or `Offline`), who made the decision, how it was approved and the
signed lease under which it was made. An `Offline` value must be provable
against that lease; a label alone is not evidence.

One local experimental demo carries these optional fields in a signed
inspection lease, not in a Permit:

- `allocation.allocation_id` and `allocation.parent_allocation_id`;
- `allocation.cap_usd_micros` and `allocation.cap_calls`;
- `demo_prices_usd_micros`, mapping a model name to a synthetic price per
  admitted invocation.

In that demo `uses` equals `cap_calls`. A signed allowed report includes
`cost_usd_micros`; reconnect records its local debit exactly once using the
signed report digest. The price is synthetic and demonstrates accounting, not
a purchase, provider invoice or external charge.

This reservation follows the dispatch-proof design boundary. An online
receiver can rely on an API-signed, single-use dispatch proof for exact bytes.
The existing offline site instead preserves the issuer-signed lease, local
decision and receiver evidence and reconciles them after reconnect. It does
not mint an online dispatch proof while disconnected. Any future offline
dispatch signer would need explicit issuer delegation to that enforcer key and
the receiver would still have to validate the decision, scope, digest and
remaining allocation. No such Permit field, delegation or verifier claim is
defined here.

## 10. Limits

- Conservation is enforced only when `KEEL_R4_ALLOCATION_ENFORCE=enforce`.
  Signed allocation evidence is emitted only when
  `KEEL_R4_RESERVATION_LEDGER=emit` is also enabled.
- The proof establishes completeness against the supplied signed head and
  conservation of the recorded money, call and direct-helper balances. A
  matched challenge
  establishes point-in-time freshness only when Keel API answered that
  challenge. It does not establish that the head stayed newest, that every
  execution path recorded an event, or that the person holding Keel's signing
  key behaved honestly.
- `max_children` is a direct-parent rule. The signed helper proof covers only
  helpers represented by linked allocation events. At export, Keel API checks
  every child authority grant in that project for such a representation and
  binds the result in `helper_count_complete`. A missing or ambiguous link, or
  a head that predates this field, reports `helper_count: not_recorded`. This
  still does not prove that no process was created outside Keel's authority
  path or that the holder of the signing key reported honestly.
- Scopes, tools, data classes, domains and hours remain authority-subset rules;
  this claim does not replay them.
- A supported result proves neither delivery nor an external effect. A signed
  decision, reservation or debit is not a receiver receipt.
- The experimental offline allowance and its synthetic price have been shown
  locally in one demo. They do not change the Permit format or establish a
  general offline execution proof.

## 11. Open questions

A public transparency log could provide a later, stronger, independently
witnessed history and rollback signal. This version does not define or require
one. It uses a request challenge for point-in-time freshness, a trusted
sequence floor for lower-bound checking and an application-specific join for
the reconnect check in §5.1.

The reserved `execution_context` also leaves its schema, signer delegation,
receiver receipt binding and any general offline verification claim open.

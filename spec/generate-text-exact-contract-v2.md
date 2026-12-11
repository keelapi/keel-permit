# Generate Text exact contract v2

Generate Text v1 (`keel.action.generate_text.v1`) names a model call exactly
only when the request crosses a certified adapter boundary. Its facts carry a
`certification_id`, and `permit.generate_text_exact_request.v1` requires
`permit.enforced_at_certified_boundary.v1`.

Generate Text v2 (`keel.action.generate_text.v2`) needs no certified adapter.
It has the same title and acronym: AI Permit-to-Generate Text, AI-PTGT.

## Where the exact request is bound

A model call's request body is not final when its Permit is issued. After
issuance the gateway clamps the body to the Permit's signed limits (for
example the output-token cap), sets the streaming flag and adds provider
options. A digest taken at issuance would name a request that is never sent.

So v2 splits the binding in two:

- **At issuance**, the authorization facts
  (`schemas/generate-text-exact-facts-v2.schema.json`) bind what is already
  final: `provider` and `model` (the target) and the managed `adapter_id` /
  `adapter_version` that shapes the request. They carry no request digest and
  no `certification_id`.
- **At the pre-dispatch seal**, the gateway hashes the final provider-bound
  request body and signs that hash onto the Permit decision as
  `final_request_hash`, before the provider is called. The gateway checks the
  hash again immediately before sending.

The fact profile `keel.facts.generate_text_exact.v2` declares this with
`material_request_source: sealed_final_request_hash` and an empty
`material_request_fact_paths`. Fact profile registry v23 adds that optional
field. A profile that omits it keeps the v22 meaning: the exact request is
in its listed request facts, and it must list at least one.

## Verification

For a profile whose `material_request_source` is `sealed_final_request_hash`,
`permit.material_request.v1`:

- is **supported** when the signed decision carries a `final_request_hash`
  (64 lowercase hex) and every supplied dispatch digest (bounded-use
  transitions, provider receipts) equals `sha256:` + that hash;
- is **disproved** when a supplied dispatch digest differs from it;
- is **insufficient_evidence** when the decision carries no
  `final_request_hash`, which is the case for a Permit that was never
  dispatched.

`permit.type.v1` and `permit.exact_target.v1` are unchanged.
`permit.generate_text_exact_request.v1` still names only v1.

## Fallback

A gateway may fall back to another provider or model after an error. The v2
target (provider and model) is fixed at issuance, so a fallback to a
different target needs its own Permit. A v2 Permit must not dispatch to a
target its facts do not name.

## Artifacts

Selector v26 is v25 with the Generate Text v1 selector replaced in place by
v2. Fact profiles v23 keep every v22 profile and add the v2 profile.
Presentation registry v28 keeps every v27 profile and adds
`permit_to_generate_text.r3`, scoped to selector v26.
`tools/build_generate_text_v2_registries.py` rebuilds them, and
`tools/check_generate_text_v2_contract.py` checks them.

What a v2 Permit does not establish: provider success, the content's truth or
quality, and a certified adapter boundary (`certified_adapter_boundary`).

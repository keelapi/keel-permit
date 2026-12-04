# Live-capable exact contracts v2

The v1 exact contracts of the Goal 3A, Wave 5 and family programs were
certified only against provider sandboxes, developer-test portals and
dedicated demo accounts. Each pins that environment, so a v1 Permit can only
describe a sandbox call.

The v2 contracts follow `keel.facts.refund_exact.v2`: the provider environment
is a recorded fact. Per action, v2:

- admits `provider_live` beside the v1 sandbox value of `provider_environment`;
- records the demo-target flags (`target_is_dedicated_demo`,
  `record_is_synthetic`, `recipient_is_dedicated_demo`, ...) and
  `stripe_livemode` as booleans, tied to the environment by `if`/`then`/`else`
  in the schema: a live fact set must carry the non-demo value, a sandbox fact
  set keeps every v1 value;
- does the same for two string pins: a live notice carries an ISO 3166
  `jurisdiction` (sandbox keeps `DEMO-NOT-A-REAL-JURISDICTION`), and a live
  HubSpot portal reports `provider_account_type` `STANDARD` (sandbox keeps
  `DEVELOPER_TEST`); demo `criteria_pack_id` / `terms_template_id` become
  bounded identifiers;
- keeps the v1 field set, so a gateway changes only version, profile id and,
  when live, the environment, flags and the pins above;
- drops "test mode / demo only" from the meaning and adds
  `provider_environment_beyond_the_gateway_attestation` to what the Permit
  does not establish. Keel records what the gateway's signed preflight
  reported; it does not observe the provider account itself.

Artifacts: `schemas/<family>-exact-facts-v2.schema.json` (11 families),
selector v25 (in-scope v1 selectors replaced in place), fact profiles v22,
consequence registry v14, presentation registry v27 (scoped to selector v25),
review document templates v4. `tools/build_live_environment_registries.py`
rebuilds them; `tools/check_live_environment_contracts.py` checks them.

Not in v2: healthcare, benefits, physical actuation and paper trading, and the
actions bound to Keel-built demo connectors with no live provider (`demo-ads`,
`demo-cms`, `demo-lms`, `demo-data-market`, `demo-repository`, `x402-test`,
`mpp-test`, `test-storefront`).

No v2 action has been exercised against a live provider by Keel's
certification harness.

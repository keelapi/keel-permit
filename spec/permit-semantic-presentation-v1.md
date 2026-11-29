# Trusted Permit Semantics and Presentation v1

This document separates three concepts:

1. a trusted semantic identity established from server-owned provenance;
2. customer presentation derived from that identity; and
3. evidence-section emphasis over already-computed verifier facts.

Only the first can enter signed Permit material. Neither presentation nor
evidence emphasis is an authorization or verdict input.

## 1. Canonical artifacts

- [`semantic_registry/v1.json`](../semantic_registry/v1.json) is the
  security-sensitive semantic selector registry.
- [`presentation_registry/v1.json`](../presentation_registry/v1.json) is the
  title, definition, leading-field, evidence-emphasis, fallback, and static
  release-posture registry.
- [`permit-semantic-binding-v1.schema.json`](../schemas/permit-semantic-binding-v1.schema.json)
  defines the signed semantic projection for new Permits.

Generated consumers MUST pin and verify the canonical artifact bytes or their
lowercase `sha256:` content digest. Consumer copies are not independently
editable registries.

## 2. Trusted selection

The selector receives only server-established normalized facts:

- trusted source kind;
- chain role;
- exact action and operation where required;
- governed surface;
- available evidence capabilities; and
- Permit product.

An entry matches only when all stated requirements match and the Permit product
is not excluded. Exactly one match produces a trusted `semantic_id`. Zero
matches uses a fallback. Multiple matches are a registry defect and fail closed
without a specific identity.

Caller action text, tool names, connector labels, Declared purpose, broad
read/write classification, and renamable slugs never establish trusted source
provenance.

## 3. Signed semantic binding

New specific Permits carry:

- semantic identifier;
- selector registry version and digest;
- selected entry digest;
- trusted source kind;
- chain role;
- governed surface;
- exact action/operation when applicable; and
- derivation time.

The optional pinned presentation-profile identifier is explicitly
non-authorizing. Customer title text is derived output and is not signed
authorization truth.

## 4. Presentation non-interference

The presentation registry may:

- choose a customer title and one-line record definition;
- choose leading fields from the closed normalized field set;
- order or emphasize allowlisted evidence sections; and
- state facts the record does not establish.

It MUST NOT:

- determine Policy outcome or executable authority;
- create or select a verifier claim;
- change cryptographic validation, JSON verdicts, or process exit status;
- treat a customer value as a trusted label or field path; or
- imply consent, identity, authority to represent, legality, completion,
  provider success, truth, quality, settlement, or comprehensive recording not
  established by evidence.

### Presentation identity (acronyms)

From presentation registry v22 a profile may carry an `acronym`, a short
public alias for its customer title. Acronyms are explicit registry data:

- consumers MUST read the acronym from the pinned registry and MUST NOT derive
  one from a title or action name;
- an acronym is non-authorizing and, like the title, MUST NOT change Policy,
  claims, or verdicts;
- acronyms are unique within a registry version; a title shared by compatible
  semantic aliases carries its acronym on exactly one profile.

v22 gave three profiles an acronym in the `AI-PT` form. v24 gives every
canonical `AI Permit-to-…` title an acronym in that form: `AI-PT` followed by
the initial of each word after `Permit-to` (`AI Permit-to-Grant-Group-Access`
is `AI-PTGGA`). When two titles would share initials, the registry names which
one uses the first two letters of its verb instead (`AI-PTREP` for
`AI Permit-to-Reconcile-Payment`, next to `AI-PTRP` for
`AI Permit-to-Refund-Payment`). Titles outside the `AI Permit-to-` pattern carry
no acronym.

v23 applied the same rule with an `AI-P2` prefix and is superseded by v24.
`AI-PT` follows the established Permit-to-Work (PTW) convention, does not read
Permit-to-Pay as "P2P", and keeps the three acronyms v22 published. v23 stays
published and byte-identical.

v25 keeps every v24 profile and adds the three synthetic Aidbox healthcare semantics of semantic registry v23, which v24 did not title:
- `AI Permit-to-Update-Patient-Mailing-Address` (`AI-PTUPMA`);
- `AI Permit-to-Reschedule-Appointment` (`AI-PTRA`);
- `AI Permit-to-Release-Records` (`AI-PTRR`).

Its `semantic_registry_version` is v23. v24 stays published and byte-identical.

v26 keeps every v25 profile in content and order and adds what registry-driven rendering needs:
- every profile and fallback carries an `acronym`, matching `^AI-P(T[A-Z]{1,6}|-[A-Z]{2,4})?$`. Non Permit-to titles use the `AI-P-` form (`AI-P-RS` realtime session, `AI-P-SIP`), and the fallbacks use `AI-P`. A profile that aliases an owner's title (`TITLE_ALIAS_ALLOWLIST`) shares that owner's acronym; no other profiles may share one;
- every profile and fallback carries `change_fields`: explicit stages (`observed_before`, `authorized`, `expected_after`, `observed_after`, `provider_attested_after`) naming the profile's own fact pointers. An empty list means no specified change mapping. Predicted values are `expected_after`, never observed;
- one new profile, `sip.r1` (`AI Permit — SIP`, `AI-P-SIP`). The signed selector registry has no SIP entry, so a historical unclassified record cannot acquire a SIP title from unsigned metadata.

Its `semantic_registry_version` stays v23. v25 stays published and byte-identical; consumers SHOULD pin v26.

## 5. Historical and fallback behavior

Reports pin the presentation artifact version and digest used for rendering.
Old artifacts remain resolvable for reproducibility. When historical
presentation material is unavailable, render:

> AI Permit — specific title unavailable for this record

Do not silently apply the latest title. A legacy Permit without a trusted
semantic binding remains `AI Permit`. A caller-controlled or otherwise
untrusted action request renders `Unclassified action request` when the product
needs to distinguish insufficient identity from a known generic Permit.

`cost_permit` is excluded from selector admission and retains its existing
public vocabulary.

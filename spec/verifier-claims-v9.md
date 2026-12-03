# Verifier Claims v9

`verifier-claims.v9` adds `permit.idp_approval.v1` to the immutable v8 claim
registry. The canonical artifact is [`claim_registry/v9.json`](../claim_registry/v9.json).
It is byte-identical to the registry keel-verifier has shipped since 3.38.0.

The claim covers identity-provider approval statements that Keel signs into a
Permit decision's `body.scope_evidence`, one statement per approver. Their
signed fields and the checks a verifier runs on them are specified by the
producer in keel-verifier's
[evidence contract](https://github.com/keelapi/keel-verifier/blob/main/docs/evidence-contract-v1.md#approval-statement).
This registry fixes only the claim's name, its assertion, the evidence it
requires, its explicit limits, and the stable verdict enum.

## What a supported verdict means

Keel signed an approval record bound to the Permit decision and the review
transaction, and the recorded approvals meet the requirement signed into the
decision. Each statement must match the signed decision's tenant, Permit,
decision hash, reviewed-document digest and review transaction digest.

## What it does not establish

- An independent verification of the identity provider's token, or that the
  approver personally clicked Approve. The statement is Keel's signed record of
  its own check; a verifier does not re-run the sign-in.
- Person-level uniqueness. Distinct approver accounts are not proof of
  distinct people.

The claim also does not extend to execution, provider completion, settlement,
or any external effect of the approved action.

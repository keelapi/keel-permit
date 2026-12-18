import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_partition_artifact_locations():
    for path in ("claim_registry/v10.json", "schemas/permit-decision-context-v1.schema.json",
                 "schemas/permit-decision-context-v2.schema.json"):
        assert json.loads((ROOT / path).read_text())["$id"].endswith("/" + path)
    assert "project_id" in (ROOT / "spec/permit-chain-v2.md").read_text().split("## 5.")[1].split("## 6.")[0]


def test_signed_fixture_builder_warnings():
    for name in ("build_scope_faithfulness_fixtures.py", "build_scope_faithfulness_verifier_fixtures.py",
                 "build_step4_permit_claim_fixtures.mjs"):
        assert "Do not rerun" in (ROOT / "scripts" / name).read_text().splitlines()[1]


if __name__ == "__main__":
    test_partition_artifact_locations()
    test_signed_fixture_builder_warnings()
    print("partition contract checks passed")

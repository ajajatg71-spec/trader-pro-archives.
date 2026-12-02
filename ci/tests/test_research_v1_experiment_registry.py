import sqlite3
import pytest
from research_v1.validation.experiment_registry import ResearchExperimentRegistry

def test_trial_ledger_counts_candidates_and_hashes_parameters(tmp_path):
    registry=ResearchExperimentRegistry(tmp_path/"research.sqlite")
    first=registry.register_trial(family_id="momentum-v1",strategy="momentum",parameters={"lookback":60},dataset_fingerprint="sha256:development-data-001",validation_score=1.2)
    second=registry.register_trial(family_id="momentum-v1",strategy="momentum",parameters={"lookback":90},dataset_fingerprint="sha256:development-data-001",validation_score=1.4)
    assert first["parameter_hash"] != second["parameter_hash"]
    assert second["family_trial_count"] == 2
    assert registry.family_report("momentum-v1")["trial_count"] == 2

def test_final_holdout_can_be_claimed_only_once_per_family(tmp_path):
    registry=ResearchExperimentRegistry(tmp_path/"research.sqlite")
    registry.register_trial(family_id="momentum-v1",strategy="momentum",parameters={"lookback":60},dataset_fingerprint="sha256:development-data-001",validation_score=1.2)
    with pytest.raises(ValueError,match="already used"):
        registry.claim_final_holdout(family_id="momentum-v1",holdout_fingerprint="sha256:development-data-001")
    claim=registry.claim_final_holdout(family_id="momentum-v1",holdout_fingerprint="sha256:untouched-holdout")
    with pytest.raises(ValueError,match="frozen"):
        registry.register_trial(family_id="momentum-v1",strategy="momentum",parameters={"lookback":120},dataset_fingerprint="sha256:development-data-001")
    with pytest.raises(sqlite3.IntegrityError):
        registry.claim_final_holdout(family_id="momentum-v1",holdout_fingerprint="sha256:other-holdout")
    result=registry.record_final_holdout_result(claim_id=claim,metrics={"net_return_pct":4.2,"max_drawdown_pct":-8.1})
    assert result["immutable"] is True
    with pytest.raises(sqlite3.IntegrityError):
        registry.record_final_holdout_result(claim_id=claim,metrics={"net_return_pct":99})
    report=registry.family_report("momentum-v1")
    assert report["final_holdout_recorded"] is True
    assert report["automatic_activation"] is False


def test_final_holdout_fingerprint_is_reserved_across_all_research_families(tmp_path):
    registry=ResearchExperimentRegistry(tmp_path/"research.sqlite")
    registry.register_trial(family_id="family-a",strategy="momentum",parameters={"lookback":60},
                            dataset_fingerprint="sha256:development-dataset-a")
    registry.register_trial(family_id="family-b",strategy="mean_reversion",parameters={"lookback":30},
                            dataset_fingerprint="sha256:development-dataset-b")
    with pytest.raises(ValueError,match="used by development data"):
        registry.claim_final_holdout(family_id="family-b",holdout_fingerprint="sha256:development-dataset-a")

    registry.claim_final_holdout(family_id="family-a",holdout_fingerprint="sha256:sealed-holdout-dataset")
    with pytest.raises(ValueError,match="reserved as a final holdout"):
        registry.register_trial(family_id="family-b",strategy="mean_reversion",parameters={"lookback":45},
                                dataset_fingerprint="sha256:sealed-holdout-dataset")


def test_same_final_holdout_fingerprint_cannot_be_claimed_by_another_family(tmp_path):
    registry=ResearchExperimentRegistry(tmp_path/"research.sqlite")
    registry.register_trial(family_id="family-a",strategy="momentum",parameters={"lookback":60},
                            dataset_fingerprint="sha256:development-a")
    registry.register_trial(family_id="family-b",strategy="momentum",parameters={"lookback":90},
                            dataset_fingerprint="sha256:development-b")
    registry.claim_final_holdout(family_id="family-a",holdout_fingerprint="sha256:unique-final-holdout")
    with pytest.raises(ValueError,match="already been claimed"):
        registry.claim_final_holdout(family_id="family-b",holdout_fingerprint="sha256:unique-final-holdout")

def test_trial_ledger_is_append_only_and_rejects_nonfinite_score(tmp_path):
    path=tmp_path/"research.sqlite"
    registry=ResearchExperimentRegistry(path)
    trial=registry.register_trial(family_id="f1",strategy="dual_momentum",parameters={"lookback":80},dataset_fingerprint="sha256:development-data-002")
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM research_trials WHERE trial_id=?",(trial["trial_id"],))
    with pytest.raises(ValueError):
        registry.register_trial(family_id="f1",strategy="dual_momentum",parameters={},dataset_fingerprint="sha256:development-data-002",validation_score=float("nan"))

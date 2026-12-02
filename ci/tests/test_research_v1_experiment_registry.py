import sqlite3

import pytest

from research_v1.validation.experiment_registry import ResearchExperimentRegistry


def test_trial_ledger_counts_candidates_and_hashes_parameters(tmp_path):
    registry = ResearchExperimentRegistry(tmp_path / "research.sqlite")
    first = registry.register_trial(family_id="momentum-v1", strategy="momentum",
        parameters={"lookback": 60}, dataset_fingerprint="sha256:development-data-001", validation_score=1.2)
    second = registry.register_trial(family_id="momentum-v1", strategy="momentum",
        parameters={"lookback": 90}, dataset_fingerprint="sha256:development-data-001", validation_score=1.4)
    assert first["parameter_hash"] != second["parameter_hash"]
    assert second["family_trial_count"] == 2
    assert registry.family_report("momentum-v1")["trial_count"] == 2


def test_final_holdout_can_be_claimed_only_once_per_family(tmp_path):
    registry = ResearchExperimentRegistry(tmp_path / "research.sqlite")
    registry.register_trial(family_id="momentum-v1", strategy="momentum",
        parameters={"lookback": 60}, dataset_fingerprint="sha256:development-data-001", validation_score=1.2)
    with pytest.raises(ValueError, match="already used"):
        registry.claim_final_holdout(family_id="momentum-v1", holdout_fingerprint="sha256:development-data-001")
    claim = registry.claim_final_holdout(family_id="momentum-v1", holdout_fingerprint="sha256:untouched-holdout")
    with pytest.raises(ValueError, match="frozen"):
        registry.register_trial(family_id="momentum-v1", strategy="momentum",
            parameters={"lookback": 120}, dataset_fingerprint="sha256:development-data-001")
    with pytest.raises(sqlite3.IntegrityError):
        registry.claim_final_holdout(family_id="momentum-v1", holdout_fingerprint="sha256:other-holdout")
    assert registry.family_report("momentum-v1")["final_holdout_claimed"] is True
    result = registry.record_final_holdout_result(claim_id=claim, metrics={"net_return_pct": 4.2, "max_drawdown_pct": -8.1})
    assert result["immutable"] is True
    with pytest.raises(sqlite3.IntegrityError):
        registry.record_final_holdout_result(claim_id=claim, metrics={"net_return_pct": 99})
    report = registry.family_report("momentum-v1")
    assert report["final_holdout_recorded"] is True
    assert report["automatic_activation"] is False


def test_trial_ledger_is_append_only_and_rejects_nonfinite_score(tmp_path):
    path = tmp_path / "research.sqlite"
    registry = ResearchExperimentRegistry(path)
    trial = registry.register_trial(family_id="f1", strategy="dual_momentum",
        parameters={"lookback": 80}, dataset_fingerprint="sha256:development-data-002")
    with sqlite3.connect(path) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("DELETE FROM research_trials WHERE trial_id=?", (trial["trial_id"],))
    with pytest.raises(ValueError):
        registry.register_trial(family_id="f1", strategy="dual_momentum", parameters={},
            dataset_fingerprint="sha256:development-data-002", validation_score=float("nan"))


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


def test_multiple_testing_adjustments_match_holm_and_benjamini_hochberg_reference_values():
    from research_v1.validation.experiment_registry import adjust_pvalues

    raw = [0.01, 0.04, 0.03]
    assert adjust_pvalues(raw, method="holm") == pytest.approx([0.03, 0.06, 0.06])
    assert adjust_pvalues(raw, method="benjamini-hochberg") == pytest.approx([0.03, 0.04, 0.04])
    # The returned arrays preserve input order, including tied values.
    assert adjust_pvalues([0.02, 0.02, 0.8], method="holm") == pytest.approx([0.06, 0.06, 0.8])
    assert adjust_pvalues([], method="holm") == []
    # Missing trial p-values count in the family denominator, conservatively as p=1.
    assert adjust_pvalues([0.01, 0.04], method="holm", family_size=3) == pytest.approx([0.03, 0.08])
    assert adjust_pvalues([0.01, 0.04], method="benjamini-hochberg", family_size=3) == pytest.approx([0.03, 0.06])
    with pytest.raises(ValueError, match="family_size"):
        adjust_pvalues([0.01], method="holm", family_size=0)


def test_registry_records_pvalues_and_reports_family_wide_adjusted_results(tmp_path):
    registry = ResearchExperimentRegistry(tmp_path / "research.sqlite")
    trials = []
    for lookback, p_value in ((20, 0.01), (40, 0.04), (60, 0.03)):
        trials.append(registry.register_trial(
            family_id="momentum-family", strategy="momentum",
            parameters={"lookback": lookback},
            dataset_fingerprint="sha256:development-dataset-001",
            validation_p_value=p_value,
        ))

    report = registry.family_report("momentum-family")
    stats = report["multiple_testing"]
    assert stats["registered_p_value_count"] == 3
    assert stats["family_trial_count"] == 3
    assert stats["unregistered_p_value_count"] == 0
    assert stats["correction_family_size"] == 3
    assert stats["methods"] == ["holm", "benjamini-hochberg"]
    assert stats["warning"]
    adjusted = stats["adjusted_p_values"]
    assert adjusted[trials[0]["trial_id"]]["raw_p_value"] == pytest.approx(0.01)
    assert adjusted[trials[0]["trial_id"]]["holm_adjusted_p_value"] == pytest.approx(0.03)
    assert adjusted[trials[0]["trial_id"]]["benjamini_hochberg_q_value"] == pytest.approx(0.03)
    assert adjusted[trials[1]["trial_id"]]["holm_adjusted_p_value"] == pytest.approx(0.06)
    assert adjusted[trials[2]["trial_id"]]["benjamini_hochberg_q_value"] == pytest.approx(0.04)
    assert adjusted[trials[0]["trial_id"]]["holm_significant_0_05"] is True
    assert adjusted[trials[1]["trial_id"]]["holm_significant_0_05"] is False


def test_registry_rejects_invalid_p_values_and_keeps_missing_values_out_of_corrections(tmp_path):
    registry = ResearchExperimentRegistry(tmp_path / "research.sqlite")
    for invalid in (True, float("nan"), float("inf"), -0.01, 1.01, "0.01"):
        with pytest.raises(ValueError, match="validation_p_value"):
            registry.register_trial(
                family_id="family", strategy="momentum", parameters={"x": 1},
                dataset_fingerprint="sha256:development-data-001", validation_p_value=invalid,
            )
    registered = registry.register_trial(
        family_id="family", strategy="momentum", parameters={"x": 2},
        dataset_fingerprint="sha256:development-data-001",
    )
    report = registry.family_report("family")
    assert report["trial_count"] == 1
    assert report["multiple_testing"]["registered_p_value_count"] == 0
    assert report["multiple_testing"]["unregistered_p_value_count"] == 1
    assert report["multiple_testing"]["correction_family_size"] == 1
    assert report["multiple_testing"]["adjusted_p_values"] == {}
    assert registered["validation_p_value"] is None


def test_existing_registry_schema_is_migrated_without_rewriting_history(tmp_path):
    path = tmp_path / "legacy-research.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE research_trials (
            trial_id TEXT PRIMARY KEY, family_id TEXT NOT NULL, strategy TEXT NOT NULL,
            parameter_hash TEXT NOT NULL, dataset_fingerprint TEXT NOT NULL,
            validation_score REAL, created_at TEXT NOT NULL, record_hash TEXT NOT NULL
        )""")
        db.execute("""INSERT INTO research_trials VALUES
            ('legacy-id', 'legacy-family', 'momentum', 'legacy-parameter-hash',
             'sha256:legacy-development-data', 1.25, '2026-01-01T00:00:00+00:00', 'legacy-record-hash')""")

    registry = ResearchExperimentRegistry(path)
    with sqlite3.connect(path) as db:
        columns = {row[1] for row in db.execute("PRAGMA table_info(research_trials)")}
        original = db.execute("SELECT trial_id, record_hash FROM research_trials").fetchone()
    assert "validation_p_value" in columns
    assert original == ("legacy-id", "legacy-record-hash")

    new_trial = registry.register_trial(
        family_id="legacy-family", strategy="momentum", parameters={"lookback": 80},
        dataset_fingerprint="sha256:new-development-dataset", validation_p_value=0.025,
    )
    assert new_trial["validation_p_value"] == pytest.approx(0.025)
    report = registry.family_report("legacy-family")
    assert report["trial_count"] == 2
    assert report["multiple_testing"]["registered_p_value_count"] == 1

import os
import sqlite3
import stat

import pytest

from research_v1.validation.experiment_registry import ResearchExperimentRegistry
from research_v1.validation.sealed_holdout import SealedHoldoutVault


def _registry(tmp_path):
    registry = ResearchExperimentRegistry(tmp_path / "research.sqlite")
    registry.register_trial(
        family_id="momentum-vault", strategy="momentum", parameters={"lookback": 60},
        dataset_fingerprint="sha256:development-dataset-001",
    )
    return registry


def test_holdout_is_sealed_from_exact_bytes_and_evaluated_once(tmp_path):
    registry = _registry(tmp_path)
    source = tmp_path / "final-holdout.bin"
    payload = b"timestamp,symbol,close\\n2026-01-01,AAA,100.0\\n2026-01-02,AAA,101.0\\n"
    source.write_bytes(payload)
    vault = SealedHoldoutVault(tmp_path / "private-vault", registry)

    sealed = vault.seal_dataset(source, family_id="momentum-vault")
    assert sealed["fingerprint"].startswith("sha256:")
    assert sealed["byte_size"] == len(payload)
    assert sealed["raw_dataset_returned"] is False
    assert sealed["source_retired"] is True
    assert sealed["evaluation_ready"] is True
    assert not source.exists()
    assert "path" not in sealed and "raw" not in sealed

    root = tmp_path / "private-vault"
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    objects = list(root.glob("*.sealed"))
    assert len(objects) == 1
    assert stat.S_IMODE(objects[0].stat().st_mode) == stat.S_IRUSR

    called = []
    result = vault.evaluate_once(
        family_id="momentum-vault", fingerprint=sealed["fingerprint"],
        evaluator=lambda raw: (called.append(raw) or {"net_return_pct": 1.0, "cvar95_pct": 0.4}),
    )
    assert called == [payload]
    assert result["status"] == "SUCCEEDED"
    assert result["immutable"] is True
    assert result["automatic_activation"] is False
    assert set(result["metrics"]) == {"net_return_pct", "cvar95_pct"}
    report = vault.report("momentum-vault")
    assert report["result_recorded"] is True
    assert report["status"] == "SUCCEEDED"
    with pytest.raises(sqlite3.IntegrityError):
        vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                            evaluator=lambda raw: {"net_return_pct": 999.0})


def test_holdout_fingerprint_is_reserved_from_other_development_trials(tmp_path):
    registry = _registry(tmp_path)
    source = tmp_path / "holdout.bin"
    source.write_bytes(b"unique sealed holdout bytes")
    vault = SealedHoldoutVault(tmp_path / "vault", registry)
    sealed = vault.seal_dataset(source, family_id="momentum-vault")
    with pytest.raises(ValueError, match="reserved as a final holdout"):
        registry.register_trial(family_id="other-family", strategy="mean_reversion",
            parameters={"window": 20}, dataset_fingerprint=sealed["fingerprint"])


def test_tampered_holdout_fails_integrity_check_and_consumes_one_shot_claim(tmp_path):
    registry = _registry(tmp_path)
    source = tmp_path / "holdout.bin"
    source.write_bytes(b"immutable bytes for checksum verification")
    vault = SealedHoldoutVault(tmp_path / "vault", registry)
    sealed = vault.seal_dataset(source, family_id="momentum-vault")
    target = next((tmp_path / "vault").glob("*.sealed"))
    os.chmod(target, stat.S_IWUSR | stat.S_IRUSR)
    target.write_bytes(b"modified bytes")

    called = []
    with pytest.raises(ValueError, match="HOLDOUT_EVALUATION_FAILED"):
        vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                            evaluator=lambda raw: (called.append(raw) or {"net_return_pct": 1.0}))
    assert called == []
    assert vault.report("momentum-vault")["status"] == "FAILED"
    with pytest.raises(sqlite3.IntegrityError):
        vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                            evaluator=lambda raw: {"net_return_pct": 1.0})


def test_holdout_evaluator_cannot_return_raw_dataset_fields(tmp_path):
    registry = _registry(tmp_path)
    source = tmp_path / "holdout.bin"
    source.write_bytes(b"final sample bytes")
    vault = SealedHoldoutVault(tmp_path / "vault", registry)
    sealed = vault.seal_dataset(source, family_id="momentum-vault")
    with pytest.raises(ValueError, match="HOLDOUT_EVALUATION_FAILED"):
        vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                            evaluator=lambda raw: {"net_return_pct": 1.0, "bars": raw.decode()})
    assert vault.report("momentum-vault")["status"] == "FAILED"


def test_holdout_refuses_evaluation_if_staging_plaintext_reappears(tmp_path):
    registry = _registry(tmp_path)
    source = tmp_path / "holdout.bin"
    source.write_bytes(b"unique holdout bytes")
    vault = SealedHoldoutVault(tmp_path / "vault", registry)
    sealed = vault.seal_dataset(source, family_id="momentum-vault")
    source.write_bytes(b"reintroduced plaintext copy")
    with pytest.raises(ValueError, match="plaintext source has reappeared"):
        vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                            evaluator=lambda raw: {"net_return_pct": 1.0})
    assert vault.report("momentum-vault")["attempted"] is False
    source.unlink()
    result = vault.evaluate_once(family_id="momentum-vault", fingerprint=sealed["fingerprint"],
                                 evaluator=lambda raw: {"net_return_pct": 1.0})
    assert result["status"] == "SUCCEEDED"

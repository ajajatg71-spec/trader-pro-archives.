"""Append-only research trial and one-shot final-holdout audit registry.

This ledger records experiment history; it is not an access-control boundary for
market data. The application must separately keep the final holdout inaccessible.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def _sha(value) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def adjust_pvalues(p_values, *, method: str, family_size: int | None = None) -> list[float]:
    """Return family-wise Holm or Benjamini-Hochberg adjusted p-values.

    Results preserve the input order. The caller must supply valid p-values from
    a pre-specified statistical test; this function does not manufacture them.
    """
    if not isinstance(p_values, (list, tuple)):
        raise ValueError("p_values must be a list or tuple")
    values = []
    for value in p_values:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)) or not 0 <= value <= 1:
            raise ValueError("p_values must contain finite values in [0, 1]")
        values.append(float(value))
    if method not in {"holm", "benjamini-hochberg"}:
        raise ValueError("method must be holm or benjamini-hochberg")
    count = len(values)
    if family_size is None:
        family_size = count
    if isinstance(family_size, bool) or not isinstance(family_size, int) or family_size < count:
        raise ValueError("family_size must be an integer greater than or equal to the registered p-value count")
    if not count:
        return []
    ordered = sorted(enumerate(values), key=lambda row: (row[1], row[0]))
    adjusted = [0.0] * count
    if method == "holm":
        running = 0.0
        for rank, (index, value) in enumerate(ordered, start=1):
            running = max(running, (family_size - rank + 1) * value)
            adjusted[index] = min(1.0, running)
    else:
        running = 1.0
        for rank in range(count, 0, -1):
            index, value = ordered[rank - 1]
            running = min(running, value * family_size / rank)
            adjusted[index] = min(1.0, running)
    return adjusted


class ResearchExperimentRegistry:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._initialize()

    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=10, isolation_level="IMMEDIATE")
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=10000")
        return connection

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_trials (
                    trial_id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL,
                    strategy TEXT NOT NULL,
                    parameter_hash TEXT NOT NULL,
                    dataset_fingerprint TEXT NOT NULL,
                    validation_score REAL,
                    validation_p_value REAL,
                    created_at TEXT NOT NULL,
                    record_hash TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_research_trials_family ON research_trials(family_id);
                CREATE TABLE IF NOT EXISTS final_holdout_claims (
                    claim_id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL UNIQUE,
                    holdout_fingerprint TEXT NOT NULL,
                    claimed_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS ux_final_holdout_claims_fingerprint
                    ON final_holdout_claims(holdout_fingerprint);
                CREATE TRIGGER IF NOT EXISTS research_trials_no_holdout_reuse
                BEFORE INSERT ON research_trials
                WHEN EXISTS (SELECT 1 FROM final_holdout_claims WHERE holdout_fingerprint = NEW.dataset_fingerprint)
                BEGIN SELECT RAISE(ABORT, 'dataset fingerprint is reserved as final holdout'); END;
                CREATE TRIGGER IF NOT EXISTS final_holdout_no_development_reuse
                BEFORE INSERT ON final_holdout_claims
                WHEN EXISTS (SELECT 1 FROM research_trials WHERE dataset_fingerprint = NEW.holdout_fingerprint)
                BEGIN SELECT RAISE(ABORT, 'holdout fingerprint was used by development'); END;
                CREATE TABLE IF NOT EXISTS final_holdout_results (
                    claim_id TEXT PRIMARY KEY REFERENCES final_holdout_claims(claim_id),
                    result_json TEXT NOT NULL,
                    result_hash TEXT NOT NULL,
                    recorded_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS research_trials_no_update
                BEFORE UPDATE ON research_trials BEGIN SELECT RAISE(ABORT, 'research trial ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS research_trials_no_delete
                BEFORE DELETE ON research_trials BEGIN SELECT RAISE(ABORT, 'research trial ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_claims_no_update
                BEFORE UPDATE ON final_holdout_claims BEGIN SELECT RAISE(ABORT, 'holdout claims are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_claims_no_delete
                BEFORE DELETE ON final_holdout_claims BEGIN SELECT RAISE(ABORT, 'holdout claims are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_update
                BEFORE UPDATE ON final_holdout_results BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_delete
                BEFORE DELETE ON final_holdout_results BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
            """)
            columns = {row["name"] for row in db.execute("PRAGMA table_info(research_trials)")}
            if "validation_p_value" not in columns:
                db.execute("ALTER TABLE research_trials ADD COLUMN validation_p_value REAL")

    def register_trial(self, *, family_id: str, strategy: str, parameters: dict,
                       dataset_fingerprint: str, validation_score: float | None = None,
                       validation_p_value: float | None = None,
                       trial_id: str | None = None) -> dict:
        if not isinstance(family_id, str) or not family_id.strip():
            raise ValueError("family_id is required")
        if not isinstance(strategy, str) or not strategy.strip():
            raise ValueError("strategy is required")
        if not isinstance(parameters, dict):
            raise ValueError("parameters must be an object")
        if not isinstance(dataset_fingerprint, str) or len(dataset_fingerprint.strip()) < 16:
            raise ValueError("dataset_fingerprint must be a non-empty stable fingerprint")
        if validation_score is not None and (isinstance(validation_score, bool) or not isinstance(validation_score, (int, float)) or not math.isfinite(float(validation_score))):
            raise ValueError("validation_score must be finite numeric or null")
        if validation_p_value is not None and (isinstance(validation_p_value, bool) or not isinstance(validation_p_value, (int, float)) or not math.isfinite(float(validation_p_value)) or not 0 <= validation_p_value <= 1):
            raise ValueError("validation_p_value must be finite numeric in [0, 1] or null")
        trial_id = trial_id or str(uuid.uuid4())
        created_at = datetime.now(timezone.utc).isoformat()
        record = {"trial_id": trial_id, "family_id": family_id.strip(), "strategy": strategy.strip(),
                  "parameter_hash": _sha(parameters), "dataset_fingerprint": dataset_fingerprint.strip(),
                  "validation_score": float(validation_score) if validation_score is not None else None,
                  "validation_p_value": float(validation_p_value) if validation_p_value is not None else None,
                  "created_at": created_at}
        record_hash = _sha(record)
        with self._connect() as db:
            claimed = db.execute("SELECT 1 FROM final_holdout_claims WHERE family_id=?", (record["family_id"],)).fetchone()
            if claimed:
                raise ValueError("research family is frozen after final holdout claim")
            reserved = db.execute("SELECT 1 FROM final_holdout_claims WHERE holdout_fingerprint=?",
                                  (record["dataset_fingerprint"],)).fetchone()
            if reserved:
                raise ValueError("dataset fingerprint is reserved as a final holdout")
            db.execute("""INSERT INTO research_trials
                (trial_id, family_id, strategy, parameter_hash, dataset_fingerprint,
                 validation_score, validation_p_value, created_at, record_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (record["trial_id"], record["family_id"], record["strategy"], record["parameter_hash"],
                 record["dataset_fingerprint"], record["validation_score"],
                 record["validation_p_value"], created_at, record_hash))
            count = db.execute("SELECT COUNT(*) FROM research_trials WHERE family_id=?", (record["family_id"],)).fetchone()[0]
        return {**record, "record_hash": record_hash, "family_trial_count": count,
                "holdout_evaluated": False}

    def claim_final_holdout(self, *, family_id: str, holdout_fingerprint: str) -> str:
        if not isinstance(family_id, str) or not family_id.strip():
            raise ValueError("family_id is required")
        if not isinstance(holdout_fingerprint, str) or len(holdout_fingerprint.strip()) < 16:
            raise ValueError("holdout_fingerprint must be a stable fingerprint")
        claim_id = str(uuid.uuid4())
        with self._connect() as db:
            trial_count = db.execute("SELECT COUNT(*) FROM research_trials WHERE family_id=?", (family_id.strip(),)).fetchone()[0]
            if not trial_count:
                raise ValueError("at least one registered development trial is required before holdout claim")
            overlap = db.execute("SELECT 1 FROM research_trials WHERE dataset_fingerprint=? LIMIT 1",
                                 (holdout_fingerprint.strip(),)).fetchone()
            if overlap:
                raise ValueError("final holdout fingerprint was already used by development data in a research family")
            already_claimed = db.execute("SELECT 1 FROM final_holdout_claims WHERE holdout_fingerprint=?",
                                         (holdout_fingerprint.strip(),)).fetchone()
            if already_claimed:
                raise ValueError("final holdout fingerprint has already been claimed by another research family")
            db.execute("INSERT INTO final_holdout_claims VALUES (?, ?, ?, ?)",
                (claim_id, family_id.strip(), holdout_fingerprint.strip(), datetime.now(timezone.utc).isoformat()))
        return claim_id

    def record_final_holdout_result(self, *, claim_id: str, metrics: dict) -> dict:
        if not isinstance(metrics, dict):
            raise ValueError("metrics must be an object")
        payload = _canonical(metrics)
        result_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("INSERT INTO final_holdout_results VALUES (?, ?, ?, ?)",
                (claim_id, payload, result_hash, recorded_at))
        return {"claim_id": claim_id, "result_hash": result_hash, "recorded_at": recorded_at,
                "immutable": True, "automatic_activation": False}

    def family_report(self, family_id: str) -> dict:
        with self._connect() as db:
            trials = db.execute("""
                SELECT trial_id, strategy, validation_p_value FROM research_trials
                WHERE family_id=? ORDER BY created_at, trial_id
            """, (family_id,)).fetchall()
            count = len(trials)
            claim = db.execute("SELECT claim_id, holdout_fingerprint, claimed_at FROM final_holdout_claims WHERE family_id=?", (family_id,)).fetchone()
            result = db.execute("SELECT result_hash, recorded_at FROM final_holdout_results WHERE claim_id=?",
                                (claim["claim_id"],)).fetchone() if claim else None
        tested = [row for row in trials if row["validation_p_value"] is not None]
        raw_p = [float(row["validation_p_value"]) for row in tested]
        # Trials without a registered p-value still count toward the family size.
        # They are conservatively treated as p=1 for the correction denominator.
        holm = adjust_pvalues(raw_p, method="holm", family_size=count)
        bh = adjust_pvalues(raw_p, method="benjamini-hochberg", family_size=count)
        corrected = {
            row["trial_id"]: {
                "raw_p_value": raw_p[index],
                "holm_adjusted_p_value": holm[index],
                "benjamini_hochberg_q_value": bh[index],
                "holm_significant_0_05": holm[index] <= 0.05,
                "fdr_significant_0_05": bh[index] <= 0.05,
            }
            for index, row in enumerate(tested)
        }
        return {"family_id": family_id, "trial_count": count,
                "final_holdout_claimed": bool(claim), "final_holdout_recorded": bool(result),
                "holdout_fingerprint": claim["holdout_fingerprint"] if claim else None,
                "holdout_result_hash": result["result_hash"] if result else None,
                "multiple_testing": {
                    "registered_p_value_count": len(tested),
                    "family_trial_count": count,
                    "unregistered_p_value_count": count - len(tested),
                    "correction_family_size": count,
                    "adjusted_p_values": corrected,
                    "methods": ["holm", "benjamini-hochberg"],
                    "warning": "The correction denominator includes every registered trial; trials without a p-value are conservatively counted as p=1. Validity still depends on valid pre-specified tests, complete experiment registration, and the dependence assumptions of each method.",
                },
                "selection_bias_warning": "trial_count is the minimum recorded search family size; unregistered/manual experiments can still create hidden selection bias",
                "automatic_activation": False}

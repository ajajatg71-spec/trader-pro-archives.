"""Append-only research trial and one-shot final-holdout audit registry.

This ledger records experiment history; it is not an access-control boundary for
market data. The application must separately keep the final holdout inaccessible.
"""
from __future__ import annotations
import hashlib, json, math, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path

def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)

def _sha(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()

class ResearchExperimentRegistry:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS research_trials (
                    trial_id TEXT PRIMARY KEY, family_id TEXT NOT NULL, strategy TEXT NOT NULL,
                    parameter_hash TEXT NOT NULL, dataset_fingerprint TEXT NOT NULL,
                    validation_score REAL, created_at TEXT NOT NULL, record_hash TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_research_trials_family ON research_trials(family_id);
                CREATE TABLE IF NOT EXISTS final_holdout_claims (
                    claim_id TEXT PRIMARY KEY, family_id TEXT NOT NULL UNIQUE,
                    holdout_fingerprint TEXT NOT NULL, claimed_at TEXT NOT NULL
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
                    result_json TEXT NOT NULL, result_hash TEXT NOT NULL, recorded_at TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS research_trials_no_update BEFORE UPDATE ON research_trials
                BEGIN SELECT RAISE(ABORT, 'research trial ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS research_trials_no_delete BEFORE DELETE ON research_trials
                BEGIN SELECT RAISE(ABORT, 'research trial ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_claims_no_update BEFORE UPDATE ON final_holdout_claims
                BEGIN SELECT RAISE(ABORT, 'holdout claims are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_claims_no_delete BEFORE DELETE ON final_holdout_claims
                BEGIN SELECT RAISE(ABORT, 'holdout claims are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_update BEFORE UPDATE ON final_holdout_results
                BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_delete BEFORE DELETE ON final_holdout_results
                BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
            """)

    def register_trial(self, *, family_id, strategy, parameters, dataset_fingerprint,
                       validation_score=None, trial_id=None):
        if not isinstance(family_id, str) or not family_id.strip(): raise ValueError("family_id is required")
        if not isinstance(strategy, str) or not strategy.strip(): raise ValueError("strategy is required")
        if not isinstance(parameters, dict): raise ValueError("parameters must be an object")
        if not isinstance(dataset_fingerprint, str) or len(dataset_fingerprint.strip()) < 16:
            raise ValueError("dataset_fingerprint must be a non-empty stable fingerprint")
        if validation_score is not None and (isinstance(validation_score, bool) or not isinstance(validation_score, (int, float)) or not math.isfinite(float(validation_score))):
            raise ValueError("validation_score must be finite numeric or null")
        trial_id, created_at = trial_id or str(uuid.uuid4()), datetime.now(timezone.utc).isoformat()
        record = {"trial_id": trial_id, "family_id": family_id.strip(), "strategy": strategy.strip(),
                  "parameter_hash": _sha(parameters), "dataset_fingerprint": dataset_fingerprint.strip(),
                  "validation_score": float(validation_score) if validation_score is not None else None,
                  "created_at": created_at}
        record_hash = _sha(record)
        with self._connect() as db:
            if db.execute("SELECT 1 FROM final_holdout_claims WHERE family_id=?", (record["family_id"],)).fetchone():
                raise ValueError("research family is frozen after final holdout claim")
            if db.execute("SELECT 1 FROM final_holdout_claims WHERE holdout_fingerprint=?",
                          (record["dataset_fingerprint"],)).fetchone():
                raise ValueError("dataset fingerprint is reserved as a final holdout")
            db.execute("INSERT INTO research_trials VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (record["trial_id"], record["family_id"], record["strategy"], record["parameter_hash"],
                 record["dataset_fingerprint"], record["validation_score"], created_at, record_hash))
            count = db.execute("SELECT COUNT(*) FROM research_trials WHERE family_id=?", (record["family_id"],)).fetchone()[0]
        return {**record, "record_hash": record_hash, "family_trial_count": count, "holdout_evaluated": False}

    def claim_final_holdout(self, *, family_id, holdout_fingerprint):
        if not isinstance(family_id, str) or not family_id.strip(): raise ValueError("family_id is required")
        if not isinstance(holdout_fingerprint, str) or len(holdout_fingerprint.strip()) < 16:
            raise ValueError("holdout_fingerprint must be a stable fingerprint")
        claim_id = str(uuid.uuid4())
        with self._connect() as db:
            count = db.execute("SELECT COUNT(*) FROM research_trials WHERE family_id=?", (family_id.strip(),)).fetchone()[0]
            if not count: raise ValueError("at least one registered development trial is required before holdout claim")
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

    def record_final_holdout_result(self, *, claim_id, metrics):
        if not isinstance(metrics, dict): raise ValueError("metrics must be an object")
        payload = _canonical(metrics)
        result_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("INSERT INTO final_holdout_results VALUES (?, ?, ?, ?)",
                (claim_id, payload, result_hash, recorded_at))
        return {"claim_id": claim_id, "result_hash": result_hash, "recorded_at": recorded_at,
                "immutable": True, "automatic_activation": False}

    def family_report(self, family_id):
        with self._connect() as db:
            count = db.execute("SELECT COUNT(*) FROM research_trials WHERE family_id=?", (family_id,)).fetchone()[0]
            claim = db.execute("SELECT claim_id, holdout_fingerprint FROM final_holdout_claims WHERE family_id=?", (family_id,)).fetchone()
            result = db.execute("SELECT result_hash FROM final_holdout_results WHERE claim_id=?",
                                (claim["claim_id"],)).fetchone() if claim else None
        return {"family_id": family_id, "trial_count": count, "final_holdout_claimed": bool(claim),
                "final_holdout_recorded": bool(result),
                "holdout_fingerprint": claim["holdout_fingerprint"] if claim else None,
                "holdout_result_hash": result["result_hash"] if result else None,
                "selection_bias_warning": "trial_count is the minimum recorded search family size; unregistered/manual experiments can still create hidden selection bias",
                "automatic_activation": False}

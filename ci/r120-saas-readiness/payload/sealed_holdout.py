"""One-shot sealed holdout vault for research-only final evaluation.

The vault stores the dataset outside the development dataset path, derives its
fingerprint from the exact bytes, makes the stored object read-only, and allows
one evaluation claim per dataset. Production deployments must place the vault
on a separate read-only volume under a dedicated OS/service identity; file mode
bits are not an isolation boundary against the same privileged process.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

_ALLOWED_METRICS = {
    "net_return_pct", "max_drawdown_pct", "var95_pct", "cvar95_pct",
    "sharpe", "sortino", "calmar", "trade_count", "observation_count",
    "fees_total", "slippage_total", "exposure_pct",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


class SealedHoldoutVault:
    """Store and evaluate a dataset exactly once without returning its raw bytes."""

    def __init__(self, vault_dir: str | Path, registry):
        requested = Path(vault_dir).expanduser()
        if requested.is_symlink():
            raise ValueError("vault path must not be a symbolic link")
        self.root = requested.resolve()
        self.registry = registry
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not self.root.is_dir():
            raise ValueError("vault path must be a real directory")
        os.chmod(self.root, 0o700)
        self.db_path = self.root / "vault.sqlite3"
        self._initialize()

    def _connect(self):
        db = sqlite3.connect(self.db_path, timeout=10, isolation_level="IMMEDIATE")
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def _initialize(self):
        with self._connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sealed_datasets (
                    fingerprint TEXT PRIMARY KEY,
                    object_name TEXT NOT NULL UNIQUE,
                    source_path TEXT NOT NULL,
                    byte_size INTEGER NOT NULL CHECK(byte_size > 0),
                    sealed_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS source_retirements (
                    fingerprint TEXT PRIMARY KEY REFERENCES sealed_datasets(fingerprint),
                    retired_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS holdout_attempts (
                    claim_id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL UNIQUE,
                    fingerprint TEXT NOT NULL UNIQUE REFERENCES sealed_datasets(fingerprint),
                    started_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS holdout_results (
                    claim_id TEXT PRIMARY KEY REFERENCES holdout_attempts(claim_id),
                    status TEXT NOT NULL CHECK(status IN ('SUCCEEDED', 'FAILED')),
                    result_json TEXT,
                    result_hash TEXT,
                    error_code TEXT,
                    completed_at TEXT NOT NULL,
                    CHECK((status = 'SUCCEEDED' AND result_json IS NOT NULL AND result_hash IS NOT NULL AND error_code IS NULL)
                       OR (status = 'FAILED' AND result_json IS NULL AND result_hash IS NULL AND error_code IS NOT NULL))
                );
                CREATE TRIGGER IF NOT EXISTS sealed_datasets_no_update BEFORE UPDATE ON sealed_datasets
                BEGIN SELECT RAISE(ABORT, 'sealed datasets are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS sealed_datasets_no_delete_after_attempt BEFORE DELETE ON sealed_datasets
                WHEN EXISTS (SELECT 1 FROM holdout_attempts WHERE fingerprint=OLD.fingerprint)
                BEGIN SELECT RAISE(ABORT, 'attempted holdout datasets are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS source_retirements_no_update BEFORE UPDATE ON source_retirements
                BEGIN SELECT RAISE(ABORT, 'source retirement records are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS source_retirements_no_delete BEFORE DELETE ON source_retirements
                BEGIN SELECT RAISE(ABORT, 'source retirement records are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_attempts_no_update BEFORE UPDATE ON holdout_attempts
                BEGIN SELECT RAISE(ABORT, 'holdout attempts are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_attempts_no_delete BEFORE DELETE ON holdout_attempts
                BEGIN SELECT RAISE(ABORT, 'holdout attempts are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_update BEFORE UPDATE ON holdout_results
                BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
                CREATE TRIGGER IF NOT EXISTS holdout_results_no_delete BEFORE DELETE ON holdout_results
                BEGIN SELECT RAISE(ABORT, 'holdout results are immutable'); END;
            """)

    @staticmethod
    def _fingerprint(payload: bytes) -> str:
        return "sha256:" + hashlib.sha256(payload).hexdigest()

    def seal_dataset(self, source_path: str | Path, *, family_id: str) -> dict:
        """Move a staged final dataset into the vault and reserve its exact-byte hash."""
        source = Path(source_path)
        if source.is_symlink() or not source.is_file():
            raise ValueError("holdout source must be a regular, non-symlink file")
        source = source.resolve()
        payload = source.read_bytes()
        if not payload:
            raise ValueError("holdout dataset must not be empty")
        fingerprint = self._fingerprint(payload)
        digest = fingerprint.split(":", 1)[1]
        object_name = digest + ".sealed"
        target = self.root / object_name
        temp = self.root / ("." + object_name + "." + uuid.uuid4().hex + ".tmp")
        registry_claimed = False

        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temp, stat.S_IRUSR)
            # link() creates the final immutable name atomically and refuses overwrite.
            os.link(temp, target)
            temp.unlink(missing_ok=True)
            os.chmod(target, stat.S_IRUSR)
            dir_fd = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
            with self._connect() as db:
                db.execute("INSERT INTO sealed_datasets VALUES (?, ?, ?, ?, ?)",
                           (fingerprint, object_name, str(source), len(payload), _utc_now()))
            try:
                self.registry.claim_final_holdout(family_id=family_id, holdout_fingerprint=fingerprint)
                registry_claimed = True
            except Exception:
                with self._connect() as db:
                    db.execute("DELETE FROM sealed_datasets WHERE fingerprint=?", (fingerprint,))
                target.unlink(missing_ok=True)
                raise

            source_retired = False
            try:
                source.unlink()
                source_retired = not source.exists()
                if source_retired:
                    with self._connect() as db:
                        db.execute("INSERT INTO source_retirements VALUES (?, ?)", (fingerprint, _utc_now()))
            except Exception:
                # The sealed object and unique registry claim remain reserved;
                # evaluation is blocked until confirm_source_retired succeeds.
                source_retired = False
        except Exception:
            temp.unlink(missing_ok=True)
            if not registry_claimed:
                target.unlink(missing_ok=True)
            raise
        return {
            "fingerprint": fingerprint,
            "byte_size": len(payload),
            "storage_mode": "read_only_file_in_separate_vault_directory",
            "raw_dataset_returned": False,
            "source_retired": source_retired,
            "evaluation_ready": source_retired,
        }

    def confirm_source_retired(self, fingerprint: str) -> dict:
        """Confirm the original staging plaintext has been removed before evaluation."""
        with self._connect() as db:
            row = db.execute("SELECT source_path FROM sealed_datasets WHERE fingerprint=?",
                             (fingerprint,)).fetchone()
            if row is None:
                raise ValueError("sealed holdout dataset not found")
            source = Path(row["source_path"])
            if source.exists() or source.is_symlink():
                raise ValueError("staging plaintext source still exists")
            db.execute("INSERT OR IGNORE INTO source_retirements VALUES (?, ?)", (fingerprint, _utc_now()))
        return {"fingerprint": fingerprint, "source_retired": True, "evaluation_ready": True}

    def evaluate_once(self, *, family_id: str, fingerprint: str,
                      evaluator: Callable[[bytes], dict]) -> dict:
        """Reserve one attempt, verify exact sealed bytes, and persist scalar metrics only.

        A failed attempt is consumed; a second read/evaluation is deliberately
        refused to avoid repeated tuning against final holdout observations.
        """
        if not callable(evaluator):
            raise ValueError("evaluator must be callable")
        family = self.registry.family_report(family_id)
        if not family["final_holdout_claimed"] or family["holdout_fingerprint"] != fingerprint:
            raise ValueError("holdout is not reserved for this research family")
        claim_id = str(uuid.uuid4())
        with self._connect() as db:
            dataset = db.execute("""
                SELECT d.object_name, d.byte_size, d.source_path, r.fingerprint AS retired_fingerprint
                FROM sealed_datasets d LEFT JOIN source_retirements r ON r.fingerprint=d.fingerprint
                WHERE d.fingerprint=?
            """, (fingerprint,)).fetchone()
            if dataset is None:
                raise ValueError("sealed holdout dataset not found")
            if dataset["retired_fingerprint"] is None:
                raise ValueError("staging plaintext source has not been retired")
            staged_source = Path(dataset["source_path"])
            if staged_source.exists() or staged_source.is_symlink():
                raise ValueError("staging plaintext source has reappeared")
            db.execute("INSERT INTO holdout_attempts VALUES (?, ?, ?, ?)",
                       (claim_id, family_id, fingerprint, _utc_now()))

        try:
            path = self.root / dataset["object_name"]
            if path.parent != self.root or path.is_symlink() or not path.is_file():
                raise ValueError("sealed holdout object path is invalid")
            mode = stat.S_IMODE(path.stat().st_mode)
            if mode & 0o222:
                raise ValueError("sealed holdout object is not read-only")
            payload = path.read_bytes()
            if len(payload) != dataset["byte_size"] or self._fingerprint(payload) != fingerprint:
                raise ValueError("sealed holdout integrity check failed")
            metrics = evaluator(payload)
            if not isinstance(metrics, dict) or not metrics:
                raise ValueError("holdout evaluator must return a non-empty metrics object")
            if set(metrics) - _ALLOWED_METRICS:
                raise ValueError("holdout evaluator returned non-metric or sensitive fields")
            for key, value in metrics.items():
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(f"holdout metric {key} must be a scalar number")
                if not __import__("math").isfinite(float(value)):
                    raise ValueError(f"holdout metric {key} must be finite")
            result_json = _canonical(metrics)
            result_hash = hashlib.sha256(result_json.encode("utf-8")).hexdigest()
            with self._connect() as db:
                db.execute("INSERT INTO holdout_results VALUES (?, 'SUCCEEDED', ?, ?, NULL, ?)",
                           (claim_id, result_json, result_hash, _utc_now()))
            return {"claim_id": claim_id, "status": "SUCCEEDED", "metrics": metrics,
                    "result_hash": result_hash, "immutable": True, "automatic_activation": False}
        except Exception:
            error_code = "HOLDOUT_EVALUATION_FAILED"
            with self._connect() as db:
                db.execute("INSERT INTO holdout_results VALUES (?, 'FAILED', NULL, NULL, ?, ?)",
                           (claim_id, error_code, _utc_now()))
            raise ValueError(error_code) from None

    def report(self, family_id: str) -> dict:
        with self._connect() as db:
            row = db.execute("""
                SELECT a.claim_id, a.fingerprint, r.status, r.result_hash, r.error_code
                FROM holdout_attempts a LEFT JOIN holdout_results r ON r.claim_id=a.claim_id
                WHERE a.family_id=?
            """, (family_id,)).fetchone()
        if row is None:
            return {"family_id": family_id, "attempted": False, "result_recorded": False}
        return {"family_id": family_id, "claim_id": row["claim_id"],
                "fingerprint": row["fingerprint"], "attempted": True,
                "result_recorded": row["status"] == "SUCCEEDED",
                "status": row["status"], "result_hash": row["result_hash"],
                "error_code": row["error_code"]}

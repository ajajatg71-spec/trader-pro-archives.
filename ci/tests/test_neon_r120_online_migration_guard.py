import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neon_r120_online_migration import main


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql+psycopg://user:password@wrong-host.example/trader_pro_test",
        "postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/production",
        "sqlite:///trader_pro_test.db",
        "postgresql://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test?sslmode=require",
        "postgresql+psycopg://user:password@ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech/trader_pro_test",
    ],
)
def test_migration_runner_refuses_non_validation_targets(monkeypatch, dsn):
    monkeypatch.setenv("TRADER_PRO_R120_VALIDATION_DATABASE_URL", dsn)
    with pytest.raises(SystemExit, match="Refusing migration"):
        main()


def test_migration_runner_requires_explicit_validation_dsn(monkeypatch):
    monkeypatch.delenv("TRADER_PRO_R120_VALIDATION_DATABASE_URL", raising=False)
    with pytest.raises(SystemExit, match="Missing TRADER_PRO_R120_VALIDATION_DATABASE_URL"):
        main()

def test_migration_runner_requires_reconstructed_source_root(monkeypatch, tmp_path):
    host = "ep-wild-wildflower-bh8owxcl.c-10.eu-central-1.aws.neon.tech"
    monkeypatch.setenv(
        "TRADER_PRO_R120_VALIDATION_DATABASE_URL",
        f"postgresql+psycopg://user:password@{host}/trader_pro_test?sslmode=require",
    )
    monkeypatch.setenv("TRADER_PRO_SOURCE", str(tmp_path))
    with pytest.raises(SystemExit, match="TRADER_PRO_SOURCE must point"):
        main()

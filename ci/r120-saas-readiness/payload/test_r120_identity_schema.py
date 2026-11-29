"""R120-B1 schema contract tests; no real customer or broker credentials."""
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from db.base import Base
from db.models import BrokerCredentialRecord, TradingAccountRecord, UserRecord


@pytest.fixture()
def session():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        yield db
    engine.dispose()


def make_user(email: str) -> UserRecord:
    return UserRecord(
        email_normalized=email,
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$synthetic-fixture$not-a-real-hash",
        status="active",
    )


def make_account(owner, display_name="Paper principal", provider_id=None):
    return TradingAccountRecord(
        owner_user_id=owner.id,
        broker="alpaca",
        environment="paper",
        provider_account_id=provider_id,
        display_name=display_name,
        status="pending_verification",
    )


def test_user_and_account_ownership_is_explicit(session):
    a, b = make_user("a@example.invalid"), make_user("b@example.invalid")
    session.add_all([a, b])
    session.flush()
    aa, bb = make_account(a), make_account(b)
    session.add_all([aa, bb])
    session.commit()
    assert aa.owner_user_id == a.id
    assert bb.owner_user_id == b.id
    assert aa.id != bb.id


def test_account_display_names_are_scoped_to_owner(session):
    a, b = make_user("a@example.invalid"), make_user("b@example.invalid")
    session.add_all([a, b]); session.flush()
    session.add_all([make_account(a, "Paper"), make_account(b, "Paper")])
    session.commit()


def test_same_owner_cannot_reuse_account_display_name(session):
    a = make_user("a@example.invalid")
    session.add(a); session.flush()
    session.add_all([make_account(a, "Paper"), make_account(a, "Paper")])
    with pytest.raises(IntegrityError):
        session.commit()


def test_provider_identity_is_unique_across_customers(session):
    a, b = make_user("a@example.invalid"), make_user("b@example.invalid")
    session.add_all([a, b]); session.flush()
    session.add_all([make_account(a, provider_id="synthetic-provider-account"),
                     make_account(b, provider_id="synthetic-provider-account")])
    with pytest.raises(IntegrityError):
        session.commit()


def test_credentials_are_one_envelope_per_account(session):
    user = make_user("a@example.invalid")
    session.add(user); session.flush()
    account = make_account(user)
    session.add(account); session.flush()
    envelope = dict(
        trading_account_id=account.id,
        algorithm="AES-256-GCM",
        ciphertext=b"synthetic-ciphertext",
        nonce=b"123456789012",
        wrapped_data_key=b"synthetic-wrapped-key",
        key_version="ci-kms-key-v1",
    )
    session.add(BrokerCredentialRecord(**envelope)); session.commit()
    session.add(BrokerCredentialRecord(**envelope))
    with pytest.raises(IntegrityError):
        session.commit()


def test_credentials_reject_invalid_nonce_length(session):
    user = make_user("a@example.invalid")
    session.add(user); session.flush()
    account = make_account(user)
    session.add(account); session.flush()
    session.add(BrokerCredentialRecord(
        trading_account_id=account.id, ciphertext=b"cipher", nonce=b"short",
        wrapped_data_key=b"wrapped", key_version="ci-key-v1",
    ))
    with pytest.raises(IntegrityError):
        session.commit()


def test_first_release_rejects_non_paper_or_non_alpaca_accounts(session):
    user = make_user("a@example.invalid")
    session.add(user); session.flush()
    session.add(TradingAccountRecord(
        owner_user_id=user.id, broker="alpaca", environment="live",
        display_name="not-allowed", status="pending_verification",
    ))
    with pytest.raises(IntegrityError):
        session.commit()


def test_identity_schema_contains_no_plaintext_broker_secret_columns(session):
    inspector = inspect(session.get_bind())
    columns = {c["name"] for c in inspector.get_columns("broker_credentials")}
    assert {"ciphertext", "nonce", "wrapped_data_key", "key_version"} <= columns
    assert not ({"api_key", "secret", "secret_key", "api_secret"} & columns)
    assert "owner_user_id" in {c["name"] for c in inspector.get_columns("trading_accounts")}


def test_one_default_account_per_owner(session):
    user = make_user("a@example.invalid")
    session.add(user); session.flush()
    session.add_all([
        TradingAccountRecord(owner_user_id=user.id, display_name="one", is_default=True),
        TradingAccountRecord(owner_user_id=user.id, display_name="two", is_default=True),
    ])
    with pytest.raises(IntegrityError):
        session.commit()


def test_duplicate_normalized_email_is_rejected(session):
    session.add_all([make_user("same@example.invalid"), make_user("same@example.invalid")])
    with pytest.raises(IntegrityError):
        session.commit()

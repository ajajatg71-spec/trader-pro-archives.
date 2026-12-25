"""R120-B2-C owner-isolated research family registry tests."""
from datetime import datetime, timezone
import uuid

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from db.base import Base
from db.models import HypothesisFamilyRecord, UserRecord
from db.owned_hypothesis_registry import OwnedHypothesisRegistry, OwnedHypothesisRegistryError
from research_v1.validation.hypothesis_registry import canonical_family_id


@pytest.fixture()
def session_factory():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.drop_all(engine)
    engine.dispose()


def make_user(session, suffix, status="active"):
    row = UserRecord(
        email_normalized=f"{suffix}-{uuid.uuid4().hex}@example.invalid",
        password_hash="$argon2id$synthetic-fixture-not-a-real-hash",
        status=status,
        email_verified_at=datetime.now(timezone.utc),
    )
    session.add(row)
    session.flush()
    return row


def payload():
    return {
        "study": "momentum-stability",
        "universe": ["spy", "qqq"],
        "hypotheses": ["h1", "h2"],
        "protocol_version": "v1",
        "metadata": {"purpose": "synthetic isolation test"},
    }


def test_two_owners_can_register_same_canonical_family_without_sharing_records(session_factory):
    with session_factory() as session:
        user_a = make_user(session, "a")
        user_b = make_user(session, "b")
        user_a_id, user_b_id = user_a.id, user_b.id
        session.commit()

    registry = OwnedHypothesisRegistry(session_factory)
    family_a = registry.preregister(owner_user_id=user_a_id, **payload())
    family_b = registry.preregister(owner_user_id=user_b_id, **payload())

    assert family_a["family_id"] == family_b["family_id"]
    with session_factory() as session:
        rows = session.scalars(
            select(HypothesisFamilyRecord).where(
                HypothesisFamilyRecord.family_id == family_a["family_id"]
            )
        ).all()
        assert len(rows) == 2
        assert {row.owner_user_id for row in rows} == {user_a_id, user_b_id}
        assert len({row.id for row in rows}) == 2

    assert registry.list_for_owner(owner_user_id=user_a_id) == [family_a]
    assert registry.list_for_owner(owner_user_id=user_b_id) == [family_b]
    assert registry.get_for_owner(owner_user_id=user_a_id, family_id=family_b["family_id"]) == family_a


def test_same_owner_preregistration_is_idempotent(session_factory):
    with session_factory() as session:
        user = make_user(session, "same")
        owner_id = user.id
        session.commit()
    registry = OwnedHypothesisRegistry(session_factory)
    first = registry.preregister(owner_user_id=owner_id, **payload())
    second = registry.preregister(owner_user_id=owner_id, **payload())
    assert first["family_id"] == second["family_id"]
    assert len(registry.list_for_owner(owner_user_id=owner_id)) == 1


def test_legacy_null_owner_row_can_coexist_with_two_private_owner_rows(session_factory):
    args = payload()
    family_id = canonical_family_id(
        study=args["study"], universe=args["universe"],
        hypotheses=args["hypotheses"], protocol_version=args["protocol_version"],
    )
    with session_factory() as session:
        user_a = make_user(session, "legacy-a")
        user_b = make_user(session, "legacy-b")
        session.add(HypothesisFamilyRecord(
            id=uuid.uuid4(), owner_user_id=None, family_id=family_id,
            study=args["study"], protocol_version=args["protocol_version"],
            manifest={"legacy": True}, expected_ids=["legacy-h"],
            status="PRE_REGISTERED", selection_authorized=False,
        ))
        session.commit()
        a_id, b_id = user_a.id, user_b.id
    registry = OwnedHypothesisRegistry(session_factory)
    registry.preregister(owner_user_id=a_id, **args)
    registry.preregister(owner_user_id=b_id, **args)
    assert len(registry.list_for_owner(owner_user_id=a_id)) == 1
    assert len(registry.list_for_owner(owner_user_id=b_id)) == 1
    with session_factory() as session:
        rows = session.scalars(select(HypothesisFamilyRecord).where(HypothesisFamilyRecord.family_id == family_id)).all()
        assert sum(row.owner_user_id is None for row in rows) == 1
        assert len(rows) == 3


def test_foreign_family_identifier_is_not_found_for_other_owner(session_factory):
    with session_factory() as session:
        user_a = make_user(session, "foreign-a")
        user_b = make_user(session, "foreign-b")
        a_id, b_id = user_a.id, user_b.id
        session.commit()
    registry = OwnedHypothesisRegistry(session_factory)
    family = registry.preregister(owner_user_id=b_id, **payload())
    assert registry.get_for_owner(owner_user_id=a_id, family_id=family["family_id"]) is None


def test_suspended_or_unverified_owner_fails_closed(session_factory):
    with session_factory() as session:
        suspended = make_user(session, "suspended", status="suspended")
        owner_id = suspended.id
        session.commit()
    registry = OwnedHypothesisRegistry(session_factory)
    with pytest.raises(OwnedHypothesisRegistryError):
        registry.preregister(owner_user_id=owner_id, **payload())


def test_invalid_pagination_and_owner_id_fail_closed(session_factory):
    registry = OwnedHypothesisRegistry(session_factory)
    with pytest.raises(OwnedHypothesisRegistryError):
        registry.list_for_owner(owner_user_id="not-a-uuid")
    with pytest.raises(OwnedHypothesisRegistryError):
        registry.list_for_owner(owner_user_id=uuid.uuid4(), limit=201)


def test_legacy_registry_lists_only_unowned_rows(session_factory):
    from db.hypothesis_registry import HypothesisRegistry

    with session_factory() as session:
        owner = make_user(session, "owned-vs-legacy")
        owner_id = owner.id
        session.commit()
    private = OwnedHypothesisRegistry(session_factory).preregister(owner_user_id=owner_id, **payload())
    legacy = HypothesisRegistry(session_factory).preregister(**payload())
    assert private["family_id"] == legacy["family_id"]
    assert [row["family_id"] for row in HypothesisRegistry(session_factory).list_families()] == [legacy["family_id"]]
    assert [row["family_id"] for row in OwnedHypothesisRegistry(session_factory).list_for_owner(owner_user_id=owner_id)] == [private["family_id"]]

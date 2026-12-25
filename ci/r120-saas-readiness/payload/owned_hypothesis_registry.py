"""Owner-scoped research-family registration; never reads legacy/global rows."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.models import HypothesisFamilyRecord, UserRecord
from research_v1.validation.hypothesis_registry import canonical_family_id


class OwnedHypothesisRegistryError(ValueError):
    """Safe, non-enumerating error for private research-family operations."""


class OwnedHypothesisRegistry:
    """Private registry whose every lookup is scoped by the authenticated owner.

    This class accepts only an owner UUID derived by the calling auth/service
    boundary. It is not mounted into HTTP routes in B2-C. The legacy registry
    remains a distinct operator/legacy trust domain and can only query
    owner_user_id IS NULL records through its own implementation.
    """

    def __init__(self, session_factory):
        self.session_factory = session_factory

    @staticmethod
    def _owner_uuid(owner_user_id: uuid.UUID | str) -> uuid.UUID:
        try:
            return uuid.UUID(str(owner_user_id))
        except (TypeError, ValueError, AttributeError):
            raise OwnedHypothesisRegistryError("Registre de recherche indisponible") from None

    @staticmethod
    def _serialize(record: HypothesisFamilyRecord) -> dict:
        return {
            "family_id": record.family_id,
            "study": record.study,
            "protocol_version": record.protocol_version,
            "manifest": record.manifest,
            "expected_ids": record.expected_ids,
            "status": record.status,
            "p_values": record.p_values,
            "adjusted_results": record.adjusted_results,
            "created_at": record.created_at.isoformat() if record.created_at else None,
            "results_locked_at": record.results_locked_at.isoformat() if record.results_locked_at else None,
            "execution_provenance": record.execution_provenance,
            "selection_authorized": False,
        }

    def _require_active_owner(self, session, owner_id: uuid.UUID) -> None:
        active = session.execute(
            select(UserRecord.id).where(
                UserRecord.id == owner_id,
                UserRecord.status == "active",
                UserRecord.email_verified_at.is_not(None),
            )
        ).scalar_one_or_none()
        if active is None:
            raise OwnedHypothesisRegistryError("Registre de recherche indisponible")

    def preregister(
        self,
        *,
        owner_user_id: uuid.UUID | str,
        study: str,
        universe: list[str],
        hypotheses: list[str],
        protocol_version: str,
        metadata: dict | None = None,
    ) -> dict:
        owner_id = self._owner_uuid(owner_user_id)
        family_id = canonical_family_id(
            study=study,
            universe=universe,
            hypotheses=hypotheses,
            protocol_version=protocol_version,
        )
        manifest = {
            "study": study.strip(),
            "universe": sorted({str(x).strip().upper() for x in universe}),
            "hypotheses": sorted({str(x).strip() for x in hypotheses}),
            "protocol_version": protocol_version.strip(),
            "metadata": metadata or {},
        }
        with self.session_factory() as session:
            self._require_active_owner(session, owner_id)
            existing = session.execute(
                select(HypothesisFamilyRecord).where(
                    HypothesisFamilyRecord.owner_user_id == owner_id,
                    HypothesisFamilyRecord.family_id == family_id,
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.manifest != manifest:
                    raise OwnedHypothesisRegistryError("Manifeste différent pour cet identifiant")
                return self._serialize(existing)

            record = HypothesisFamilyRecord(
                id=uuid.uuid4(),
                owner_user_id=owner_id,
                family_id=family_id,
                study=study.strip(),
                protocol_version=protocol_version.strip(),
                manifest=manifest,
                expected_ids=manifest["hypotheses"],
                status="PRE_REGISTERED",
                selection_authorized=False,
            )
            session.add(record)
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                # Unique partial index makes concurrent retries idempotent only
                # within this owner's namespace.
                existing = session.execute(
                    select(HypothesisFamilyRecord).where(
                        HypothesisFamilyRecord.owner_user_id == owner_id,
                        HypothesisFamilyRecord.family_id == family_id,
                    )
                ).scalar_one_or_none()
                if existing is None or existing.manifest != manifest:
                    raise OwnedHypothesisRegistryError("Conflit de pré-enregistrement") from None
                record = existing
            return self._serialize(record)

    def get_for_owner(self, *, owner_user_id: uuid.UUID | str, family_id: str) -> dict | None:
        owner_id = self._owner_uuid(owner_user_id)
        with self.session_factory() as session:
            self._require_active_owner(session, owner_id)
            record = session.execute(
                select(HypothesisFamilyRecord).where(
                    HypothesisFamilyRecord.owner_user_id == owner_id,
                    HypothesisFamilyRecord.family_id == family_id,
                )
            ).scalar_one_or_none()
            return self._serialize(record) if record is not None else None

    def list_for_owner(self, *, owner_user_id: uuid.UUID | str, limit: int = 50) -> list[dict]:
        owner_id = self._owner_uuid(owner_user_id)
        if not 1 <= limit <= 200:
            raise OwnedHypothesisRegistryError("Limite invalide")
        with self.session_factory() as session:
            self._require_active_owner(session, owner_id)
            records = session.scalars(
                select(HypothesisFamilyRecord)
                .where(HypothesisFamilyRecord.owner_user_id == owner_id)
                .order_by(HypothesisFamilyRecord.created_at.desc(), HypothesisFamilyRecord.id.asc())
                .limit(limit)
            ).all()
            return [self._serialize(item) for item in records]

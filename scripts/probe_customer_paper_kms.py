"""One-shot KMS adapter probe; prints status only and never emits key material."""
from __future__ import annotations

import hmac
import os
import uuid

from customer_paper_runtime import _load_key_manager


def probe_key_manager(manager, *, trading_account_id: str) -> dict:
    try:
        account_id = str(uuid.UUID(trading_account_id))
    except (TypeError, ValueError, AttributeError):
        raise ValueError("KMS probe account id must be a UUID") from None
    context = {
        "purpose": "trader-pro-customer-broker-credential-v1",
        "trading_account_id": account_id,
        "broker": "alpaca",
        "environment": "paper",
    }
    try:
        plaintext, wrapped, version = manager.generate_data_key(encryption_context=context)
        if not isinstance(plaintext, bytes) or len(plaintext) != 32:
            raise ValueError
        if not isinstance(wrapped, bytes) or not wrapped or not isinstance(version, str) or not version:
            raise ValueError
        decrypted = manager.decrypt_data_key(
            wrapped_data_key=wrapped, key_version=version, encryption_context=context,
        )
        if not isinstance(decrypted, bytes) or not hmac.compare_digest(plaintext, decrypted):
            raise ValueError
        wrong_context = dict(context)
        wrong_context["trading_account_id"] = str(uuid.uuid4())
        try:
            manager.decrypt_data_key(
                wrapped_data_key=wrapped, key_version=version, encryption_context=wrong_context,
            )
        except Exception:
            wrong_context_rejected = True
        else:
            raise ValueError
        return {
            "configured": True,
            "data_key_length_valid": True,
            "round_trip_valid": True,
            "wrong_context_rejected": wrong_context_rejected,
            "key_material_emitted": False,
        }
    except Exception:
        raise RuntimeError("KMS adapter probe failed closed") from None


def main() -> int:
    account_id = os.environ.get("TRADER_CUSTOMER_PAPER_KMS_PROBE_ACCOUNT_ID", "")
    try:
        if not account_id:
            raise ValueError
        manager = _load_key_manager()
        result = probe_key_manager(manager, trading_account_id=account_id)
    except Exception:
        print('{"configured":false,"probe":"failed","key_material_emitted":false}')
        return 1
    import json
    print(json.dumps({"probe": "passed", **result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

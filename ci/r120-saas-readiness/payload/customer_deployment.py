"""Fail-closed configuration validation for the opt-in customer API.

This module performs environment-only checks. It never opens a database
connection or prints a DSN. The actual role/RLS/grant probe is performed by
customer_runtime.py at application startup.
"""
from __future__ import annotations

from dataclasses import dataclass
import ipaddress
from typing import Mapping
from sqlalchemy.engine import make_url

from customer_sessions import normalize_customer_origin

CUSTOMER_RUNTIME_ROLE = "trader_customer_runtime"
_TRUE = {"1", "true", "yes"}
_FALSE = {"", "0", "false", "no"}


@dataclass(frozen=True)
class CustomerApiDeploymentSettings:
    database_url: str
    customer_origin: str
    trusted_proxy_networks: tuple[str, ...]


def _postgres_url(value: str, *, label: str):
    try:
        url = make_url(value)
        port = url.port or 5432
    except Exception:
        raise ValueError(f"{label} doit être une URL PostgreSQL valide.") from None
    if (
        url.drivername not in {"postgresql", "postgresql+psycopg", "postgres"}
        or not url.host
        or not url.database
        or not url.username
        or not url.password
        or not 1 <= port <= 65535
    ):
        raise ValueError(f"{label} doit pointer vers PostgreSQL avec hôte, base et identifiants.")
    return url, (url.host.lower(), port, url.database)


def _trusted_proxy_networks(raw: str) -> tuple[str, ...]:
    if not raw.strip():
        raise ValueError("TRUSTED_PROXY_IPS est obligatoire lorsque l'API client est activée.")
    values: list[str] = []
    try:
        for item in raw.split(","):
            item = item.strip()
            if not item or item == "*":
                raise ValueError
            network = ipaddress.ip_network(item, strict=False)
            minimum_prefix = 16 if network.version == 4 else 32
            if network.prefixlen < minimum_prefix:
                raise ValueError
            values.append(str(network))
    except ValueError:
        raise ValueError(
            "TRUSTED_PROXY_IPS doit contenir uniquement des IP/CIDR valides et précis."
        ) from None
    if len(values) > 16 or len(set(values)) != len(values):
        raise ValueError("TRUSTED_PROXY_IPS contient trop d'entrées ou des doublons.")
    return tuple(values)


def get_customer_api_deployment_settings(
    env: Mapping[str, str],
) -> CustomerApiDeploymentSettings | None:
    """Return validated settings when explicitly enabled; otherwise return None.

    Empty/missing flag is disabled. Invalid flag values fail closed. When enabled,
    the customer DSN must target the same database as DATABASE_URL but use a
    separate password and the exact non-owner runtime role.
    """
    raw_flag = env.get("TRADER_CUSTOMER_API_ENABLED", "").strip().lower()
    if raw_flag in _FALSE:
        return None
    if raw_flag not in _TRUE:
        raise ValueError("TRADER_CUSTOMER_API_ENABLED doit être explicitement true ou false.")

    origin_raw = env.get("TRADER_CUSTOMER_ORIGIN", "").strip()
    origin = normalize_customer_origin(origin_raw)
    if not origin:
        raise ValueError("TRADER_CUSTOMER_ORIGIN doit être une origine HTTPS canonique.")

    admin_dsn = env.get("DATABASE_URL", "").strip()
    customer_dsn = env.get("TRADER_CUSTOMER_DATABASE_URL", "").strip()
    if not admin_dsn or not customer_dsn:
        raise ValueError("DATABASE_URL et TRADER_CUSTOMER_DATABASE_URL sont obligatoires.")
    admin_url, admin_target = _postgres_url(admin_dsn, label="DATABASE_URL")
    customer_url, customer_target = _postgres_url(
        customer_dsn, label="TRADER_CUSTOMER_DATABASE_URL"
    )

    if len(customer_url.password or "") < 32:
        raise ValueError("Le mot de passe du rôle client doit contenir au moins 32 caractères.")
    if customer_url.username != CUSTOMER_RUNTIME_ROLE:
        raise ValueError("TRADER_CUSTOMER_DATABASE_URL doit utiliser le rôle trader_customer_runtime.")
    if admin_url.username == customer_url.username:
        raise ValueError("Le pool client doit utiliser un rôle distinct du pool de contrôle.")
    if admin_url.password == customer_url.password:
        raise ValueError("Les mots de passe des pools contrôle et client doivent être distincts.")
    if admin_target != customer_target:
        raise ValueError("Les deux DSN doivent cibler la même instance/base PostgreSQL.")

    trusted = _trusted_proxy_networks(env.get("TRUSTED_PROXY_IPS", ""))
    return CustomerApiDeploymentSettings(
        database_url=customer_dsn,
        customer_origin=origin,
        trusted_proxy_networks=trusted,
    )

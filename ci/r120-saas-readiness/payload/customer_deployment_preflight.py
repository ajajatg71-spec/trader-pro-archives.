"""Print a secret-safe preflight for the opt-in customer API configuration."""
from __future__ import annotations

import os
import sys
from pathlib import Path

# Running this file by absolute path sets sys.path[0] to scripts/, not the
# reconstructed application root. Add the project root explicitly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from customer_deployment import get_customer_api_deployment_settings


def main() -> int:
    try:
        settings = get_customer_api_deployment_settings(os.environ)
    except ValueError as exc:
        print("PRÉVOL API CLIENT : ÉCHEC")
        print(f"- {exc}")
        return 1
    if settings is None:
        print("PRÉVOL API CLIENT : désactivée (configuration par défaut).")
        return 0
    print("PRÉVOL API CLIENT : configuration opt-in cohérente.")
    print("DSN et secrets non affichés. L'identité SQL, FORCE RLS et les privilèges seront vérifiés au démarrage.")
    print(f"Réseaux proxy de confiance configurés : {len(settings.trusted_proxy_networks)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""R211 synthetic canary proof for evaluator/worker isolation.

This CI test NEVER opens a real holdout dataset. It provisions an ephemeral,
dedicated Docker volume and verifies mount policy, distinct UIDs, read-only
evaluator access, and denied worker access. Production isolation still needs
deployment-level evidence for the real volume and identities.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import uuid
from datetime import datetime, timezone

import pytest


def _docker(*args: str, check: bool = True):
    try:
        return subprocess.run(
            ["docker", *args], text=True, capture_output=True, check=check, timeout=90
        )
    except subprocess.CalledProcessError as exc:
        # Keep Docker's actual daemon/image/runtime diagnostic in CI logs.
        # The command arguments are safe here: this test uses only synthetic data.
        raise RuntimeError(
            f"Docker command failed with exit code {exc.returncode}: {args!r}\n"
            f"stdout: {(exc.stdout or '').strip()}\n"
            f"stderr: {(exc.stderr or '').strip()}"
        ) from exc


def _build_local_test_image(tmp_path: Path) -> str:
    """Build a tiny scratch image from the runner's static BusyBox; no registry pulls."""
    busybox = os.getenv("R211_BUSYBOX_PATH") or shutil.which("busybox")
    if not busybox:
        pytest.fail("R211 requires a static BusyBox binary to build its registry-free test image")
    context = tmp_path / "r211-image"
    bin_dir = context / "bin"
    (context / "tmp").mkdir(parents=True)
    bin_dir.mkdir()
    shutil.copy2(busybox, bin_dir / "busybox")
    for applet in ("sh", "id", "sha256sum", "touch", "cat", "grep"):
        (bin_dir / applet).symlink_to("busybox")
    (context / "Dockerfile").write_text(
        "FROM scratch\\n"
        "COPY bin/ /bin/\\n"
        "COPY tmp/ /tmp/\\n"
        'ENV PATH="/bin"\\n'
        'ENTRYPOINT ["/bin/sh"]\\n'
    )
    image = "r211-isolation:" + uuid.uuid4().hex[:12]
    _docker("build", "--tag", image, str(context))
    return image


def test_r211_synthetic_holdout_volume_is_isolated(tmp_path):
    if not shutil.which("docker"):
        if os.getenv("R211_REQUIRE_DOCKER") == "1":
            pytest.fail("Docker is required for the R211 isolation proof")
        pytest.skip("Docker is unavailable")
    _docker("info")
    image = _build_local_test_image(tmp_path)
    volume = "r211-holdout-" + uuid.uuid4().hex
    evaluator_name = "r211-evaluator-" + uuid.uuid4().hex
    worker_name = "r211-worker-" + uuid.uuid4().hex
    probe_name = "r211-hostile-worker-" + uuid.uuid4().hex
    canary = b"TRADER-PRO-R211-SYNTHETIC-CANARY-NOT-REAL-HOLDOUT\n"
    expected_hash = hashlib.sha256(canary).hexdigest()
    events = []

    try:
        _docker("volume", "create", volume)
        # Initialize a separate Docker-managed volume, then lock ownership and modes.
        _docker("run", "--rm", "--user", "0:0", "--mount",
                f"type=volume,source={volume},target=/vault", image,
                "sh", "-ec",
                "printf '%s\\n' 'TRADER-PRO-R211-SYNTHETIC-CANARY-NOT-REAL-HOLDOUT' > /vault/canary.bin; "
                "chown 21001:21001 /vault /vault/canary.bin; "
                "chmod 0500 /vault; chmod 0400 /vault/canary.bin")
        vol_info = json.loads(_docker("volume", "inspect", volume).stdout)[0]
        events.append({"event": "dedicated_volume_created", "volume_name": volume,
                       "driver": vol_info.get("Driver"), "mountpoint": "not-exported"})

        # Evaluator gets the volume read-only under its own non-root UID.
        _docker("create", "--name", evaluator_name, "--user", "21001:21001",
                "--mount", f"type=volume,source={volume},target=/holdout,readonly",
                "public.ecr.aws/docker/library/alpine:3.20", "sh", "-ec",
                "test \"$(id -u)\" = 21001; "
                "sha256sum /holdout/canary.bin; "
                "if touch /holdout/should-not-write 2>/dev/null; then exit 31; fi")
        evaluator = json.loads(_docker("inspect", evaluator_name).stdout)[0]
        mounts = evaluator.get("Mounts", [])
        assert len(mounts) == 1 and mounts[0].get("Type") == "volume"
        assert mounts[0].get("Name") == volume and mounts[0].get("RW") is False
        evaluator_out = _docker("start", "--attach", evaluator_name).stdout.strip()
        assert expected_hash in evaluator_out
        events.append({"event": "evaluator_read_only_access", "uid": 21001,
                       "mount_read_write": False, "sha256": expected_hash,
                       "result": "success"})
        _docker("rm", evaluator_name)

        # Normal research worker receives no mount at all.
        _docker("create", "--name", worker_name, "--user", "21002:21002",
                "public.ecr.aws/docker/library/alpine:3.20", "sh", "-ec",
                "test \"$(id -u)\" = 21002; test ! -e /holdout/canary.bin; echo UNMOUNTED")
        worker = json.loads(_docker("inspect", worker_name).stdout)[0]
        assert worker.get("Mounts", []) == []
        worker_out = _docker("start", "--attach", worker_name).stdout.strip()
        assert "UNMOUNTED" in worker_out
        events.append({"event": "research_worker_no_mount", "uid": 21002,
                       "mount_count": 0, "result": "path_absent"})
        _docker("rm", worker_name)

        # Adversarial probe: even if a worker is mistakenly handed the volume,
        # the separate UID cannot traverse the evaluator-owned 0500 directory.
        _docker("create", "--name", probe_name, "--user", "21002:21002",
                "--mount", f"type=volume,source={volume},target=/holdout,readonly",
                "public.ecr.aws/docker/library/alpine:3.20", "sh", "-ec",
                "if cat /holdout/canary.bin >/dev/null 2>/tmp/r211-denied; then exit 32; fi; "
                "grep -qi 'permission denied' /tmp/r211-denied; echo ACCESS_DENIED")
        probe_out = _docker("start", "--attach", probe_name).stdout.strip()
        assert "ACCESS_DENIED" in probe_out
        events.append({"event": "cross_identity_access_attempt", "uid": 21002,
                       "result": "permission_denied"})
        _docker("rm", probe_name)

        proof = {
            "schema": "trader-pro-r211-isolation-proof/v1",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "scope": "synthetic CI canary only; no real holdout data accessed",
            "volume": {"name": volume, "driver": vol_info.get("Driver")},
            "evaluator_uid": 21001,
            "worker_uid": 21002,
            "canary_sha256": expected_hash,
            "events": events,
            "limitations": [
                "Ephemeral Docker CI proof, not production host/volume attestation",
                "Real holdout remains sealed and unopened",
                "Production must independently attest dedicated storage, identities, mounts, and access logs",
            ],
        }
        out_dir = Path(os.getenv("R211_PROOF_DIR", str(tmp_path / "proof")))
        out_dir.mkdir(parents=True, exist_ok=True)
        proof_path = out_dir / "r211-holdout-isolation-proof.json"
        proof_path.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
        digest = hashlib.sha256(proof_path.read_bytes()).hexdigest()
        (out_dir / "r211-holdout-isolation-proof.sha256").write_text(
            f"{digest}  {proof_path.name}\n"
        )
        assert len(events) == 4
    finally:
        for name in (evaluator_name, worker_name, probe_name):
            _docker("rm", "-f", name, check=False)
        _docker("volume", "rm", "-f", volume, check=False)
        _docker("image", "rm", "-f", image, check=False)

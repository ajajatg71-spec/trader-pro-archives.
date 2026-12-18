#!/usr/bin/env python3
"""Read-only, secret-free attestation of Trader Pro containers on the deployment host."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
from typing import Any

PREFIX = "trader-pro-"
APP_CONTAINERS = {
    "trader-pro-app", "trader-pro-customer", "trader-pro-customer-paper-worker",
    "trader-pro-customer-email-worker",
}
HOLDOUT = "/var/lib/trader-pro-holdout"


def _run(command: list[str], runner=subprocess.run) -> str:
    return runner(command, check=True, capture_output=True, text=True).stdout


def effective_ids(status: str) -> tuple[int, int]:
    fields = {}
    for line in status.splitlines():
        if line.startswith(("Uid:", "Gid:")):
            key, raw = line.split(":", 1)
            fields[key] = [int(x) for x in raw.split()]
    if any(key not in fields or len(fields[key]) < 2 for key in ("Uid", "Gid")):
        raise ValueError("effective process identity unavailable")
    return fields["Uid"][1], fields["Gid"][1]


def mount_points(mountinfo: str) -> list[str]:
    return sorted({
        line.split()[4].replace("\\040", " ")
        for line in mountinfo.splitlines() if len(line.split()) >= 5
    })


def attest(*, runner=subprocess.run, proc_root: Path = Path("/proc")) -> dict[str, Any]:
    names = [x for x in _run(["docker", "ps", "-a", "--format", "{{.Names}}"], runner).splitlines()
             if x.startswith(PREFIX)]
    if not names:
        raise RuntimeError("no Trader Pro containers found")
    records = json.loads(_run(["docker", "inspect", *names], runner))
    if not isinstance(records, list) or len(records) != len(names):
        raise RuntimeError("incomplete Docker inspection")
    failures, owners, containers = [], [], []
    for item in records:
        name = str(item.get("Name", "")).lstrip("/")
        state, config, host = item.get("State") or {}, item.get("Config") or {}, item.get("HostConfig") or {}
        pid, running = int(state.get("Pid") or 0), bool(state.get("Running"))
        uid = gid = None
        namespace = None
        visible = False
        if running and pid > 0:
            proc = proc_root / str(pid)
            try:
                uid, gid = effective_ids((proc / "status").read_text())
                namespace = os.readlink(proc / "ns/mnt")
                visible = HOLDOUT in mount_points((proc / "mountinfo").read_text())
            except (OSError, ValueError):
                failures.append(f"{name}:process_attestation_unavailable")
        else:
            failures.append(f"{name}:not_running")
        mounts = []
        for mount in item.get("Mounts") or []:
            destination = str(mount.get("Destination", ""))
            source = str(mount.get("Source", ""))
            readonly = not bool(mount.get("RW", True))
            mounts.append({"destination": destination, "read_only": readonly,
                           "source_fingerprint": hashlib.sha256(source.encode()).hexdigest()[:16] if source else None})
            if destination == HOLDOUT:
                owners.append(name)
                if name != "trader-pro-holdout-evaluator" or not readonly:
                    failures.append(f"{name}:unauthorized_or_writable_holdout_mount")
        configured_user = str(config.get("User") or "")
        readonly_root = bool(host.get("ReadonlyRootfs"))
        if name in APP_CONTAINERS:
            if not configured_user or configured_user in {"0", "root", "0:0", "root:root"}:
                failures.append(f"{name}:unsafe_configured_user")
            if uid == 0 or gid == 0:
                failures.append(f"{name}:effective_process_is_root")
            if not readonly_root:
                failures.append(f"{name}:rootfs_not_read_only")
        if visible and name != "trader-pro-holdout-evaluator":
            failures.append(f"{name}:holdout_visible_in_mount_namespace")
        containers.append({
            "name": name, "running": running, "configured_user": configured_user or None,
            "effective_uid": uid, "effective_gid": gid, "mount_namespace": namespace,
            "readonly_rootfs": readonly_root, "mounts": mounts, "holdout_visible": visible,
        })
    return {
        "schema": "trader-pro-host-attestation-v1",
        "containers": sorted(containers, key=lambda x: x["name"]),
        "holdout_mount_owners": sorted(owners),
        "holdout_status": "mounted_read_only_for_evaluator" if owners == ["trader-pro-holdout-evaluator"] else "not_attested",
        "failures": sorted(set(failures)), "passed": not failures,
        "scope": "host observation only; no environment, command lines, secrets, DSNs or logs collected",
    }


if __name__ == "__main__":
    try:
        report = attest()
    except Exception as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__}, sort_keys=True))
        raise SystemExit(2)
    print(json.dumps(report, sort_keys=True, indent=2))
    raise SystemExit(0 if report["passed"] else 1)

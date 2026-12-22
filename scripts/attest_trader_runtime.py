#!/usr/bin/env python3
"""Read-only, secret-free attestation of Trader Pro containers on the deployment host."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any

PREFIX = "trader-pro-"
APP_CONTAINERS = {
    "trader-pro-app", "trader-pro-customer", "trader-pro-customer-paper-worker",
    "trader-pro-customer-email-worker",
}
HOLDOUT_EVALUATOR = "trader-pro-holdout-evaluator"
HOLDOUT = "/var/lib/trader-pro-holdout"
_VOLUME_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")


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
    # Linux /proc/<pid>/mountinfo escapes whitespace and backslashes in fields.
    def decode(value: str) -> str:
        return (value.replace("\\040", " ").replace("\\011", "\t")
                .replace("\\012", "\n").replace("\\134", "\\\\"))
    return sorted({
        decode(line.split()[4])
        for line in mountinfo.splitlines() if len(line.split()) >= 5
    })


def audit_holdout_mounts(
    records: list[dict[str, Any]], *, expected_volume_name: str,
    expected_volume_source: str | None = None,
) -> tuple[list[str], dict[str, bool], list[str]]:
    """Prove the named Docker volume is mounted read-only by the evaluator only.

    Volume identity is checked independently of its in-container destination, so
    mounting the same volume under an unexpected path cannot evade the audit.
    """
    if not isinstance(expected_volume_name, str) or not _VOLUME_NAME_RE.fullmatch(expected_volume_name):
        raise ValueError("a valid expected holdout Docker volume name is required")
    owners: list[str] = []
    visible: dict[str, bool] = {}
    failures: list[str] = []
    evaluator_mounts = 0

    for item in records:
        name = str(item.get("Name", "")).lstrip("/")
        matches = []
        for mount in item.get("Mounts") or []:
            mount_name = str(mount.get("Name") or "")
            destination = str(mount.get("Destination") or "")
            is_expected_volume = mount.get("Type") == "volume" and mount_name == expected_volume_name
            is_holdout_destination = destination == HOLDOUT
            mount_source = str(mount.get("Source") or "")
            source_is_holdout = False
            if expected_volume_source and mount_source:
                expected_root = Path(os.path.realpath(expected_volume_source))
                observed_source = Path(os.path.realpath(mount_source))
                source_is_holdout = observed_source == expected_root or expected_root in observed_source.parents
            if is_expected_volume or is_holdout_destination or source_is_holdout:
                matches.append(mount)
        visible[name] = bool(matches)

        for mount in matches:
            mount_name = str(mount.get("Name") or "")
            destination = str(mount.get("Destination") or "")
            is_expected_volume = mount.get("Type") == "volume" and mount_name == expected_volume_name
            mount_source = str(mount.get("Source") or "")
            source_is_holdout = False
            if expected_volume_source and mount_source:
                expected_root = Path(os.path.realpath(expected_volume_source))
                observed_source = Path(os.path.realpath(mount_source))
                source_is_holdout = observed_source == expected_root or expected_root in observed_source.parents
            if name != HOLDOUT_EVALUATOR:
                failures.append(f"{name}:holdout_volume_visible_outside_evaluator")
            if is_expected_volume or source_is_holdout:
                owners.append(name)
                if not is_expected_volume:
                    failures.append(f"{name}:holdout_source_exposed_as_non_volume_mount")
                if name == HOLDOUT_EVALUATOR:
                    evaluator_mounts += 1
                if not bool(mount.get("RW", True)):
                    pass
                else:
                    failures.append(f"{name}:holdout_volume_is_writable")
                if destination != HOLDOUT:
                    failures.append(f"{name}:holdout_volume_at_unexpected_destination")
            elif destination == HOLDOUT:
                failures.append(f"{name}:holdout_destination_is_not_expected_named_volume")

    if evaluator_mounts != 1:
        failures.append("holdout_evaluator:expected_exactly_one_named_volume_mount")
    if HOLDOUT_EVALUATOR not in {str(x.get("Name", "")).lstrip("/") for x in records}:
        failures.append("holdout_evaluator:container_not_found")
    return sorted(set(owners)), visible, sorted(set(failures))


def attest(
    *, runner=subprocess.run, proc_root: Path = Path("/proc"),
    expected_holdout_volume: str | None = None,
) -> dict[str, Any]:
    volume_name = expected_holdout_volume or os.environ.get("TRADER_PRO_HOLDOUT_VOLUME_NAME", "")
    if not isinstance(volume_name, str) or not _VOLUME_NAME_RE.fullmatch(volume_name):
        raise ValueError("TRADER_PRO_HOLDOUT_VOLUME_NAME must name the dedicated Docker volume")
    names = [x for x in _run(["docker", "ps", "-a", "--format", "{{.Names}}"], runner).splitlines()
             if x.startswith(PREFIX)]
    if not names:
        raise RuntimeError("no Trader Pro containers found")
    volume_source = _run(
        ["docker", "volume", "inspect", "--format", "{{.Mountpoint}}", volume_name], runner,
    ).strip()
    if not volume_source or not Path(volume_source).is_absolute():
        raise RuntimeError("dedicated holdout Docker volume source is unavailable")
    records = json.loads(_run(["docker", "inspect", *names], runner))
    if not isinstance(records, list) or len(records) != len(names):
        raise RuntimeError("incomplete Docker inspection")
    owners, holdout_visible_by_name, failures = audit_holdout_mounts(
        records, expected_volume_name=volume_name, expected_volume_source=volume_source,
    )
    containers = []
    evaluator_namespace = None
    app_namespaces: dict[str, str] = {}
    for item in records:
        name = str(item.get("Name", "")).lstrip("/")
        state, config, host = item.get("State") or {}, item.get("Config") or {}, item.get("HostConfig") or {}
        pid, running = int(state.get("Pid") or 0), bool(state.get("Running"))
        uid = gid = None
        namespace = None
        if running and pid > 0:
            proc = proc_root / str(pid)
            try:
                uid, gid = effective_ids((proc / "status").read_text())
                namespace = os.readlink(proc / "ns/mnt")
                observed_mount_points = mount_points((proc / "mountinfo").read_text())
                if name == HOLDOUT_EVALUATOR:
                    evaluator_namespace = namespace
                    if HOLDOUT not in observed_mount_points:
                        failures.append("holdout_evaluator:holdout_mount_missing_from_process_mountinfo")
                elif name in APP_CONTAINERS:
                    app_namespaces[name] = namespace
                    if HOLDOUT in observed_mount_points:
                        failures.append(f"{name}:holdout_path_visible_in_process_mountinfo")
            except (OSError, ValueError):
                failures.append(f"{name}:process_attestation_unavailable")
        else:
            failures.append(f"{name}:not_running")
        mounts = []
        for mount in item.get("Mounts") or []:
            source = str(mount.get("Source", ""))
            mounts.append({
                "destination": str(mount.get("Destination", "")),
                "type": str(mount.get("Type", "")),
                "volume_name": str(mount.get("Name") or "") or None,
                "read_only": not bool(mount.get("RW", True)),
                "source_fingerprint": hashlib.sha256(source.encode()).hexdigest()[:16] if source else None,
            })
        configured_user = str(config.get("User") or "")
        readonly_root = bool(host.get("ReadonlyRootfs"))
        if name in APP_CONTAINERS:
            if not configured_user or configured_user in {"0", "root", "0:0", "root:root"}:
                failures.append(f"{name}:unsafe_configured_user")
            if uid == 0 or gid == 0:
                failures.append(f"{name}:effective_process_is_root")
            if not readonly_root:
                failures.append(f"{name}:rootfs_not_read_only")
        containers.append({
            "name": name, "running": running, "configured_user": configured_user or None,
            "effective_uid": uid, "effective_gid": gid, "mount_namespace": namespace,
            "readonly_rootfs": readonly_root, "mounts": mounts,
            "holdout_visible": holdout_visible_by_name.get(name, False),
        })
    if evaluator_namespace is not None:
        for app_name, app_namespace in app_namespaces.items():
            if app_namespace == evaluator_namespace:
                failures.append(f"{app_name}:shares_mount_namespace_with_holdout_evaluator")

    return {
        "schema": "trader-pro-host-attestation-v2",
        "expected_holdout_volume": volume_name,
        "containers": sorted(containers, key=lambda x: x["name"]),
        "holdout_mount_owners": owners,
        "holdout_status": "mounted_read_only_for_evaluator" if not failures and owners == [HOLDOUT_EVALUATOR] else "not_attested",
        "failures": sorted(set(failures)), "passed": not failures,
        "scope": "host observation only; no environment values, command lines, secrets, DSNs or logs collected",
    }


if __name__ == "__main__":
    try:
        report = attest()
    except Exception as exc:
        print(json.dumps({"passed": False, "error": type(exc).__name__}, sort_keys=True))
        raise SystemExit(2)
    print(json.dumps(report, sort_keys=True, indent=2))
    raise SystemExit(0 if report["passed"] else 1)

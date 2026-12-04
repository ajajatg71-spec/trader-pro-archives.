#!/usr/bin/env bash
set -Eeuo pipefail

# R211 Linux kernel mount-namespace proof. Synthetic bytes only.
if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run this test through sudo/root" >&2
  exit 2
fi
for cmd in unshare mount umount runuser useradd getent sha256sum python3; do
  command -v "$cmd" >/dev/null || { echo "Missing required command: $cmd" >&2; exit 2; }
done

EVAL_UID=21001
WORKER_UID=21002
EVAL_USER=r211_eval
WORKER_USER=r211_worker
ROOT="$(mktemp -d /var/tmp/r211-linux-isolation.XXXXXX)"
PROOF_DIR="${R211_PROOF_DIR:-r211-linux-proof}"
CANARY='TRADER-PRO-R211-LINUX-NAMESPACE-CANARY-NOT-REAL-HOLDOUT'
EXPECTED="$(printf '%s\n' "$CANARY" | sha256sum | awk '{print $1}')"
mkdir -p "$ROOT/vault" "$PROOF_DIR"
chmod 0711 "$ROOT"
chmod 0700 "$ROOT/vault"

cleanup() {
  rm -rf "$ROOT"
  # Dedicated fixed test UIDs/names are removed only if this run created them.
  if [[ "${CREATED_EVAL:-0}" == 1 ]]; then userdel "$EVAL_USER" 2>/dev/null || true; fi
  if [[ "${CREATED_WORKER:-0}" == 1 ]]; then userdel "$WORKER_USER" 2>/dev/null || true; fi
}
trap cleanup EXIT

if getent passwd "$EVAL_UID" >/dev/null; then
  echo "UID $EVAL_UID already allocated; refusing to reuse identity" >&2; exit 3
fi
if getent passwd "$WORKER_UID" >/dev/null; then
  echo "UID $WORKER_UID already allocated; refusing to reuse identity" >&2; exit 3
fi
useradd --user-group --uid "$EVAL_UID" --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$EVAL_USER"
CREATED_EVAL=1
useradd --user-group --uid "$WORKER_UID" --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$WORKER_USER"
CREATED_WORKER=1

# The tmpfs is mounted only in this child mount namespace. It disappears when
# the namespace exits; the host/worker namespace must never see this mount.
unshare --mount --propagation private bash -Eeuo pipefail -c '
  ROOT="$1"; EVAL_UID="$2"; WORKER_UID="$3"; EVAL_USER="$6"; WORKER_USER="$7"; CANARY="$4"; EXPECTED="$5"
  mount -t tmpfs -o size=8m,nosuid,nodev,noexec,mode=0700 tmpfs "$ROOT/vault"
  chown "$EVAL_UID:$EVAL_UID" "$ROOT/vault"
  chmod 0500 "$ROOT/vault"
  printf "%s\n" "$CANARY" > "$ROOT/vault/canary.bin"
  chown "$EVAL_UID:$EVAL_UID" "$ROOT/vault/canary.bin"
  chmod 0400 "$ROOT/vault/canary.bin"

  grep -F " $ROOT/vault " /proc/self/mountinfo >/dev/null
  mount_line="$(grep -F " $ROOT/vault " /proc/self/mountinfo)"
  printf "%s\n" "$mount_line" | grep -q " - tmpfs "

  actual="$(runuser -u "$EVAL_USER" -- sha256sum "$ROOT/vault/canary.bin" | awk "{print \$1}")"
  test "$actual" = "$EXPECTED"
  if runuser -u "$EVAL_USER" -- touch "$ROOT/vault/evaluator-write-must-fail" 2>/dev/null; then
    echo "Evaluator unexpectedly wrote to read-only-by-mode vault" >&2; exit 20
  fi
  if runuser -u "$WORKER_USER" -- cat "$ROOT/vault/canary.bin" >/dev/null 2>&1; then
    echo "Cross-identity worker read unexpectedly succeeded" >&2; exit 21
  fi
  echo "NAMESPACE_EVALUATOR_READ_OK"
  echo "NAMESPACE_EVALUATOR_WRITE_DENIED"
  echo "NAMESPACE_WORKER_READ_DENIED"
  echo "NAMESPACE_TMPFS_MOUNT_CONFIRMED"
' _ "$ROOT" "$EVAL_UID" "$WORKER_UID" "$CANARY" "$EXPECTED" "$EVAL_USER" "$WORKER_USER"

# Back in the host mount namespace: the exact tmpfs mount must be absent.
if grep -F " $ROOT/vault " /proc/self/mountinfo >/dev/null; then
  echo "Vault mount leaked into worker/host mount namespace" >&2; exit 22
fi
if runuser -u "$WORKER_USER" -- cat "$ROOT/vault/canary.bin" >/dev/null 2>&1; then
  echo "Host-namespace worker unexpectedly read vault canary" >&2; exit 23
fi
echo "HOST_WORKER_NAMESPACE_HAS_NO_VAULT_MOUNT"
echo "HOST_WORKER_READ_DENIED"

python3 - "$PROOF_DIR" "$EXPECTED" "$ROOT" <<'PY'
import hashlib, json, pathlib, sys
out = pathlib.Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
digest, mountpoint = sys.argv[2], sys.argv[3] + "/vault"
proof = {
  "schema": "trader-pro-r211-linux-mount-namespace-proof/v1",
  "scope": "ephemeral GitHub Linux runner; synthetic canary only",
  "mount_type": "tmpfs",
  "mount_namespace": "private unshare --mount",
  "evaluator_uid": 21001,
  "worker_uid": 21002,
  "canary_sha256": digest,
  "checks": {
    "evaluator_read": "passed",
    "evaluator_write_denied": "passed",
    "worker_read_denied_inside_vault_namespace": "passed",
    "worker_mount_absent_in_host_namespace": "passed",
    "worker_read_denied_in_host_namespace": "passed"
  },
  "mountpoint": mountpoint,
  "limitations": [
    "Ephemeral CI host proof, not production host attestation",
    "No real holdout dataset was accessed",
    "Production volume and service mount namespaces still require deployment audit"
  ]
}
p = out / "r211-linux-mount-namespace-proof.json"
p.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n")
h = hashlib.sha256(p.read_bytes()).hexdigest()
(out / "r211-linux-mount-namespace-proof.sha256").write_text(f"{h}  {p.name}\n")
print("PROOF_SHA256=" + h)
PY

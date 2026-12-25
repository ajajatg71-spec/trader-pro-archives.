from scripts.attest_trader_runtime import audit_holdout_mounts, effective_ids, mount_points

VOLUME = "trader-pro-final-holdout"


def test_effective_ids_uses_second_uid_and_gid_columns():
    status = "Name:\ttest\nUid:\t1000\t10001\t1000\t10001\nGid:\t1000\t10002\t1000\t10002\n"
    assert effective_ids(status) == (10001, 10002)


def test_mount_points_decode_escaped_spaces():
    raw = "36 25 0:32 / /var/lib/trader\\040pro rw,relatime - ext4 /dev/x rw\n"
    assert mount_points(raw) == ["/var/lib/trader pro"]


def _records(worker_mounts=None, evaluator_mounts=None):
    return [
        {"Name": "/trader-pro-customer-paper-worker", "Mounts": worker_mounts or []},
        {"Name": "/trader-pro-holdout-evaluator", "Mounts": evaluator_mounts or [{
            "Type": "volume", "Name": VOLUME, "Destination": "/var/lib/trader-pro-holdout", "RW": False,
        }]},
    ]


def test_holdout_volume_identity_is_accepted_only_for_readonly_evaluator():
    owners, visible, failures = audit_holdout_mounts(_records(), expected_volume_name=VOLUME)
    assert owners == ["trader-pro-holdout-evaluator"]
    assert visible == {"trader-pro-customer-paper-worker": False, "trader-pro-holdout-evaluator": True}
    assert failures == []


def test_holdout_volume_mounted_under_alternate_worker_path_is_detected():
    records = _records(worker_mounts=[{
        "Type": "volume", "Name": VOLUME, "Destination": "/mnt/cache", "RW": False,
    }])
    owners, visible, failures = audit_holdout_mounts(records, expected_volume_name=VOLUME)
    assert visible["trader-pro-customer-paper-worker"] is True
    assert "trader-pro-customer-paper-worker:holdout_volume_visible_outside_evaluator" in failures


def test_holdout_evaluator_mount_must_be_readonly_and_at_expected_destination():
    records = _records(evaluator_mounts=[{
        "Type": "volume", "Name": VOLUME, "Destination": "/mnt/holdout", "RW": True,
    }])
    _, _, failures = audit_holdout_mounts(records, expected_volume_name=VOLUME)
    assert "trader-pro-holdout-evaluator:holdout_volume_is_writable" in failures
    assert "trader-pro-holdout-evaluator:holdout_volume_at_unexpected_destination" in failures


def test_bind_mount_at_holdout_path_is_not_accepted_as_named_volume():
    records = _records(evaluator_mounts=[{
        "Type": "bind", "Name": "", "Destination": "/var/lib/trader-pro-holdout", "RW": False,
    }])
    _, _, failures = audit_holdout_mounts(records, expected_volume_name=VOLUME)
    assert "trader-pro-holdout-evaluator:holdout_destination_is_not_expected_named_volume" in failures
    assert "holdout_evaluator:expected_exactly_one_named_volume_mount" in failures


def test_missing_or_invalid_expected_volume_name_fails_closed():
    import pytest
    with pytest.raises(ValueError):
        audit_holdout_mounts(_records(), expected_volume_name="../not-a-volume")


def test_holdout_volume_bind_alias_by_host_source_is_detected():
    volume_source = "/var/lib/docker/volumes/trader-pro-final-holdout/_data"
    records = _records(worker_mounts=[{
        "Type": "bind", "Name": "", "Source": volume_source + "/partition",
        "Destination": "/mnt/private-data", "RW": False,
    }])
    _, visible, failures = audit_holdout_mounts(
        records, expected_volume_name=VOLUME, expected_volume_source=volume_source,
    )
    assert visible["trader-pro-customer-paper-worker"] is True
    assert "trader-pro-customer-paper-worker:holdout_volume_visible_outside_evaluator" in failures
    assert "trader-pro-customer-paper-worker:holdout_source_exposed_as_non_volume_mount" in failures


def test_missing_evaluator_container_fails_closed():
    records = [{"Name": "/trader-pro-customer-paper-worker", "Mounts": []}]
    _, _, failures = audit_holdout_mounts(records, expected_volume_name=VOLUME)
    assert "holdout_evaluator:container_not_found" in failures
    assert "holdout_evaluator:expected_exactly_one_named_volume_mount" in failures


def test_duplicate_holdout_mounts_on_evaluator_fail_closed():
    mount = {
        "Type": "volume", "Name": VOLUME,
        "Destination": "/var/lib/trader-pro-holdout", "RW": False,
    }
    records = _records(evaluator_mounts=[mount, {**mount, "Destination": "/mnt/second-copy"}])
    _, _, failures = audit_holdout_mounts(records, expected_volume_name=VOLUME)
    assert "holdout_evaluator:expected_exactly_one_named_volume_mount" in failures

from scripts.attest_trader_runtime import effective_ids, mount_points


def test_effective_ids_uses_second_uid_and_gid_columns():
    status = "Name:\ttest\nUid:\t1000\t10001\t1000\t10001\nGid:\t1000\t10002\t1000\t10002\n"
    assert effective_ids(status) == (10001, 10002)


def test_mount_points_decode_escaped_spaces():
    raw = "36 25 0:32 / /var/lib/trader\\040pro rw,relatime - ext4 /dev/x rw\n"
    assert mount_points(raw) == ["/var/lib/trader pro"]

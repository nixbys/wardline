"""Object store backup and restore (scripts/backup.sh, scripts/restore.sh): every object
round-trips by key, and a key cannot write outside the backup directory."""

from __future__ import annotations

import boto3
import pytest
from moto import mock_aws

from wardline.storage.blobstore import export_bucket, import_bucket


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="src")
        client.create_bucket(Bucket="dst")
        yield client


def test_objects_round_trip_by_key(s3, tmp_path):
    s3.put_object(Bucket="src", Key="wikipedia/airbnb.html", Body=b"<html>a</html>")
    s3.put_object(Bucket="src", Key="wikipedia/airbnb.html.provenance.json", Body=b"{}")
    s3.put_object(Bucket="src", Key="top.txt", Body=b"t")

    assert export_bucket(s3, "src", tmp_path) == 3
    assert (tmp_path / "wikipedia" / "airbnb.html").read_bytes() == b"<html>a</html>"

    assert import_bucket(s3, "dst", tmp_path) == 3
    keys = sorted(o["Key"] for o in s3.list_objects_v2(Bucket="dst")["Contents"])
    assert keys == ["top.txt", "wikipedia/airbnb.html", "wikipedia/airbnb.html.provenance.json"]
    assert s3.get_object(Bucket="dst", Key="top.txt")["Body"].read() == b"t"


def test_a_key_cannot_escape_the_backup_directory(s3, tmp_path):
    s3.put_object(Bucket="src", Key="../outside.txt", Body=b"x")
    with pytest.raises(ValueError):
        export_bucket(s3, "src", tmp_path / "backup")
    assert not (tmp_path / "outside.txt").exists()


def test_an_empty_bucket_exports_nothing(s3, tmp_path):
    assert export_bucket(s3, "src", tmp_path) == 0

"""LocalStack AWS helpers (KMS key resolution, S3 blob accounting)."""
import os

import boto3
from botocore.config import Config
from django.conf import settings

_BOTO = Config(retries={"max_attempts": 2}, connect_timeout=5, read_timeout=15)
# Dev KMS alias to resolve when kms_key_id is "auto". Set KMS_DEV_ALIAS for your env.
_DEV_KMS_ALIAS = os.environ.get("KMS_DEV_ALIAS", "alias/backup-dev")


def _client(service):
    return boto3.client(
        service,
        endpoint_url=settings.LOCALSTACK_URL,
        region_name="us-east-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
        config=_BOTO,
    )


def resolve_kms_key_id(configured):
    """Return a usable KMS key ARN. 'auto' → resolve the dev alias to its key ARN."""
    if configured and configured != "auto":
        return configured
    kms = _client("kms")
    for a in kms.list_aliases().get("Aliases", []):
        if a.get("AliasName") == _DEV_KMS_ALIAS and a.get("TargetKeyId"):
            return f"arn:aws:kms:us-east-1:000000000000:key/{a['TargetKeyId']}"
    # Fallback: the alias ARN (KMS accepts it for GenerateDataKey).
    return f"arn:aws:kms:us-east-1:000000000000:{_DEV_KMS_ALIAS}"


def repo_blob_stats(repo_bucket, restore_point_id):
    """Count + total bytes of .enc blobs for a restore point in the repo bucket."""
    bucket = repo_bucket.replace("s3://", "").split("/")[0]
    s3 = _client("s3")
    n, total = 0, 0
    try:
        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=bucket):
            for obj in page.get("Contents", []):
                key = obj["Key"]
                if restore_point_id in key and key.endswith(".enc"):
                    n += 1
                    total += obj["Size"]
    except Exception:
        return {"blob_count": None, "blob_bytes": None}
    return {"blob_count": n, "blob_bytes": total}

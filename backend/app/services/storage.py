from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import settings

logger = logging.getLogger(__name__)


def upload_to_object_storage_if_configured(local_path: Path, object_key: str, content_type: str = "video/mp4") -> str:
    """
    If S3-compatible storage is configured via env vars, upload file and return its public HTTPS URL.
    Otherwise return local PUBLIC_BASE_URL media route.
    """
    if settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key:
        try:
            import boto3

            kwargs = {
                "aws_access_key_id": settings.s3_access_key_id,
                "aws_secret_access_key": settings.s3_secret_access_key,
                "region_name": settings.s3_region,
            }
            if settings.s3_endpoint_url:
                kwargs["endpoint_url"] = settings.s3_endpoint_url
            s3 = boto3.client("s3", **kwargs)
            s3.upload_file(
                str(local_path),
                settings.s3_bucket,
                object_key,
                ExtraArgs={"ContentType": content_type},
            )
            if settings.s3_endpoint_url:
                return f"{settings.s3_endpoint_url.rstrip('/')}/{settings.s3_bucket}/{object_key}"
            return f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/{object_key}"
        except Exception as exc:
            logger.warning("S3 upload failed, falling back to local URL: %s", exc)
    return f"{settings.public_base_url.rstrip('/')}/api/media/{object_key}"

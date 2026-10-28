import logging
import uuid
from functools import lru_cache

from django.conf import settings

logger = logging.getLogger(__name__)

ALLOWED_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


def is_configured():
    return bool(settings.AWS_STORAGE_BUCKET_NAME)


@lru_cache(maxsize=1)
def _client():
    import boto3  # imported lazily so the app (and tests) work without boto3 installed

    kwargs = {}
    if settings.AWS_S3_REGION_NAME:
        kwargs["region_name"] = settings.AWS_S3_REGION_NAME
    if settings.AWS_S3_ENDPOINT_URL:
        kwargs["endpoint_url"] = settings.AWS_S3_ENDPOINT_URL
    return boto3.client("s3", **kwargs)


def cover_prefix(event):
    return f"covers/{event.organization_id}/{event.pk}/"


def presign_cover_upload(event, content_type):
    """Presigned POST limited to one image type and COVER_MAX_BYTES, valid for 5 minutes."""
    key = f"{cover_prefix(event)}{uuid.uuid4().hex}.{ALLOWED_TYPES[content_type]}"
    post = _client().generate_presigned_post(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, settings.COVER_MAX_BYTES]],
        ExpiresIn=300,
    )
    return {"key": key, "upload": post}


def cover_url(key):
    """Short-lived signed GET URL for the admin UI; None when unset or S3 is not configured."""
    if not key or not is_configured():
        return None
    try:
        return _client().generate_presigned_url(
            "get_object", Params={"Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": key}, ExpiresIn=3600
        )
    except Exception:
        logger.warning("Could not sign cover image URL", exc_info=True)
        return None


def presign_upload(key, content_type, max_bytes):
    """Presigned POST for a private attendee upload (valid 10 minutes, size-limited, type-pinned)."""
    return _client().generate_presigned_post(
        Bucket=settings.AWS_STORAGE_BUCKET_NAME,
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, max_bytes]],
        ExpiresIn=600,
    )


def object_exists(key):
    try:
        _client().head_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key)
        return True
    except Exception:
        logger.warning("Uploaded object not found: %s", key)
        return False


def upload_file(key, path, content_type):
    _client().upload_file(
        path, settings.AWS_STORAGE_BUCKET_NAME, key,
        ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"},
    )


def presign_download(key, filename, expires=300):
    return _client().generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.AWS_STORAGE_BUCKET_NAME, "Key": key,
            "ResponseContentDisposition": f'attachment; filename="{filename}"',
        },
        ExpiresIn=expires,
    )


def delete_key(key):
    _client().delete_object(Bucket=settings.AWS_STORAGE_BUCKET_NAME, Key=key)

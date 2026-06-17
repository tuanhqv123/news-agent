"""Media hosting via a free image-upload API (no MinIO).

We re-host source images to a free public image host so the frontend doesn't
hot-link third-party servers. Default provider is catbox.moe's anonymous
``urlupload`` endpoint (no API key, accepts a source URL directly). If upload
fails — or the provider is set to ``none`` — we fall back to the original image
URL so media always renders.

Each successful (re)host records a ``MediaAsset`` row pointing at the public URL.
"""

from __future__ import annotations

import logging
from functools import lru_cache

import httpx

from newsagent.config import settings
from newsagent.db.models import MediaAsset, MediaKind
from newsagent.db.session import session_scope

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(30.0, connect=10.0)
_USER_AGENT = "newsagent-media/1.0 (+https://localhost)"
_CATBOX_API = "https://catbox.moe/user/api.php"
_IMGBB_API = "https://api.imgbb.com/1/upload"
_FREEIMAGE_API = "https://freeimage.host/api/1/upload"


def ensure_bucket() -> None:
    """No-op retained for backward compatibility (no object store anymore)."""
    return None


# URL fragments that signal a non-article image (icons, logos, UI chrome, etc.)
_JUNK_TOKENS = (
    "/icons/", "/icon/", "icon-", "-icon", "favicon", "/logo", "logo.", "-logo",
    "sprite", "placeholder", "avatar", "app-store", "appstore", "play.google",
    "playstore", "storelink", "badge", "watch-light", "arrow", "social",
    "/share", "pixel", "spacer", "blank.", "1x1",
)
_JUNK_EXT = (".svg", ".ico", ".gif")


def _looks_like_photo(url: str) -> bool:
    """Heuristic: keep real article photos, drop icons/logos/SVG/UI chrome that
    freeimage rejects (Invalid file type) and that make bad hero images."""
    u = url.lower().split("?", 1)[0]
    if u.endswith(_JUNK_EXT):
        return False
    return not any(tok in url.lower() for tok in _JUNK_TOKENS)


_MAX_BYTES = 15 * 1024 * 1024
_EXT_BY_TYPE = {
    "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/gif": ".gif",
    "image/webp": ".webp", "image/avif": ".avif", "image/svg+xml": ".svg",
}


@lru_cache(maxsize=1)
def _r2_client():
    import boto3
    from botocore.client import Config as BotoConfig

    return boto3.client(
        "s3",
        endpoint_url=f"https://{settings.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=settings.r2_access_key_id,
        aws_secret_access_key=settings.r2_secret_access_key,
        region_name="auto",
        config=BotoConfig(signature_version="s3v4"),
    )


def _upload_r2(image_url: str) -> str | None:
    """Download the image and re-host it to Cloudflare R2; return its public URL."""
    if not (settings.r2_account_id and settings.r2_access_key_id and settings.r2_public_url):
        return None
    import hashlib

    try:
        resp = httpx.get(
            image_url, timeout=_TIMEOUT, follow_redirects=True,
            headers={"User-Agent": _USER_AGENT, "Referer": image_url},
        )
        ct = (resp.headers.get("content-type") or "").split(";")[0].strip().lower()
        if resp.status_code >= 400 or not ct.startswith("image/") or len(resp.content) > _MAX_BYTES:
            return None
        ext = _EXT_BY_TYPE.get(ct, ".jpg")
        key = hashlib.sha256(image_url.encode()).hexdigest() + ext
        client = _r2_client()
        try:
            client.head_object(Bucket=settings.r2_bucket, Key=key)  # idempotent: already there
        except Exception:  # noqa: BLE001
            client.put_object(
                Bucket=settings.r2_bucket, Key=key, Body=resp.content, ContentType=ct
            )
        return f"{settings.r2_public_url.rstrip('/')}/{key}"
    except Exception as exc:  # noqa: BLE001
        logger.info("R2 upload failed for %s: %s", image_url, exc)
        return None


def _upload_freeimage(image_url: str) -> str | None:
    """freeimage.host upload (source = image URL). Returns hosted URL or None."""
    key = settings.freeimage_api_key
    if not key:
        return None
    try:
        resp = httpx.post(
            _FREEIMAGE_API,
            data={"key": key, "action": "upload", "source": image_url, "format": "json"},
            timeout=_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
        )
        if resp.status_code == 200:
            data = resp.json()
            url = (data.get("image") or {}).get("url")
            if url:
                return url
        logger.info("freeimage upload rejected %s: %s", image_url, resp.text[:150])
    except Exception as exc:  # noqa: BLE001
        logger.info("freeimage upload failed for %s: %s", image_url, exc)
    return None


def _upload_catbox(image_url: str) -> str | None:
    """Anonymous catbox.moe URL upload (no key). Returns hosted URL or None."""
    try:
        resp = httpx.post(
            _CATBOX_API,
            data={"reqtype": "urlupload", "url": image_url},
            timeout=_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
        )
        body = (resp.text or "").strip()
        if resp.status_code == 200 and body.startswith("http"):
            return body
        logger.info("catbox upload rejected %s: %s", image_url, body[:120])
    except Exception as exc:  # noqa: BLE001
        logger.info("catbox upload failed for %s: %s", image_url, exc)
    return None


def _upload_imgbb(image_url: str) -> str | None:
    """ImgBB upload (requires IMGBB_API_KEY). Returns hosted URL or None."""
    if not settings.imgbb_api_key:
        return None
    try:
        resp = httpx.post(
            _IMGBB_API,
            data={"key": settings.imgbb_api_key, "image": image_url},
            timeout=_TIMEOUT,
            headers={"User-Agent": _USER_AGENT},
        )
        if resp.status_code == 200:
            data = resp.json()
            url = (data.get("data") or {}).get("url")
            if url:
                return url
        logger.info("imgbb upload rejected %s: %s", image_url, resp.text[:120])
    except Exception as exc:  # noqa: BLE001
        logger.info("imgbb upload failed for %s: %s", image_url, exc)
    return None


def _host_image(image_url: str) -> str:
    """Resolve a browser-loadable URL via the configured provider."""
    provider = (settings.image_host_provider or "proxy").lower()
    if provider == "r2":
        # Re-host durably to Cloudflare R2; fall back to our proxy if it fails.
        from urllib.parse import quote

        hosted = _upload_r2(image_url)
        if hosted:
            return hosted
        return f"{settings.public_api_url.rstrip('/')}/img?url={quote(image_url, safe='')}"
    if provider == "proxy":
        # No upload: serve through our own /img proxy (free, reliable, no key).
        from urllib.parse import quote

        return f"{settings.public_api_url.rstrip('/')}/img?url={quote(image_url, safe='')}"
    hosted: str | None = None
    if provider == "freeimage":
        hosted = _upload_freeimage(image_url) or _upload_catbox(image_url)
    elif provider == "imgbb":
        hosted = _upload_imgbb(image_url) or _upload_catbox(image_url)
    elif provider == "catbox":
        hosted = _upload_catbox(image_url)
    # provider == "none" (or unknown) → keep original URL
    return hosted or image_url


def rehost_image(
    original_url: str,
    *,
    source_document_id: int | None = None,
    story_id: int | None = None,
    caption: str | None = None,
    attribution: str | None = None,
) -> str | None:
    """Host ``original_url`` on a free image API, record a MediaAsset, return URL.

    Returns the public (hosted or original) URL, or ``None`` if the input is not
    a usable http(s) image URL. Never raises.
    """
    if not original_url or not original_url.lower().startswith(("http://", "https://")):
        return None
    if not _looks_like_photo(original_url):
        logger.info("skip non-photo asset %s", original_url)
        return None

    stored_url = _host_image(original_url)

    try:
        with session_scope() as db:
            db.add(
                MediaAsset(
                    source_document_id=source_document_id,
                    story_id=story_id,
                    original_url=original_url,
                    stored_url=stored_url,
                    kind=MediaKind.image,
                    caption=caption,
                    attribution=attribution,
                )
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("failed recording MediaAsset for %s: %s", original_url, exc)

    return stored_url

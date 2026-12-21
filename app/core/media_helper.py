# -*- coding: utf-8 -*-
"""
Unified image upload, automatic WebP conversion, and persistent PostgreSQL Base64 backup.
Prevents uploaded images (/static/uploads/...) from disappearing after ephemeral cloud restarts.
"""
import base64
import io
import mimetypes
import os
import uuid
from typing import BinaryIO, Optional, Tuple

from PIL import Image, ImageOps
from sqlalchemy.orm import Session

from app.models.tables import UploadedMedia


def convert_image_to_webp_bytes(
    raw_bytes: bytes,
    original_filename: Optional[str] = None,
    max_width: int = 1400,
    quality: int = 85,
) -> Tuple[bytes, str, str]:
    """
    Converts JPEG/PNG/BMP/GIF/WEBP images to optimized WebP bytes using Pillow.
    Preserves transparency (RGBA) and fixes EXIF orientation.
    Falls back to original bytes if input is not a raster image.
    """
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = ImageOps.exif_transpose(img)

        has_alpha = (
            img.mode in ("RGBA", "LA")
            or (img.mode == "P" and "transparency" in img.info)
        )
        target_mode = "RGBA" if has_alpha else "RGB"
        if img.mode != target_mode:
            img = img.convert(target_mode)

        if max_width and img.width > max_width:
            ratio = max_width / float(img.width)
            new_height = max(1, int(img.height * ratio))
            img = img.resize((max_width, new_height), Image.Resampling.LANCZOS)

        out_buf = io.BytesIO()
        img.save(out_buf, format="WEBP", quality=quality, method=6)
        return out_buf.getvalue(), ".webp", "image/webp"
    except Exception:
        ext = os.path.splitext(original_filename or "")[1].lower() or ".bin"
        guessed_mime, _ = mimetypes.guess_type(f"file{ext}")
        return raw_bytes, ext, guessed_mime or "application/octet-stream"


def _persist_to_disk_and_db(
    data_bytes: bytes,
    storage_path: str,
    mime_type: str,
    db: Optional[Session],
) -> None:
    """Writes bytes to app/static/<storage_path> and saves Base64 backup in PostgreSQL."""
    disk_path = os.path.join("app", "static", *storage_path.split("/"))
    os.makedirs(os.path.dirname(disk_path), exist_ok=True)
    with open(disk_path, "wb") as f:
        f.write(data_bytes)

    if db is not None:
        encoded = base64.b64encode(data_bytes).decode("utf-8")
        try:
            existing = (
                db.query(UploadedMedia)
                .filter(UploadedMedia.storage_path == storage_path)
                .first()
            )
            if existing:
                existing.mime_type = mime_type
                existing.data_base64 = encoded
                existing.file_size = len(data_bytes)
            else:
                db.add(
                    UploadedMedia(
                        id=uuid.uuid4(),
                        storage_path=storage_path,
                        mime_type=mime_type,
                        data_base64=encoded,
                        file_size=len(data_bytes),
                    )
                )
            db.commit()
        except Exception as db_err:
            db.rollback()
            print(f"UploadedMedia DB backup warning for {storage_path}: {db_err}")


def _build_public_url(storage_path: str, request=None, return_absolute: bool = False) -> str:
    rel_url = f"/static/{storage_path}"
    if not return_absolute or request is None:
        return rel_url

    base_url = str(request.base_url).rstrip("/")
    proto = request.headers.get("x-forwarded-proto", "").lower()
    if (proto == "https" or ".onrender.com" in base_url) and base_url.startswith("http://"):
        base_url = "https://" + base_url[len("http://"):]
    return f"{base_url}{rel_url}"


def save_uploaded_image(
    file_obj: BinaryIO,
    db: Optional[Session],
    subdir: str = "",
    prefix: str = "img",
    original_filename: Optional[str] = None,
    max_width: int = 1400,
    quality: int = 85,
    cloudinary_folder: Optional[str] = None,
    request=None,
    return_absolute: bool = False,
) -> str:
    """
    Processes an uploaded image (converting JPEG/PNG -> WebP), tries real Cloudinary
    if explicitly configured via environment variables, and persists both on local static
    disk and in PostgreSQL (uploaded_media) so images survive container restarts.
    """
    if hasattr(file_obj, "seek"):
        file_obj.seek(0)
    raw_bytes = file_obj.read()

    final_bytes, ext, mime_type = convert_image_to_webp_bytes(
        raw_bytes,
        original_filename=original_filename,
        max_width=max_width,
        quality=quality,
    )

    # Only attempt Cloudinary when explicitly configured via env vars (avoids dead fallback)
    env_cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME", "").strip()
    if cloudinary_folder and env_cloud_name and env_cloud_name != "urbrvnqi":
        try:
            from app.core.cloudinary_config import upload_image_to_cloudinary

            cloud_url = upload_image_to_cloudinary(
                io.BytesIO(final_bytes),
                folder=cloudinary_folder,
                resource_type="image",
            )
            if cloud_url:
                return cloud_url
        except Exception as cl_err:
            print(f"Cloudinary upload fallback to PostgreSQL WebP: {cl_err}")

    clean_stem = f"{prefix}_{uuid.uuid4().hex[:12]}"
    filename = f"{clean_stem}{ext}"
    clean_subdir = subdir.strip("/").strip()
    storage_path = f"uploads/{clean_subdir}/{filename}" if clean_subdir else f"uploads/{filename}"

    _persist_to_disk_and_db(final_bytes, storage_path, mime_type, db)
    return _build_public_url(storage_path, request=request, return_absolute=return_absolute)


def get_stored_media_bytes(db: Session, filepath: str) -> Optional[Tuple[bytes, str]]:
    """
    Retrieves image bytes + MIME type from PostgreSQL uploaded_media table for
    /static/uploads/<filepath> and re-materializes it onto disk if writable.
    """
    clean_rel = filepath.strip().lstrip("/")
    if not clean_rel:
        return None
    if not clean_rel.startswith("uploads/"):
        storage_path = f"uploads/{clean_rel}"
    else:
        storage_path = clean_rel

    record = (
        db.query(UploadedMedia)
        .filter(UploadedMedia.storage_path == storage_path)
        .first()
    )
    if not record:
        # Fallback match by basename if path prefix differed
        basename = os.path.basename(storage_path)
        if basename:
            record = (
                db.query(UploadedMedia)
                .filter(UploadedMedia.storage_path.ilike(f"%/{basename}"))
                .first()
            )
    if not record or not record.data_base64:
        return None

    raw_bytes = base64.b64decode(record.data_base64)
    # Re-hydrate local disk cache silently for fast subsequent requests
    try:
        disk_path = os.path.join("app", "static", *record.storage_path.split("/"))
        os.makedirs(os.path.dirname(disk_path), exist_ok=True)
        with open(disk_path, "wb") as f:
            f.write(raw_bytes)
    except Exception:
        pass

    return raw_bytes, record.mime_type or "image/webp"

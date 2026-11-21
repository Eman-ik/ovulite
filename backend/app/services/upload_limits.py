"""What an upload or an import may hold (SRS SEC-8, FR2.43; Phase 4b). One place for SRS Appendix F's values.

* An image (grading, or one inside an image archive): at most 10 MB, decoded, and re-encoded without its metadata.
* An import file (the mapped CSV of Data import): at most 20 MB and 20,000 rows (Appendix F, proposed).
* An image archive (a ZIP of images): at most 250 MB as uploaded and 1 GB expanded (Appendix F, proposed).

Uploads are kept under the backend's data and uploads folders, which no route serves as files.
"""
from __future__ import annotations

import io

MB = 1024 * 1024
IMAGE_MAX_BYTES = 10 * MB
IMPORT_MAX_BYTES = 20 * MB
IMPORT_MAX_ROWS = 20_000
ARCHIVE_MAX_BYTES = 250 * MB
ARCHIVE_MAX_EXPANDED_BYTES = 1024 * MB


def import_too_large(size: int) -> str | None:
    """The reason an import file is refused for its size, or None."""
    if size > IMPORT_MAX_BYTES:
        return f"The file is larger than the import limit of {IMPORT_MAX_BYTES // MB} MB (SRS Appendix F)"
    return None


def too_many_rows(rows: int) -> str | None:
    if rows > IMPORT_MAX_ROWS:
        return f"The file has {rows:,} rows; an import takes at most {IMPORT_MAX_ROWS:,} (SRS Appendix F)"
    return None


def image_without_metadata(data: bytes) -> tuple[bytes, str]:
    """The image decoded and saved again without EXIF or other metadata, in its own format where it is JPEG or PNG
    (as JPEG otherwise). Raises ValueError when it is not an image or is larger than the image limit."""
    if len(data) > IMAGE_MAX_BYTES:
        raise ValueError(f"larger than the image limit of {IMAGE_MAX_BYTES // MB} MB")
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(io.BytesIO(data)) as img:
            fmt = img.format if img.format in ("JPEG", "PNG") else "JPEG"
            clean = img.convert("RGBA" if fmt == "PNG" and img.mode in ("RGBA", "LA", "P") else "RGB")
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("not a readable image") from exc
    out = io.BytesIO()
    clean.save(out, format=fmt, **({"quality": 95} if fmt == "JPEG" else {}))
    return out.getvalue(), ".jpg" if fmt == "JPEG" else ".png"

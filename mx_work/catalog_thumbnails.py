import uuid
from pathlib import Path

import fitz


THUMBNAIL_WIDTH = 420


def catalog_thumbnail_path(catalog_root, subject, pdf_id):
    if subject not in ("english", "math"):
        raise ValueError("Thumbnail subject must be english or math.")
    if not isinstance(pdf_id, int) or isinstance(pdf_id, bool) or pdf_id < 1:
        raise ValueError("PDF ID must be a positive integer.")
    return Path(catalog_root) / subject / "thumbnails" / f"{pdf_id}.png"


def render_pdf_thumbnail(pdf_path, thumbnail_path, max_width=THUMBNAIL_WIDTH):
    pdf_path = Path(pdf_path)
    thumbnail_path = Path(thumbnail_path)
    if not pdf_path.is_file():
        raise ValueError(f"PDF file does not exist: {pdf_path}")
    if max_width < 1:
        raise ValueError("Thumbnail width must be positive.")

    temporary_path = thumbnail_path.with_name(
        f".{thumbnail_path.stem}-{uuid.uuid4().hex}.tmp.png"
    )
    thumbnail_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with fitz.open(pdf_path) as document:
            if document.page_count < 1:
                raise ValueError(f"PDF has no pages: {pdf_path}")
            page = document.load_page(0)
            scale = min(1.0, max_width / page.rect.width)
            pixmap = page.get_pixmap(
                matrix=fitz.Matrix(scale, scale),
                colorspace=fitz.csRGB,
                alpha=False,
            )
            pixmap.save(str(temporary_path))
        temporary_path.replace(thumbnail_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        raise
    return thumbnail_path


def generate_catalog_thumbnail(
    catalog_root, subject, pdf_id, filename, overwrite=False
):
    if Path(filename).name != filename:
        raise ValueError("Catalog filename must not contain a path.")
    pdf_path = Path(catalog_root) / subject / filename
    thumbnail_path = catalog_thumbnail_path(catalog_root, subject, pdf_id)
    if thumbnail_path.exists() and not overwrite:
        return thumbnail_path, False
    render_pdf_thumbnail(pdf_path, thumbnail_path)
    return thumbnail_path, True

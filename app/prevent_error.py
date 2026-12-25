"""Non-blocking PDF export endpoints for Scholarly Article and Book.

If the manuscript is cached, the PDF is compiled and streamed immediately.
If it is not ready yet, the request redirects to the HTML view, which queues
the background job and shows the live progress page (no 409 error).
"""

from __future__ import annotations

from fastapi import HTTPException, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

from .publication_jobs import get_publication_status, router
from .publication_layout import html_to_pdf_bytes
try:
    from .victus_publication_gate import assert_publication_cleared
except ImportError:  # pragma: no cover
    from victus_publication_gate import assert_publication_cleared  # type: ignore[no-redef]

from .scholarly_article import get_or_generate_scholarly_article, render_scholarly_article_html
from .scholarly_book import get_or_generate_scholarly_book, render_scholarly_book_html
from .zenodo_export import (
    build_book_zenodo_text,
    build_zenodo_text,
    save_article_doi,
    save_book_doi,
)


class ArticleDoiPayload(BaseModel):
    doi: str = ""


@router.post("/{pattern_id}/scholarly-article/doi")
def update_scholarly_article_doi(pattern_id: int, payload: ArticleDoiPayload):
    try:
        doi = save_article_doi(pattern_id, payload.doi)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return {"pattern_id": int(pattern_id), "doi": doi}


@router.post("/{pattern_id}/scholarly-book/doi")
def update_scholarly_book_doi(pattern_id: int, payload: ArticleDoiPayload):
    try:
        doi = save_book_doi(pattern_id, payload.doi)
    except ValueError as ex:
        raise HTTPException(status_code=400, detail=str(ex))
    return {"pattern_id": int(pattern_id), "doi": doi}


@router.get("/{pattern_id}/zenodo-export.txt")
def download_zenodo_export(pattern_id: int, download: bool = True):
    st = get_publication_status(pattern_id, "scholarly_article")
    if not st["ready"]:
        return RedirectResponse(url=f"/api/patterns/{pattern_id}/scholarly-article", status_code=302)
    try:
        article = get_or_generate_scholarly_article(pattern_id, force=False)
        assert_publication_cleared(str(pattern_id), render_scholarly_article_html(article, include_stamp=False))
        text = build_zenodo_text(pattern_id, article)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    disp = "attachment" if download else "inline"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'{disp}; filename="Zenoda_Export_{pattern_id}.txt"'},
    )


@router.get("/{pattern_id}/scholarly-book/zenodo-export.txt")
def download_book_zenodo_export(pattern_id: int, download: bool = True):
    st = get_publication_status(pattern_id, "scholarly_book")
    if not st["ready"]:
        return RedirectResponse(url=f"/api/patterns/{pattern_id}/scholarly-book", status_code=302)
    try:
        book = get_or_generate_scholarly_book(pattern_id, force=False)
        assert_publication_cleared(str(pattern_id), render_scholarly_book_html(book, include_stamp=False))
        text = build_book_zenodo_text(pattern_id, book)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    disp = "attachment" if download else "inline"
    return Response(
        content=text.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": f'{disp}; filename="Zenoda_Book_Export_{pattern_id}.txt"'},
    )


def _pdf_response(pdf_bytes: bytes, download: bool, filename: str) -> Response:
    disp = "attachment" if download else "inline"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'{disp}; filename="{filename}"'},
    )


@router.get("/{pattern_id}/scholarly-article.pdf")
def download_scholarly_article_pdf(pattern_id: int, download: bool = False):
    st = get_publication_status(pattern_id, "scholarly_article")
    if not st["ready"]:
        return RedirectResponse(url=f"/api/patterns/{pattern_id}/scholarly-article", status_code=302)

    try:
        article = get_or_generate_scholarly_article(pattern_id, force=False)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    assert_publication_cleared(str(pattern_id), render_scholarly_article_html(article, include_stamp=False))
    pdf_bytes = html_to_pdf_bytes(render_scholarly_article_html(article))
    if not pdf_bytes:
        raise HTTPException(status_code=503, detail="Headless browser PDF engine unavailable.")
    return _pdf_response(pdf_bytes, download, f"pattern_{pattern_id}_scholarly_article.pdf")


@router.get("/{pattern_id}/scholarly-book.pdf")
def download_scholarly_book_pdf(pattern_id: int, download: bool = False):
    st = get_publication_status(pattern_id, "scholarly_book")
    if not st["ready"]:
        return RedirectResponse(url=f"/api/patterns/{pattern_id}/scholarly-book", status_code=302)

    try:
        book = get_or_generate_scholarly_book(pattern_id, force=False)
    except ValueError as ex:
        raise HTTPException(status_code=404, detail=str(ex))
    assert_publication_cleared(str(pattern_id), render_scholarly_book_html(book, include_stamp=False))
    pdf_bytes = html_to_pdf_bytes(render_scholarly_book_html(book))
    if not pdf_bytes:
        raise HTTPException(status_code=503, detail="Headless browser PDF engine unavailable.")
    return _pdf_response(pdf_bytes, download, f"pattern_{pattern_id}_scholarly_book.pdf")

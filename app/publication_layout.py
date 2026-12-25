"""Shared print pagination, TOC/Index, List of Figures/Tables, and PDF rendering."""

from __future__ import annotations

import base64
import html as _html
import os
import re
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

PRINT_PAGINATION_CSS = """
@page {
  size: A4;
  margin: 24mm 20mm 24mm 20mm;
  @top-center {
    content: string(doc-title);
    font-family: "Georgia", serif;
    font-size: 9pt;
    color: #64748b;
  }
  @bottom-right {
    content: "Page " counter(page) " of " counter(pages);
    font-family: "Segoe UI", sans-serif;
    font-size: 9pt;
    color: #475569;
  }
}
@page :first {
  @top-center { content: none; }
  @bottom-right { content: none; }
}
body {
  font-family: "Georgia", "Times New Roman", serif;
  color: #1e293b;
  line-height: 1.75;
  font-size: 11.5pt;
  margin: 0;
  background: #f8fafc;
}
.pub-wrap {
  max-width: 860px;
  margin: 0 auto;
  background: #ffffff;
  padding: 40px 48px;
  box-shadow: 0 2px 12px rgba(15, 23, 42, 0.06);
}
.cover-logo {
  display: block;
  margin: 0 auto 10pt auto;
  width: 92mm;
  max-width: 100%;
  height: auto;
}
.cover-page {
  box-sizing: border-box;
  height: 247mm;
  max-height: 247mm;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  text-align: center;
  border-bottom: 2px solid #0f172a;
  padding-bottom: 32px;
  page-break-after: always;
  break-after: page;
  page-break-inside: avoid;
  break-inside: avoid;
}
.front-matter-page {
  page-break-after: always;
  break-after: page;
}
.chapter-start {
  page-break-before: always;
  break-before: page;
}
.pub-title {
  string-set: doc-title content();
  font-size: 26pt;
  line-height: 1.25;
  color: #0f172a;
  margin: 16px 0;
}
.toc-row {
  display: flex;
  justify-content: space-between;
  border-bottom: 1px dotted #cbd5e1;
  padding: 5px 0;
  font-family: "Segoe UI", sans-serif;
  font-size: 10.5pt;
}
.toc-row.sub {
  padding-left: 20px;
  font-size: 10pt;
  color: #475569;
}
.pub-figure, .pub-table-wrap {
  margin: 22px 0;
  padding: 14px;
  border: 1px solid #e2e8f0;
  border-radius: 8px;
  background: #f8fafc;
  break-inside: avoid;
  page-break-inside: avoid;
}
.pub-caption {
  font-family: "Segoe UI", sans-serif;
  font-size: 9.5pt;
  font-weight: 700;
  color: #334155;
  margin-top: 8px;
}
.pub-caption.pub-caption-top {
  margin-top: 0;
  margin-bottom: 10px;
  text-align: left;
}
.pub-source {
  font-family: "Segoe UI", sans-serif;
  font-size: 8.5pt;
  color: #475569;
  margin-top: 8px;
  font-style: italic;
}
table.data-table {
  width: 100%;
  border-collapse: collapse;
  font-family: "Segoe UI", sans-serif;
  font-size: 9.5pt;
}
table.data-table th {
  background: #0f172a;
  color: #ffffff;
  text-align: left;
  padding: 8px 10px;
}
table.data-table td {
  border-bottom: 1px solid #cbd5e1;
  padding: 8px 10px;
  vertical-align: top;
}
h1, h2, h3, h4 { font-family: "Georgia", "Times New Roman", serif; color: #0f172a; line-height: 1.3; break-after: avoid; page-break-after: avoid; }
h2 { font-size: 19pt; margin: 26px 0 12px; }
h3 { font-size: 13.5pt; margin: 20px 0 8px; }
p, li { font-size: 11.5pt; line-height: 1.75; text-align: justify; }
a.inline-cite { font-family: "Consolas", monospace; font-size: 9.5pt; font-weight: 700; color: #4338ca; background: #eef2ff; padding: 1px 4px; border-radius: 4px; text-decoration: none; margin: 0 1px; }
.top-toolbar {
  background: #0f172a;
  color: #f8fafc;
  padding: 12px 24px;
  display: flex;
  gap: 10px;
  flex-wrap: wrap;
  position: sticky;
  top: 0;
  z-index: 100;
}
.tool-btn {
  background: #1e293b;
  color: #f8fafc;
  border: 1px solid #334155;
  padding: 6px 14px;
  border-radius: 6px;
  font-family: "Segoe UI", sans-serif;
  font-size: 12px;
  font-weight: 600;
  text-decoration: none;
  cursor: pointer;
}
.tool-btn.active {
  background: #4f46e5;
  border-color: #4f46e5;
}
@media print {
  body { background: #ffffff; }
  .pub-wrap { max-width: none; padding: 0; box-shadow: none; }
  .top-toolbar { display: none !important; }
}
"""


COVER_FIT_SCRIPT = """
<script>
(function () {
  function fitCover() {
    var cover = document.querySelector('.cover-page');
    if (!cover) return;
    var title = cover.querySelector('.pub-title');
    if (!title) return;
    var size = parseFloat(window.getComputedStyle(title).fontSize) || 24;
    var minSize = 12;
    var guard = 0;
    title.style.fontSize = size + 'px';
    while (cover.scrollHeight > cover.clientHeight + 1 && size > minSize && guard < 120) {
      size -= 1;
      title.style.fontSize = size + 'px';
      guard += 1;
    }
    var sub = cover.querySelector('.cover-subtitle');
    if (sub && cover.scrollHeight > cover.clientHeight + 1) {
      var subSize = parseFloat(window.getComputedStyle(sub).fontSize) || 14;
      var minSub = 8;
      sub.style.fontSize = subSize + 'px';
      while (cover.scrollHeight > cover.clientHeight + 1 && subSize > minSub && guard < 240) {
        subSize -= 1;
        sub.style.fontSize = subSize + 'px';
        guard += 1;
      }
    }
  }
  if (document.readyState === 'complete') fitCover();
  else window.addEventListener('load', fitCover);
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(fitCover);
})();
</script>
"""


@lru_cache(maxsize=1)
def wepener_logo_data_uri() -> str:
    """Return the Rodenbecker/Wepener cover logo as a PNG data URI."""
    logo_path = Path(__file__).resolve().parent.parent / "static" / "wepener_logo.png"
    if not logo_path.exists():
        return ""
    encoded = base64.b64encode(logo_path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def build_front_matter_lists(
    sections: list[dict[str, Any]],
    figures: list[dict[str, str]],
    tables: list[dict[str, str]],
) -> str:
    """Render Index (Table of Contents), List of Figures, and List of Tables."""
    e = _html.escape
    toc_items = []
    for sec in sections:
        sec_id = e(sec["id"])
        toc_items.append(
            f"<div class='toc-row'><a href='#{sec_id}' style='text-decoration:none;color:#0f172a;'>"
            f"<b>{e(sec['number'])}. {e(sec['title'])}</b></a><span>Section {e(sec['number'])}</span></div>"
        )
        for sub in sec.get("subsections", []):
            sub_id = e(sub["id"])
            toc_items.append(
                f"<div class='toc-row sub'><a href='#{sub_id}' style='text-decoration:none;color:#475569;'>"
                f"{e(sub['number'])} {e(sub['title'])}</a><span>{e(sub['number'])}</span></div>"
            )

    fig_items = [
        f"<div class='toc-row'><a href='#{e(f['id'])}' style='text-decoration:none;color:#0f172a;'>"
        f"<b>Figure {idx}:</b> {e(f['caption'])}</a><span>Fig. {idx}</span></div>"
        for idx, f in enumerate(figures, start=1)
    ] or ["<p style='color:#64748b;font-size:10pt;'>No figures generated for this manuscript.</p>"]

    tbl_items = [
        f"<div class='toc-row'><a href='#{e(t['id'])}' style='text-decoration:none;color:#0f172a;'>"
        f"<b>Table {idx}:</b> {e(t['caption'])}</a><span>Table {idx}</span></div>"
        for idx, t in enumerate(tables, start=1)
    ] or ["<p style='color:#64748b;font-size:10pt;'>No analytical tables generated for this manuscript.</p>"]

    return f"""
    <div class="front-matter-page" id="index-toc">
      <h2 style="border-bottom:2px solid #0f172a;padding-bottom:8px;">Index &amp; Table of Contents</h2>
      {''.join(toc_items)}
      <h3 style="margin-top:28px;border-bottom:1px solid #cbd5e1;padding-bottom:6px;">List of Figures</h3>
      {''.join(fig_items)}
      <h3 style="margin-top:28px;border-bottom:1px solid #cbd5e1;padding-bottom:6px;">List of Tables</h3>
      {''.join(tbl_items)}
    </div>
    """


def html_to_pdf_bytes(html_content: str) -> bytes | None:
    """Compile publication HTML into paginated PDF via local Edge/Chrome headless."""
    import logging
    import time

    log = logging.getLogger("sentinari.publication_layout")
    started = time.perf_counter()
    browser_bin = next(
        (
            p for p in (
                r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                "/usr/bin/google-chrome",
                "/usr/bin/chromium",
            )
            if os.path.exists(p)
        ),
        None,
    )
    if not browser_bin:
        log.warning("No local Chromium browser found for PDF export.")
        return None
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = os.path.join(tmpdir, "manuscript.html")
            pdf_path = os.path.join(tmpdir, "manuscript.pdf")
            with open(html_path, "w", encoding="utf-8") as fh:
                fh.write(html_content)
            file_url = f"file:///{html_path.replace(os.sep, '/')}"
            cmd = [
                browser_bin,
                "--headless=new",
                "--disable-gpu",
                "--no-pdf-header-footer",
                "--virtual-time-budget=8000",
                f"--print-to-pdf={pdf_path}",
                file_url,
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            if res.returncode == 0 and os.path.exists(pdf_path) and os.path.getsize(pdf_path) > 1000:
                with open(pdf_path, "rb") as pf:
                    pdf = pf.read()
                log.info("Publication PDF compiled in %.2fs (%d bytes)", time.perf_counter() - started, len(pdf))
                return pdf
            log.warning("Headless PDF export failed (exit=%s, stderr=%s)", res.returncode, str(res.stderr or "")[:200])
    except Exception as ex:
        log.warning("Headless PDF export error: %s", ex)
    return None

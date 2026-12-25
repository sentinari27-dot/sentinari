## Notes

If would like to build these two new output generators as decoupled sibling modules (scholarly_article.py and scholarly_book.py) that reuse your existing source-gathering, citation-renumbering, and HTML-to-PDF rendering infrastructure from rd_paper.py.
Because the rd_paper.py enforces a strict dialectical thesis-testing pipeline (Supports Thesis vs. Contradicts Thesis, hypothesis_decision, and heuristic NSIS matrix stamps), subclassing or overloading rd_paper.py directly with if mode == "article" flags will create fragile branching. Keeping them as separate synthesis pipelines allows you to replace thesis-testing prompts with thematic, descriptive, and explanatory synthesis suited for long-form academic monographs.



Implementation Code

Step 1: Shared Pagination & Front-Matter Helpers (app/publication_layout.py)

Create a shared module that extracts the reusable CSS, KaTeX, and headless Chromium PDF compiler from rd_paper.py while adding @page print pagination and automatic Index/Figure/Table generators.

## Notes
Update the FastAPI router so GET /api/patterns/{pattern_id}/scholarly-article and GET /api/patterns/{pattern_id}/scholarly-book never block the HTTP thread: if the manuscript is cached, it renders immediately; if not, it queues the background task and returns a lightweight auto-polling status page (matching the cadquery pattern).

Add a "Regenerate" button (?force=true) alongside the view links in both the Pattern Discovery workspace card and the .top-actions bar of rd_paper.py:

The two PDF export endpoints should exist at(/api/patterns/{pattern_id}/scholarly-article.pdf and /api/patterns/{pattern_id}/scholarly-book.pdf). To make them seamless inside both the HTML publication views and the Workspace UI, update the PDF endpoints to auto-queue generation if a user clicks the PDF link directly before opening the HTML view, and add the direct PDF buttons to the toolbars.

Non-Blocking PDF Endpoints (Auto-Queues If Not Ready)

Update the two .pdf routes in the FastAPI router so clicking a .pdf link directly from the Workspace UI never throws a 409 error—instead, it redirects to the live progress page if not yet generated, or streams the compiled PDF immediately if cached.

##HTML
<div class="top-toolbar">
  <a class="tool-btn" href="/api/patterns/{pid}/rd-paper">R&amp;D Paper</a>
  <a class="tool-btn active" href="/api/patterns/{pid}/scholarly-article">Scholarly Article (~30p)</a>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book">Scholarly Book</a>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article.pdf?download=true" style="background:#059669;border-color:#059669;">&#11015; Export Article PDF</a>
  <button class="tool-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article?force=true" style="background:#7c2d12;border-color:#9a3412;">&#8635; Regenerate</a>
  <a class="tool-btn" href="/ui/patterns">&larr; Workspace</a>
</div>


##HTML

<!-- Inside render_scholarly_book_html .top-toolbar -->
<div class="top-toolbar">
  <a class="tool-btn" href="/api/patterns/{pid}/rd-paper">R&amp;D Paper</a>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-article">Scholarly Article (~30p)</a>
  <a class="tool-btn active" href="/api/patterns/{pid}/scholarly-book">Scholarly Book</a>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book.pdf?download=true" style="background:#059669;border-color:#059669;">&#11015; Export Book PDF</a>
  <button class="tool-btn" type="button" onclick="window.print()">&#128424; Print PDF</button>
  <a class="tool-btn" href="/api/patterns/{pid}/scholarly-book?force=true" style="background:#7c2d12;border-color:#9a3412;">&#8635; Regenerate</a>
  <a class="tool-btn" href="/ui/patterns">&larr; Workspace</a>
</div>




##HTML
<!-- R&D Paper (Existing) -->
<a class="top-btn" href="/api/patterns/{pid}/rd-paper">R&amp;D Paper</a>
<a class="top-btn" href="/api/patterns/{pid}/rd-paper.pdf" target="_blank">R&amp;D PDF</a>

<!-- Scholarly Journal Article (~30 Pages) -->
<a class="top-btn" href="/api/patterns/{pid}/scholarly-article" style="background:#eef2ff;color:#3730a3;border-color:#c7d2fe;">Scholarly Article</a>
<a class="top-btn" href="/api/patterns/{pid}/scholarly-article.pdf?download=true" style="background:#e0e7ff;color:#312e81;border-color:#a5b4fc;">Article PDF</a>

<!-- Scholarly Monograph / Book -->
<a class="top-btn" href="/api/patterns/{pid}/scholarly-book" style="background:#f0fdf4;color:#166534;border-color:#bbf7d0;">Scholarly Book</a>
<a class="top-btn" href="/api/patterns/{pid}/scholarly-book.pdf?download=true" style="background:#dcfce7;color:#14532d;border-color:#86efac;">Book PDF</a>


##Notes
Everything should be wired end-to-end with non-blocking generation, SQLite caching, and direct PDF exports. 
Thank you Buffy!
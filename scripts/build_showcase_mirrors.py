"""Build the static docs/ showcase pages from the current app templates.

The app serves templates from ``templates/``.  The public showcase is a static
snapshot under ``docs/``.  This script copies the current app templates, keeps
their current menus, injects the same shared left rail where the app injects
it, and rewrites app-only links (``/ui/...``, ``/reports/...``) to relative
showcase links.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = ROOT / "templates"
DOCS_DIR = ROOT / "docs"

# Current shared left rail from app/main.py (_SIDE_NAV_ITEMS), with showcase
# relative targets.
RAIL_ITEMS = [
    ("playground.html", "Dashboard Home", "Summary, domains, and downloads."),
    ("chat.html", "Chat Lab", "Dedicated conversation workspace."),
    ("gemma-ide.html", "Gemma Lite IDE", "Permissioned file review and patching."),
    ("qualia.html", "Qualia Lab", "Courtroom forensic deception audit."),
    ("learning.html", "Learning Index", "% Learned, exams, and calibration."),
    ("skills.html", "Skills Manager", "Candidate pipeline, paper review & chunk ingestion."),
    ("vision.html", "Vision Lab &amp; TDA", "Giving Sentinari Eyes &bull; Simplicial complexes &amp; visual topology."),
    ("patterns.html", "New Patterns", "7-D Gaussian impact matrix."),
    ("gci.html", "Global Competitiveness 2026", "IMD country dimensions and reports."),
    ("threats.html", "Planetary Threat Matrix", "Exogenous Early-Warning &bull; 14 Open APIs and TDA voids."),
    ("oncology.html", "Oncology Precision", "Hypothesis testing, TDA &amp; clinical decision-support."),
    ("video.html", "Video Studio", "Autonomous tours &amp; neural narration."),
    ("music.html", "ACE-Step 1.5 Music", "AI soundscape &amp; music generation."),
    ("wan21.html", "Wan 2.1 T2V-14B", "14B cinematic video diffusion."),
    ("library.html", "Search Library", "Datasets ingested per scientific field."),
    ("help.html", "Help Manual", "Official operating reference &amp; FAQ."),
    ("Constitution.pdf", "100-Year Constitution", "Foundational sovereign charter."),
    ("admin.html", "Admin Console", "Profile, memory, and task board."),
    ("index.html", "Website Landing Page", "Exit to Sentinari Frontpage."),
]

LEFT_RAIL_CSS = """
    .shell { display: grid; grid-template-columns: 240px minmax(0, 1fr); min-height: 100vh; }
    .sidebar { background: linear-gradient(180deg, #13263b 0%, #0e1c2c 100%); color: #d9e8f6; padding: 18px 16px; }
    .sidebar .brand { font-size: 24px; font-weight: 800; margin-bottom: 8px; }
    .sidebar .sidecopy { color: #9ab4cd; font-size: 13px; margin-bottom: 16px; }
    .sidebar .nav { display: grid; gap: 8px; }
    .sidebar .nav a {
        display: block; padding: 10px 12px; border-radius: 10px; color: #d9e8f6;
        text-decoration: none; background: rgba(255,255,255,0.04);
        border: 1px solid rgba(255,255,255,0.06); font-size: 14px;
    }
    .sidebar .nav a.active { background: rgba(29, 111, 216, 0.32); border-color: rgba(88, 152, 226, 0.55); }
    .sidebar .nav a small { display: block; color: #9ab4cd; font-size: 12px; margin-top: 2px; }
    @media (max-width: 900px) { .shell { grid-template-columns: 1fr; } .sidebar { padding-bottom: 10px; } }
"""

UI_TARGETS = {
    "/ui/playground": "playground.html",
    "/ui/playground/wan": "video.html",
    "/ui/direct": "chat.html",
    "/ui/gemma-direct": "chat.html",
    "/ui/chat": "research-chat.html",
    "/ui/gemma-ide": "gemma-ide.html",
    "/ui/db-peer-review": "db-peer-review.html",
    "/ui/qualia": "qualia.html",
    "/ui/a1-logs": "a1-logs.html",
    "/ui/learning": "learning.html",
    "/ui/skills": "skills.html",
    "/ui/skills-manager": "skills.html",
    "/ui/vision": "vision.html",
    "/ui/patterns": "patterns.html",
    "/ui/gci": "gci.html",
    "/ui/threats": "threats.html",
    "/ui/oncology": "oncology.html",
    "/ui/video": "video.html",
    "/ui/ace-step": "music.html",
    "/ui/music": "music.html",
    "/ui/wan21": "wan21.html",
    "/ui/t2v": "wan21.html",
    "/ui/search": "library.html",
    "/ui/library": "library.html",
    "/ui/help": "help.html",
    "/ui/start": "start.html",
    "/ui/model-lab": "model-lab.html",
    "/ui/victus": "victus.html",
    "/ui/admin": "admin.html",
    "/ui/login": "index.html",
}

REPORT_TARGETS = {
    "/reports/cancer-breakthrough": "./Sentinari_Cancer_Breakthrough_Pattern_24_Dossier.pdf",
    "/reports/the-constitution": "./Constitution.pdf",
    "/reports/whitepaper": "./Whitepaper.pdf",
    "/reports/the-sentinari-4-hour-adversarial-rd-challenge": "./The_Sentinari_4_Hour_adversarial_RD_challenge.pdf",
    "/reports/the-lancet-report": "./The_new_Lancet_Report.pdf",
    "/reports/the-global-catastrophic-index": "./The_new_Lancet_Report.pdf",
    "/reports/the-global-risk-index": "./Sentinari Sovereign Risk Dashboard Prototype.docx",
}

# Build list: app template -> showcase file(s).  ``inject_rail`` mirrors the app
# routes that call _inject_left_rail / left_rail=True.  Pages that already have
# their own <aside class="sidebar"> or class="shell" are left unchanged by the
# same idempotent guard used by the app.
BUILD_PAGES = [
    ("portal_landing.html", "index.html", "/", False, "portal"),
    ("oncology_workspace.html", "oncology.html", "/ui/oncology", False, ""),
    ("threats_workspace.html", "threats.html", "/ui/threats", True, ""),
    ("vision_workspace.html", "vision.html", "/ui/vision", False, "vision"),
    ("qualia_console.html", "qualia.html", "/ui/qualia", True, ""),
    ("search_workspace.html", "library.html", "/ui/search", False, "search"),
    ("wan_console.html", "video.html", "/ui/video", False, ""),
    ("ace_step_workspace.html", "music.html", "/ui/ace-step", False, ""),
    ("wan21_workspace.html", "wan21.html", "/ui/wan21", False, ""),
    ("playground_console.html", "playground.html", "/ui/playground", False, ""),
    ("direct_console.html", "chat.html", "/ui/direct", False, ""),
    ("chat_console.html", "research-chat.html", "/ui/chat", False, ""),
    ("skills_workspace.html", "skills.html", "/ui/skills", True, ""),
    ("help.html", "help.html", "/ui/help", False, ""),
    ("gci_workspace.html", "gci.html", "/ui/gci", True, ""),
    ("learning_workspace.html", "learning.html", "/ui/learning", False, ""),
    ("patterns_workspace.html", "patterns.html", "/ui/patterns", False, "patterns"),
    ("gemma_ide.html", "gemma-ide.html", "/ui/gemma-ide", True, ""),
    ("db_peer_review_workspace.html", "db-peer-review.html", "/ui/db-peer-review", True, ""),
    ("model_deviation_lab.html", "model-lab.html", "/ui/model-lab", True, ""),
    ("sentinari_start_console.html", "start.html", "/ui/start", False, ""),
    ("admin_console.html", "admin.html", "/ui/admin", True, ""),
    ("a1_logs_console.html", "a1-logs.html", "/ui/a1-logs", False, ""),
    ("victus_console.html", "victus.html", "/ui/victus", False, ""),
]

ALIASES = [
    ("library.html", "search.html"),
    ("music.html", "ace-step.html"),
]

PLACEHOLDERS = {
    "{{PATTERNS_COUNT}}": "1,735",
    "{{DOCS_COUNT}}": "17,061",
    "{{ANALYZED_COUNT}}": "7,287",
}


def shared_left_rail(active_file: str) -> str:
    lines = []
    active_used = False
    for href, label, hint in RAIL_ITEMS:
        if href == active_file and not active_used:
            active_attr = ' class="active"'
            active_used = True
        else:
            active_attr = ""
        lines.append(f'        <a href="./{href}"{active_attr}>{label}<small>{hint}</small></a>')
    links = "\n".join(lines)
    return (
        '    <aside class="sidebar">\n'
        '      <div class="brand">Sentinari</div>\n'
        '      <div class="sidecopy">One workspace for every Sentinari lab.</div>\n'
        '      <nav class="nav">\n'
        f"{links}"
        "      </nav>\n"
        "    </aside>\n"
    )


def inject_left_rail(html: str, active_file: str) -> str:
    if 'class="shell"' in html or '<aside class="sidebar"' in html:
        return html
    if "</style>" in html:
        html = html.replace("</style>", LEFT_RAIL_CSS + "\n  </style>", 1)
    marker = re.search(r"<body[^>]*>\s*", html)
    if not marker:
        return html
    insert_at = marker.end()
    has_own_main = "<main" in html[insert_at:]
    rail = shared_left_rail(active_file)
    if has_own_main:
        shell_open = '  <div class="shell">\n' + rail + '\n    <div class="page-shell" style="min-width:0;">\n'
    else:
        shell_open = '  <div class="shell">\n' + rail + '\n    <main class="page-shell" style="min-width:0; padding: 0 18px;">\n'
    html = html[:insert_at] + shell_open + html[insert_at:]
    close_idx = html.rfind("</body>")
    if close_idx != -1:
        closer = "</div>" if has_own_main else "</main>"
        html = html[:close_idx] + "\n    " + closer + "\n  </div>\n" + html[close_idx:]
    return html


def map_path(url: str) -> str:
    if not url.startswith("/"):
        return url
    path_part, sep, tail = url.partition("?")
    if not sep:
        path_part, hash_sep, hash_tail = url.partition("#")
        if hash_sep:
            tail = "#" + hash_tail
            sep = "?"
        query_suffix = ("?" + tail) if sep else ""
    else:
        query_suffix = "?" + tail

    clean = path_part.rstrip("/") or "/"
    if clean in ("/", "/index.html"):
        return "./index.html"
    if clean.startswith("/ui/"):
        target = UI_TARGETS.get(clean)
        if target:
            return f"./{target}{query_suffix}"
        return url
    if clean.startswith("/reports/"):
        target = REPORT_TARGETS.get(clean)
        if target:
            return target
        return url
    if clean == "/schematic":
        return "./sentinari_functional_schematic.png"
    if clean.startswith("/static/"):
        name = clean[len("/static/"):]
        if name == "sentinari_functional_schematic.png":
            return "./sentinari_functional_schematic.png"
        if name == "Topological%20Data%20Analysis.mp4":
            return "./Topological%20Data%20Analysis.mp4"
        if name == "topology_oncology_eyes_walkthrough.mp4":
            return "./Topological%20Data%20Analysis.mp4"
        return "./" + name
    if clean == "/api/video/walkthrough.mp4":
        return "./Topological%20Data%20Analysis.mp4"
    if clean == "/api/video/topology-eyes-walkthrough.mp4":
        return "./Topological%20Data%20Analysis.mp4"
    if clean == "/api/presentation/poster.png":
        return "./sentinari_functional_schematic.png"
    if clean in (
        "/api/vision/surgeon-recall/stream-image/images/apert-syndrome_IMG1.png",
        "/api/vision/surgeon-recall/stream-image/images/apert-syndrome_IMG2.png",
    ):
        return "./apert_syndrome_render.png"
    # Root links to docs files (for example localhost/threats.html).
    if clean.startswith("/") and clean.count("/") == 1 and (DOCS_DIR / clean[1:]).exists():
        return "./" + clean[1:] + query_suffix
    return url


def rewrite_links(html: str) -> str:
    def replace_quoted(match: re.Match[str]) -> str:
        quote, url = match.group("q"), match.group("url")
        mapped = map_path(url)
        if mapped == url and url.startswith(("http://127.0.0.1:8099/", "http://localhost:8000/")):
            rest = url.split("//", 1)[1]
            slash = rest.find("/")
            if slash != -1:
                path = rest[slash:]
                mapped = map_path(path)
        return quote + mapped + quote

    url_pattern = re.compile(
        r'(?P<q>["\'])(?P<url>(?:https?://(?:localhost|127\.0\.0\.1):(?:8000|8099))?/(?:ui/|reports/|threats\.html|oncology\.html|index\.html|help\.html|qualia\.html)[^"\'<>]*)(?P=q)'
    )
    html = url_pattern.sub(replace_quoted, html)
    html = re.sub(
        r'(?P<q>["\'])(?P<url>/(?:schematic|static/[^"\']+|api/video/(?:walkthrough|topology-eyes-walkthrough)\.mp4(?:\?download=1)?|api/presentation/poster\.png|api/vision/surgeon-recall/stream-image/images/apert-syndrome_IMG[12]\.png))(?P=q)',
        replace_quoted,
        html,
    )
    html = re.sub(
        r'(\b(?:href|src|action)=["\'])/(?=["\'])',
        r'\1./index.html',
        html,
    )
    html = re.sub(
        r'(\bhref=["\'])/health(?=["\'])',
        r'\1./help.html',
        html,
    )
    # Explicit localhost showcase page links (for example /threats.html).
    html = re.sub(
        r'https?://(?:localhost|127\.0\.0\.1):(?:8000|8099)/((?:threats|oncology|index|help|qualia)\.html)',
        lambda m: "./" + m.group(1),
        html,
    )
    return html


def build_page(template_name: str, out_name: str, route: str, inject_rail: bool, special: str) -> None:
    src = TEMPLATES_DIR / template_name
    dst = DOCS_DIR / out_name
    with src.open("r", encoding="utf-8", errors="ignore", newline="") as f:
        html = f.read()
    print(f"Building docs/{out_name} from templates/{template_name}...")

    if special == "portal":
        for key, value in PLACEHOLDERS.items():
            html = html.replace(key, value)
        html = html.replace(
            'href="mailto:wepener.pierre@gmail.com?subject=Sentinari%20Global%20Investment%20%26%20Sponsorship%20Inquiry"',
            'href="https://www.patreon.com/Rodenbecker"',
        )
    elif special == "search":
        html = html.replace("/*__ARCHITECT_INJECT__*/", "window.__IS_ARCHITECT__ = false;")
    elif special == "patterns":
        if "</head>" in html:
            html = html.replace(
                "</head>",
                "<script>window.__IS_ARCHITECT__ = false;</script>\n</head>",
                1,
            )
    elif special == "vision":
        # Preserve the static showcase's existing 3D model/image handling.
        html = html.replace(
            "loadSTLModel('/api/vision/surgeon-recall/stream-model/apert-syndrome');",
            "loadSTLModel('./27_Apert syndrome.stl');",
        )
    if template_name == "gemma_ide.html":
        html = html.replace("E:/sentinari", "the approved local workspace")

    if inject_rail:
        html = inject_left_rail(html, out_name)

    # Provide the same local-engine API base hook used by the showcase pages.
    api_base = (
        "\n    <script>\n"
        "      window.API_BASE = (window.location.hostname === 'localhost' || window.location.hostname === '127.0.0.1') ? 'http://127.0.0.1:8099' : '';\n"
        "      if (!window.API_BASE) { document.addEventListener('DOMContentLoaded', function(){ document.querySelectorAll('.local-only').forEach(function(el){ el.style.display='none'; }); }); }\n"
        "    </script>\n"
    )
    if "</head>" in html and "window.API_BASE =" not in html:
        html = html.replace("</head>", api_base + "</head>", 1)

    # Insert a real HTML demo banner at the top of every page.
    demo_banner = (
        '\n    <a href="https://calendly.com/rodenbecker-za" target="_blank" rel="noopener" '
        'style="display:block;margin:0;padding:10px 16px;background:rgba(234,179,8,0.14);'
        'border-bottom:1px solid rgba(234,179,8,0.35);color:#fde68a;font-size:0.9rem;'
        'text-align:center;text-decoration:none;">Demo - not functional. Book a free orientation session.</a>\n'
    )
    if "Demo - not functional. Book a free orientation session." not in html:
        html = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + demo_banner, html, count=1, flags=re.IGNORECASE)

    # Remove localhost-only interactive links from the public showcase.
    html = re.sub(r'<a\b[^>]*\bclass="[^"]*local-only[^"]*"[^>]*>.*?</a>', '', html, flags=re.IGNORECASE | re.DOTALL)
    html = rewrite_links(html)
    with dst.open("w", encoding="utf-8", newline="") as f:
        f.write(html)
    print(f"  -> docs/{out_name} ({len(html)} bytes)")


def write_redirects() -> None:
    for route, target in sorted(UI_TARGETS.items()):
        if not route.startswith("/ui/"):
            continue
        sub = route[len("/ui/"):].strip("/")
        if not sub:
            continue
        target_path = DOCS_DIR / target
        if not target_path.exists():
            continue
        redirect = DOCS_DIR / "ui" / sub / "index.html"
        rel = "../" * (len(sub.split("/")) + 1) + target
        html = (
            "<!doctype html>\n<html>\n<head>\n  <meta charset=\"utf-8\">\n"
            f"  <title>Redirecting to {target}...</title>\n"
            f"  <meta http-equiv=\"refresh\" content=\"0; url={rel}\">\n"
            f"  <script>window.location.replace('{rel}');</script>\n"
            "</head>\n<body style=\"background:#0a1118; color:#fff; font-family:sans-serif; text-align:center; padding-top:20vh;\">\n"
            f"  <p>Redirecting to <a href=\"{rel}\" style=\"color:#00e5ff;\">{target}</a>...</p>\n"
            "</body>\n</html>\n"
        )
        redirect.parent.mkdir(parents=True, exist_ok=True)
        redirect.write_text(html, encoding="utf-8")
    # Nested app alias /ui/playground/wan is handled explicitly.
    nested = DOCS_DIR / "ui" / "playground" / "wan" / "index.html"
    nested.parent.mkdir(parents=True, exist_ok=True)
    nested.write_text(
        "<!doctype html>\n<html>\n<head>\n  <meta charset=\"utf-8\">\n"
        "  <title>Redirecting to Video Studio...</title>\n"
        "  <meta http-equiv=\"refresh\" content=\"0; url=../../../video.html\">\n"
        "  <script>window.location.replace('../../../video.html');</script>\n"
        "</head>\n<body style=\"background:#0a1118; color:#fff; font-family:sans-serif; text-align:center; padding-top:20vh;\">\n"
        "  <p>Redirecting to <a href=\"../../../video.html\" style=\"color:#00e5ff;\">Video Studio</a>...</p>\n"
        "</body>\n</html>\n",
        encoding="utf-8",
    )


def main() -> None:
    for template_name, out_name, route, inject_rail, special in BUILD_PAGES:
        build_page(template_name, out_name, route, inject_rail, special)
    for src_name, alias_name in ALIASES:
        src = DOCS_DIR / src_name
        dst = DOCS_DIR / alias_name
        if src.exists():
            dst.write_bytes(src.read_bytes())
            print(f"  -> docs/{alias_name} (alias of {src_name})")
    write_redirects()
    print("\nShowcase pages rebuilt from current app templates.")


if __name__ == "__main__":
    main()

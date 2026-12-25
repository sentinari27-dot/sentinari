from app.peer_review_report import evaluate_manuscript_with_gemma, generate_peer_review_pdf_bytes

report = evaluate_manuscript_with_gemma(
    manuscript_title="Acquired resistance of pancreatic cancer cells to cisplatin...",
    reference_number="pages446-453 (2016)",
    scanned_pages_text=your_scanned_pdf_text,
)

from app.peer_review_report import (
    evaluate_manuscript_with_gemma,
    generate_peer_review_pdf_bytes,
    generate_peer_review_xlsx_bytes,
)

report = evaluate_manuscript_with_gemma(
    manuscript_title="Acquired resistance of pancreatic cancer cells to cisplatin is multifactorial with cell context-dependent involvement of resistance genes",
    reference_number="pages446-453 (2016)",
    scanned_pages_text=your_scanned_pdf_text,
)

with open("double_blind_peer_review.pdf", "wb") as f:
    f.write(generate_peer_review_pdf_bytes(report))

with open("double_blind_peer_review.xlsx", "wb") as f:
    f.write(generate_peer_review_xlsx_bytes(report))

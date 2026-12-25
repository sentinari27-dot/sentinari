"""Focused tests for the DB Peer Review endpoints."""

import asyncio
import io
import time
import unittest
from unittest.mock import patch

from fastapi import UploadFile

from app.main import (
    api_db_peer_review_html,
    api_db_peer_review_job,
    api_db_peer_review_pdf,
    api_db_peer_review_review,
)

FAKE_REVIEW_JSON = '{"scores":[{"index":1,"score":2,"evidence":"p.1"}],"summary":"ok"}'


class _FakeGateway:
    def chat(self, messages, temperature=0.0, max_tokens=8192):
        return FAKE_REVIEW_JSON

    def __getattr__(self, name):
        return None


def _fake_parse(path, strip_noise=True):
    return {"text": "manuscript text body", "title": "Test Manuscript"}


def _upload(filename, content, content_type="application/pdf"):
    return UploadFile(filename=filename, file=io.BytesIO(content))


class DbPeerReviewEndpointTests(unittest.TestCase):
    review_id = None

    def test_0_upload_validation_rejects_non_pdf(self):
        upload = _upload("notes.txt", b"hello", "text/plain")
        try:
            asyncio.run(api_db_peer_review_review(file=upload, _=None))
        except Exception as ex:
            # HTTPException expected
            from fastapi import HTTPException
            self.assertIsInstance(ex, HTTPException)
            self.assertEqual(ex.status_code, 400)
            self.assertIn("pdf", str(ex.detail).lower())
        else:
            self.fail("expected HTTPException")

    def test_1_review_runs_and_result_shape(self):
        with patch("app.db_peer_review.get_gateway", return_value=_FakeGateway()), \
             patch("app.db_peer_review.parse_document_from_path", side_effect=_fake_parse):
            upload = _upload("manuscript.pdf", b"%PDF-1.4 fake")
            job = asyncio.run(api_db_peer_review_review(file=upload, _=None))
            self.assertEqual(job["status"], "queued")
            job_id = job["job_id"]

            result = None
            for _ in range(60):
                time.sleep(0.5)
                j = api_db_peer_review_job(job_id, _=None)
                if j["status"] == "done":
                    result = j["result"]
                    break
                if j["status"] == "error":
                    self.fail(j.get("error"))
            self.assertIsNotNone(result, "review did not finish")

            for key in ("review_id", "score_total", "max_total", "percent",
                        "recommendation", "summary", "items", "categories"):
                self.assertIn(key, result)
            self.assertEqual(result["max_total"], 72)
            self.assertEqual(len(result["items"]), 36)
            DbPeerReviewEndpointTests.review_id = result["review_id"]

    def test_2_html_view(self):
        rid = DbPeerReviewEndpointTests.review_id
        self.assertIsNotNone(rid, "review_id not set by previous test")
        resp = api_db_peer_review_html(rid)
        # HTMLResponse
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Double-Blind Peer Review Report", resp.body.decode("utf-8"))

    def test_3_pdf_download(self):
        rid = DbPeerReviewEndpointTests.review_id
        self.assertIsNotNone(rid, "review_id not set by previous test")
        resp = api_db_peer_review_pdf(rid)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("application/pdf", resp.media_type or resp.headers.get("content-type", ""))
        self.assertTrue(resp.body.startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()

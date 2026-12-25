"""Focused tests for the Gemma Lite IDE propose/apply endpoints."""

import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.main import IdeApplyRequest, IdeProposeRequest, gemma_ide_apply, gemma_ide_propose


def _make_gateway(chat_text, json_raises=True):
    class FakeGateway:
        def chat(self, messages, temperature=0.0, max_tokens=8192):
            return chat_text

        def chat_json(self, messages, temperature=0.0, max_tokens=8192):
            if json_raises:
                raise ValueError("no json")
            return {}

    return FakeGateway()


class GemmaIdeProposeTests(unittest.TestCase):
    def _read_file(self, path):
        return {
            "path": path,
            "content": "line one\nline two\nline three\n",
            "sha256": "a" * 64,
        }

    def test_small_file_single_edit(self):
        chat_text = (
            "SUMMARY: change line two\n"
            "TESTS: none\n"
            "RISKS: none\n"
            "<<<OLD>>>\nline two\n<<<NEW>>>\nline two updated\n<<<END>>>\n"
        )
        with patch("app.main.get_gateway", return_value=_make_gateway(chat_text)), \
             patch("app.main.ide_read_file", side_effect=self._read_file):
            resp = gemma_ide_propose(IdeProposeRequest(path="small.py", instruction="edit"))

        self.assertTrue(resp["ok"])
        prop = resp["proposal"]
        self.assertEqual(prop["summary"], "change line two")
        self.assertIn("line two updated", prop["new_content"])
        self.assertNotIn("\nline two\n", prop["new_content"])
        self.assertEqual(prop["expected_sha256"], "a" * 64)

    def test_large_file_multiple_edits(self):
        large_content = "A" * 5000 + "\n" + "B" * 5000 + "\n"

        def read_file(path):
            return {"path": path, "content": large_content, "sha256": "b" * 64}

        chat_text = (
            "SUMMARY: two edits\n"
            "TESTS: none\n"
            "RISKS: none\n"
            "<<<OLD>>>\n" + "A" * 5000 + "\n<<<NEW>>>\n" + "A" * 4999 + "X\n<<<END>>>\n"
            "<<<OLD>>>\n" + "B" * 5000 + "\n<<<NEW>>>\n" + "B" * 4999 + "Y\n<<<END>>>\n"
        )
        with patch("app.main.get_gateway", return_value=_make_gateway(chat_text)), \
             patch("app.main.ide_read_file", side_effect=read_file):
            resp = gemma_ide_propose(IdeProposeRequest(path="large.py", instruction="edit"))

        self.assertTrue(resp["ok"])
        nc = resp["proposal"]["new_content"]
        self.assertIn("X", nc)
        self.assertIn("Y", nc)
        self.assertEqual(len(nc), len(large_content))

    def test_append_edit_empty_old(self):
        chat_text = (
            "SUMMARY: append a note\n"
            "TESTS: none\n"
            "RISKS: none\n"
            "<<<OLD>>>\n\n<<<NEW>>>\nappended line\n<<<END>>>\n"
        )
        with patch("app.main.get_gateway", return_value=_make_gateway(chat_text)), \
             patch("app.main.ide_read_file", side_effect=self._read_file):
            resp = gemma_ide_propose(IdeProposeRequest(path="small.py", instruction="append"))
        self.assertTrue(resp["ok"])
        self.assertIn("appended line", resp["proposal"]["new_content"])

    def test_failed_marker_parsing_raises_503(self):
        chat_text = "Sorry, I cannot help with that request."
        with patch("app.main.get_gateway", return_value=_make_gateway(chat_text)), \
             patch("app.main.ide_read_file", side_effect=self._read_file):
            with self.assertRaises(HTTPException) as ctx:
                gemma_ide_propose(IdeProposeRequest(path="small.py", instruction="edit"))
        self.assertEqual(ctx.exception.status_code, 503)


class GemmaIdeApplyTests(unittest.TestCase):
    def test_apply_success(self):
        fake_file = {"path": "small.py", "content": "new content", "sha256": "c" * 64}

        def apply_file(path, expected_sha256, content):
            return fake_file

        with patch("app.main.ide_apply_file", side_effect=apply_file):
            resp = gemma_ide_apply(
                IdeApplyRequest(path="small.py", expected_sha256="a" * 64, content="new content")
            )
        self.assertTrue(resp["ok"])
        self.assertEqual(resp["message"], "Approved change applied.")
        self.assertEqual(resp["file"], fake_file)

    def test_apply_conflict_raises_409(self):
        def apply_file(path, expected_sha256, content):
            raise ValueError("File changed since the proposal was created")

        with patch("app.main.ide_apply_file", side_effect=apply_file):
            with self.assertRaises(HTTPException) as ctx:
                gemma_ide_apply(
                    IdeApplyRequest(path="small.py", expected_sha256="a" * 64, content="new content")
                )
        self.assertEqual(ctx.exception.status_code, 409)


class GemmaIdeGuardrailTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from app import gemma_ide

        self.gemma_ide = gemma_ide
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.root = root
        self._old = (gemma_ide.ROOT, gemma_ide.BACKUP_DIR, gemma_ide.AUDIT_LOG)
        gemma_ide.ROOT = root.resolve()
        gemma_ide.BACKUP_DIR = root / "data" / "ide_backups"
        gemma_ide.AUDIT_LOG = root / "data" / "ide_audit.jsonl"
        (root / "app").mkdir()
        (root / ".env").write_text("SECRET=1\n", encoding="utf-8")
        (root / "app" / "ok.py").write_text("x = 1\n", encoding="utf-8")
        (root / "app" / "run.bat").write_text("echo hi\n", encoding="utf-8")
        (root / "Gemma").mkdir()
        (root / "Gemma" / "weights.bin").write_bytes(b"binary")

    def tearDown(self):
        gemma_ide = self.gemma_ide
        gemma_ide.ROOT, gemma_ide.BACKUP_DIR, gemma_ide.AUDIT_LOG = self._old
        self.tmp.cleanup()

    def test_blocks_traversal_and_secrets(self):
        with self.assertRaises(ValueError):
            self.gemma_ide.read_file("../outside.py")
        with self.assertRaises(ValueError):
            self.gemma_ide.read_file(".env")
        with self.assertRaises(ValueError):
            self.gemma_ide.read_file("Gemma/weights.bin")

    def test_tree_hides_protected(self):
        paths = [row["path"] for row in self.gemma_ide.list_tree()]
        self.assertIn("app/ok.py", paths)
        self.assertNotIn(".env", paths)
        self.assertFalse(any(p.startswith("Gemma") for p in paths))

    def test_read_only_script_rejected(self):
        self.assertFalse(self.gemma_ide.is_writable("app/run.bat"))
        with self.assertRaises(ValueError):
            self.gemma_ide.apply_file("app/run.bat", "a" * 64, "echo changed\n")

    def test_syntax_error_rejected_and_valid_apply_backs_up(self):
        current = self.gemma_ide.read_file("app/ok.py")
        with self.assertRaises(ValueError):
            self.gemma_ide.apply_file("app/ok.py", current["sha256"], "def broken(:\n")
        result = self.gemma_ide.apply_file("app/ok.py", current["sha256"], "x = 2\n")
        self.assertEqual(result["content"], "x = 2\n")
        self.assertTrue(result["backup_id"])
        restored = self.gemma_ide.revert_file(result["backup_id"], result["sha256"])
        self.assertEqual(restored["content"], "x = 1\n")

    def test_stale_hash_rejected(self):
        with self.assertRaises(ValueError):
            self.gemma_ide.apply_file("app/ok.py", "0" * 64, "x = 3\n")


if __name__ == "__main__":
    unittest.main()
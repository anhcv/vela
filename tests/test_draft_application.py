import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import draft_application as draft


class DraftApplicationTests(unittest.TestCase):
    def setUp(self):
        self.facts = {"F1": "I publish reviews in Vietnamese.", "F2": "private@example.test"}
        self.questions = [
            {"id": "Q1", "text": "What do you publish?", "fact_ids": ["F1"]},
            {"id": "Q2", "text": "What is your reach?", "fact_ids": []},
        ]

    def test_offline_and_no_network_without_confirmation(self):
        with patch.object(draft.request, "build_opener", side_effect=AssertionError):
            result = draft.make_draft(self.facts, self.questions, "offline", False)
            self.assertEqual(result["answers"][0]["draft"], self.facts["F1"])
            self.assertIsNone(result["answers"][1]["draft"])
            self.assertFalse(result["provider_called"])
            with self.assertRaises(draft.DraftError):
                draft.make_draft(self.facts, self.questions, "deepseek", False)

    def fake_provider(self, provider, selection):
        text = json.dumps(selection)
        if provider == "deepseek":
            body = {"choices": [{"finish_reason": "stop", "message": {"content": text}}]}
        else:
            body = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": text}]}}]}
        with patch.dict(os.environ, {draft.KEYS[provider]: "dummy-test-key"}), \
                patch.object(draft.request, "build_opener") as opener:
            opener.return_value.open.return_value = io.BytesIO(json.dumps(body).encode())
            result = draft.make_draft(self.facts, self.questions, provider, True)
            req = opener.return_value.open.call_args.args[0]
            self.assertNotIn(b"private@example.test", req.data)
            self.assertNotIn(b"What is your reach", req.data)
            self.assertNotIn(b"dummy-test-key", req.data)
            return result

    def test_both_provider_formats_and_empty_selection(self):
        for provider in draft.MODELS:
            with self.subTest(provider=provider):
                result = self.fake_provider(provider, {"Q1": {"draft": None, "fact_ids": []}})
                self.assertTrue(result["provider_called"])
                self.assertEqual(result["answers"][0]["status"], "needs_evidence")
                text = "My reviews are written in Vietnamese."
                generated = self.fake_provider(provider, {"Q1": {"draft": text, "fact_ids": ["F1"]}})
                self.assertEqual(generated["answers"][0]["draft"], text)
                self.assertEqual(generated["answers"][0]["cited_facts"], {"F1": self.facts["F1"]})

    def test_reject_out_of_scope_evidence_and_unsolicited_prose(self):
        for selection in [{"Q1": {"draft": "Invented.", "fact_ids": ["F2"]}},
                          {"Q1": {"draft": "I reach 500 readers.", "fact_ids": ["F1"]}},
                          {"Q1": "invented"}, {"Q1": [], "answer": "wrong"}, {}]:
            with self.subTest(selection=selection), self.assertRaises(draft.DraftError):
                self.fake_provider("deepseek", selection)

    def test_redaction_check_before_network(self):
        self.questions[0]["fact_ids"] = ["F2"]
        with patch.object(draft.request, "build_opener", side_effect=AssertionError):
            with self.assertRaises(draft.DraftError):
                draft.make_draft(self.facts, self.questions, "gemini", True)

    def test_cli_output_and_refuse_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.json"
            target = Path(directory) / "output.json"
            self.facts["F1"] = "Tôi viết bài đánh giá."
            source.write_text(json.dumps({"verified_facts": self.facts, "questions": self.questions}),
                              encoding="utf-8-sig")
            command = [sys.executable, draft.__file__, "--input", str(source), "--output", str(target)]
            subprocess.run(command, check=True, capture_output=True)
            original = target.read_bytes()
            self.assertEqual(json.loads(original)["answers"][0]["draft"], self.facts["F1"])
            self.assertEqual(subprocess.run(command, capture_output=True).returncode, 2)
            self.assertEqual(original, target.read_bytes())

    def test_reject_extra_input_fields_and_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.json"
            for data in ['{"questions":[],"questions":[]}', '{"verified_facts":{},"questions":[],"secret":"a"}']:
                source.write_text(data, encoding="utf-8")
                with self.assertRaises(draft.DraftError):
                    draft.load_form(source)


if __name__ == "__main__":
    unittest.main()

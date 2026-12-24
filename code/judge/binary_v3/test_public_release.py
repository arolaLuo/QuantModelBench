"""Offline checks for the portable evidence extractor and judge configuration."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import run_binary_judge as runner


class ReleaseTests(unittest.TestCase):
    def test_extractor_keeps_public_evidence_separate(self):
        with TemporaryDirectory() as folder:
            task = Path(folder) / "task"
            trial = Path(folder) / "trial"
            task.mkdir()
            (trial / "agent").mkdir(parents=True)
            (trial / "verifier").mkdir()
            (task / "instruction.md").write_text("Example instruction")
            (trial / "verifier/reward.json").write_text("evaluator-only")
            data = {"steps": [{"source": "agent", "message": "Example message"}]}
            (trial / "agent/trajectory.json").write_text(json.dumps(data))
            packet, _ = runner.pk.build(trial, task)
            self.assertIn("Example message", json.dumps(packet))
            self.assertNotIn("evaluator-only", json.dumps(packet))
            self.assertIn("code", packet["missing"])

    def test_judge_endpoint_requires_explicit_approval(self):
        with patch.dict("os.environ", {"QMB_JUDGE_API_BASE": "https://example.org/v1"}):
            runner.ct.check_gateway("https://example.org/v1/")
            with self.assertRaises(ValueError):
                runner.ct.check_gateway("https://different.example.org/v1")
        with patch.dict("os.environ", {"QMB_JUDGE_API_BASE": "http://example.org/v1"}):
            with self.assertRaises(ValueError):
                runner.ct.check_gateway("http://example.org/v1")

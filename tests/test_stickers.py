"""Exercise the sticker CLI with isolated source, output and configuration.
Use real Cairo PDF rendering and replace the spooler to avoid physical jobs.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from pypdf import PdfReader

from scripts import stickers

ROOT = Path(__file__).resolve().parents[1]


class PipelineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(folder.name)
        Path("pipeline.yaml").write_bytes((ROOT / "pipeline.yaml").read_bytes())
        self.source = Path("design/example/v001/label.svg")
        self.target = Path("output/example/v001/label.pdf")
        self.source.parent.mkdir(parents=True)
        self.art = (ROOT / "design/calibration/v001/ruler.svg").read_bytes()
        self.source.write_bytes(self.art)
        self.config = Path("config.local.yaml")
        self.config.write_text("printer: Test-1\noptions: {media: Stock, print-scaling: none}")
        spool = patch("scripts.printing.subprocess.run")
        self.lp = spool.start()
        self.addCleanup(spool.stop)
        self.lp.return_value.returncode = 0
        self.lp.return_value.stdout = b"request id is Test-1-128 (1 file)"

    def action(self, name="build"):
        with patch.object(sys, "argv", ["stickers.py", name]):
            return stickers.main()

    def test_latest_and_incremental(self):
        newer = Path("design/example/v002/label.svg")
        newer.parent.mkdir()
        newer.write_bytes(self.art)
        self.assertEqual(self.action(), 0)
        box = PdfReader(self.target).pages[0].mediabox
        self.assertAlmostEqual(float(box.width) * 25.4 / 72, 62, places=3)
        self.assertAlmostEqual(float(box.height) * 25.4 / 72, 29, places=3)
        other = Path("output/example/v002/label.pdf")
        os.utime(other, (100, 100))
        self.source.write_bytes(self.art.replace(b"VIBE", b"TEST"))
        self.assertEqual(self.action(), 0)
        self.assertEqual(other.stat().st_mtime, 100)
        before = self.target.stat().st_mtime_ns
        self.assertEqual(self.action(), 0)
        self.assertEqual(self.target.stat().st_mtime_ns, before)
        self.lp.assert_not_called()
        self.assertEqual(self.action("print-latest"), 0)
        self.lp.assert_called_once()
        self.assertEqual(self.lp.call_args.args[0],
            ["lp", "-d", "Test-1", "-n", "1", "-o", "media=Stock", "-o", "print-scaling=none",
             "-t", "label.pdf", "-"])
        self.assertEqual(self.lp.call_args.kwargs["input"], self.target.read_bytes())

    def test_invalid_revision_preserves_proof_and_blocks_print(self):
        self.assertEqual(self.action(), 0)
        original = self.target.read_bytes()
        self.source.write_bytes(self.art.replace(b"62mm", b"100%"))
        self.assertEqual(self.action(), 1)
        self.assertEqual(self.target.read_bytes(), original)
        self.assertEqual(self.action("print-latest"), 1)
        self.lp.assert_not_called()

    def test_rejected_candidate(self):
        with patch.object(stickers.cairosvg, "svg2pdf", return_value=b"bad pdf"):
            self.assertEqual(self.action(), 1)
        self.assertFalse(self.target.exists())
        rejected = next(Path("failures").rglob("*.pdf"))
        self.assertEqual(rejected.read_bytes(), b"bad pdf")
        self.assertTrue(rejected.with_suffix(".explanation.md").exists())

    def test_print_preconditions(self):
        self.assertEqual(self.action("print-latest"), 1)
        self.assertEqual(self.action(), 0)
        self.config.unlink()
        self.assertEqual(self.action("print-latest"), 1)
        self.config.write_text("printer: null")
        self.assertEqual(self.action("print-latest"), 1)
        self.lp.assert_not_called()
        self.config.write_text("printer: Mock")
        self.lp.return_value.returncode = 1
        self.assertEqual(self.action("print-latest"), 1)
        self.lp.assert_called_once()

    def test_interruption(self):
        with patch.object(stickers.cairosvg, "svg2pdf", side_effect=KeyboardInterrupt):
            self.assertEqual(self.action(), 130)
        report = next(Path("reports").glob("*.json"))
        self.assertEqual(json.loads(report.read_text())["status"], "interrupted")
        self.assertTrue(report.with_suffix(".md").exists())
        self.assertFalse(self.target.exists())

    def test_vscode(self):
        launch = json.loads((ROOT / ".vscode/launch.json").read_text())
        tasks = json.loads((ROOT / ".vscode/tasks.json").read_text())
        command, = launch["configurations"]
        self.assertEqual(command["command"], "sh scripts/run.sh build")
        commands = [[item["command"], *item["args"]] for item in tasks["tasks"]]
        self.assertIn(command["command"].split(), commands)
        for action in ("print-latest", "check-print", "print-history"):
            self.assertIn(["sh", "scripts/run.sh", action], commands)
        self.assertIn(["sh", "scripts/run.sh", "resolve-print", "${input:jobId}"], commands)
        self.assertIn(["python3", "scripts/bootstrap.py", "--setup-ql"], commands)
        self.assertIn(["python3", "scripts/bootstrap.py", "--setup-ql", "--check"], commands)

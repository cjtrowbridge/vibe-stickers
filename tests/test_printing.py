"""Exercise CUPS, USB delivery and durable job recovery without a printer.
All USB events and queue responses are simulated, including incomplete jobs.
"""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts import printing, ql_backend as ql


def packet(event=0, phase=0, width=62, fault=0):
    data = bytearray(32)
    data[:6] = b"\x80\x20B480"
    data[9:12] = bytes([fault, width, 10])
    data[18:20] = bytes([event, phase])
    return bytes(data)


def raster():
    header = bytes.fromhex("1b40 1b696101 1b692100 1b694d40 1b694b08 1b694100 "
                           "1b69642300 1b697a460a3e00 9b000000 0000")
    return bytes(350) + header + (b"g\x00Z" + b"\x10" * 90) * 155 + b"\x1a"


class USBTest(unittest.TestCase):
    def setUp(self):
        self.device = Mock()
        self.device.write.side_effect = lambda ep, data, timeout: len(data)

    def test_driver_contract(self):
        data = raster()
        self.assertEqual(ql.prepare(data), data)
        for invalid in (data[:-1], data + data, b"%PDF", data.replace(b"\x10", b"\0"),
                        data.replace(b"\x1bi!\x00", b"\x1bi!\x01")):
            with self.subTest(size=len(invalid)), self.assertRaises(ValueError):
                ql.prepare(invalid)

    def test_short_write_is_resumed_once_at_correct_offset(self):
        self.device.write.side_effect = [3, 2, 4]
        self.device.read.side_effect = [packet(6, 0), packet(), packet(6, 1), packet(1, 1)]
        result = ql.deliver(self.device, b"abcdef")
        self.assertIn("confirmed", result)
        calls = self.device.write.call_args_list
        self.assertEqual([c.args[1] for c in calls], [ql.REQUEST, b"abcdef", b"cdef"])
        self.assertTrue(all(0 < c.kwargs["timeout"] <= 10000 for c in calls))

    def test_failed_preflight_only_sends_query(self):
        for response in (packet(width=29), packet(fault=16), packet(6, 1), packet()[:12]):
            device = Mock()
            device.write.return_value = 3
            device.read.return_value = response
            with self.assertRaises((RuntimeError, ValueError)):
                ql.deliver(device, b"job")
            self.assertEqual(device.write.call_count, 1)
            self.assertEqual(device.write.call_args.args[1], ql.REQUEST)

    def test_incomplete_job_never_replayed(self):
        self.device.read.side_effect = [packet(), packet(6, 1), TimeoutError()]
        with self.assertRaises(TimeoutError):
            ql.deliver(self.device, b"job")
        self.assertEqual(self.device.write.call_count, 2)

    def test_zero_write_stops(self):
        self.device.write.side_effect = None
        self.device.write.return_value = 0
        with self.assertRaises(IOError):
            ql.deliver(self.device, b"job")

    def test_probe(self):
        self.device.read.return_value = packet()
        self.assertEqual(ql.deliver(self.device), "62 mm continuous")
        self.assertEqual(self.device.write.call_count, 1)


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(directory.name)
        self.report = Mock()
        self.config = Path("config.local.yaml")
        self.config.write_text("backend: ql-cups\nprinter: Vibe_QL800")
        self.run = self.enter_patch("run")
        self.render = self.enter_patch("render_ql")
        self.render.return_value = raster()
        self.queue = self.enter_patch("queue_check")
        self.direct = self.enter_patch("direct_check")
        self.ready = Mock(stderr=b"INFO: 62 mm continuous\n")
        self.accepted = Mock(stdout=b"request id is Vibe_QL800-42 (0 file(s))")

    def enter_patch(self, name):
        mocked = patch.object(printing, name)
        self.addCleanup(mocked.stop)
        return mocked.start()

    def submit(self, dry=False):
        printing.submit(Path("proof.pdf"), b"proof", (108, 34), self.report, dry)

    def rows(self):
        with printing.history() as db:
            return db.execute("SELECT spool,status FROM jobs").fetchall()

    def test_confirmed_job(self):
        completed = Mock(stdout=b"job-state (enum) = completed")
        self.run.side_effect = [self.ready, self.accepted, completed]
        self.submit()
        self.assertEqual(self.rows(), [(42, "device-confirmed")])
        self.assertEqual(self.run.call_args_list[1].args[1], raster())
        self.assertIn("ipp://localhost:631/jobs/42", self.run.call_args.args[0])

    def test_no_automatic_fallback_or_replay(self):
        self.run.side_effect = [self.ready, self.accepted, Mock(stdout=b"job-state (enum) = canceled")]
        with self.assertRaises(RuntimeError):
            self.submit()
        self.assertEqual(self.rows(), [(42, "uncertain")])
        self.config.write_text("backend: ql-usb\nprinter: Vibe_QL800")
        with self.assertRaisesRegex(RuntimeError, "Inspect job"):
            self.submit()
        with self.assertRaises(ValueError):
            printing.review(self.report, 2)
        printing.review(self.report, 1)
        self.assertEqual(self.rows(), [(42, "reviewed")])
        self.assertEqual(self.run.call_count, 3)

    def test_ambiguous_submission_or_interrupt(self):
        for error in [TimeoutError(), KeyboardInterrupt()]:
            self.run.side_effect = [self.ready, error]
            with self.assertRaises(type(error)):
                self.submit()
            self.assertEqual(self.rows()[-1], (None, "uncertain"))
            printing.review(self.report, len(self.rows()))

    def test_dry_run_and_wrong_roll(self):
        self.run.side_effect = [self.ready, Mock(stderr=b"INFO: 29 mm continuous")]
        self.submit(True)
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.run.call_count, 2)

    def test_exclusive_access(self):
        with printing.history():
            with self.assertRaisesRegex(RuntimeError, "active"):
                self.submit()
        self.run.assert_not_called()

    def test_direct_requires_confirmation(self):
        self.config.write_text("backend: ql-usb\nprinter: Vibe_QL800")
        self.run.side_effect = [self.ready, Mock(stderr=b"USB accepted 100 bytes")]
        with self.assertRaisesRegex(RuntimeError, "completion"):
            self.submit()
        self.assertEqual(self.rows(), [(None, "uncertain")])
        self.assertEqual(self.run.call_args.args[0][-1], "--direct")

    def test_direct_success(self):
        self.config.write_text("backend: ql-usb\nprinter: Vibe_QL800")
        self.run.side_effect = [self.ready, Mock(stderr=b"INFO: QL-800 confirmed printing completed")]
        self.submit()
        self.direct.assert_called_once_with("Vibe_QL800")
        self.assertEqual(self.rows(), [(None, "device-confirmed")])

    def test_bad_config(self):
        for config in ["backend: ql-cups\nprinter: Other", "printer: Vibe_QL800",
                       "printer: Demo\noptions: {copies: 2}", "printer: Test\nbackend: unknown"]:
            self.config.write_text(config)
            with self.assertRaises(ValueError):
                self.submit()
        self.run.assert_not_called()


class QueueTest(unittest.TestCase):
    @patch("scripts.printing.subprocess.run")
    def test_direct_respects_pending_work(self, runner):
        runner.return_value = Mock(returncode=0, stdout=b"Vibe_QL800-123")
        with self.assertRaisesRegex(RuntimeError, "existing"):
            printing.direct_check("Vibe_QL800")

    @patch("scripts.printing.run")
    def test_rejects_incorrect_queue(self, runner):
        runner.return_value = Mock(stdout=b"device for Vibe_QL800: usb://somewhere")
        with self.assertRaisesRegex(ValueError, "URI"):
            printing.queue_check("Vibe_QL800")

    @patch("scripts.printing.run")
    def test_wrong_page_size(self, runner):
        with self.assertRaisesRegex(ValueError, "exceeds"):
            printing.render_ql(b"pdf", (210, 110))
        runner.assert_not_called()


class TimeoutTest(unittest.TestCase):
    @patch("scripts.printing.subprocess.run", side_effect=subprocess.TimeoutExpired("lp", 1))
    def test_timeout(self, runner):
        with self.assertRaises(TimeoutError):
            printing.run(["lp"], timeout=1)
        self.assertEqual(runner.call_count, 1)

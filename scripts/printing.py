"""Coordinate local print delivery, dry runs and explicit recovery.
Serialize jobs and persist uncertain outcomes before any submission.
Use CUPS by default. The QL profile renders offline and checks the device.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import io
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import time

import yaml
from PIL import Image, ImageOps

from scripts import ql_backend

HOST = "localhost:631"
BACKEND = "/usr/lib/cups/backend/vibeql"
PPD = ".agentic-pipelines/QL800.ppd"


def settings():
    path = Path("config.local.yaml")
    if not path.exists():
        raise ValueError("Copy config.sample.yaml to config.local.yaml and set printer")
    try:
        config = yaml.safe_load(path.read_bytes())
    except yaml.YAMLError:
        raise ValueError("Invalid YAML in config.local.yaml") from None
    if not isinstance(config, dict):
        raise ValueError("Expected a mapping in config.local.yaml")
    name = config.get("printer")
    if not isinstance(name, str) or not re.fullmatch(r"[\w.][\w.-]*", name):
        raise ValueError("Set printer in config.local.yaml to a CUPS queue name")
    mode = config.get("backend", "cups")
    if mode not in ("cups", "ql-cups", "ql-usb"):
        raise ValueError("Choose cups, ql-cups or ql-usb")
    if mode != "cups" and name != "Vibe_QL800":
        raise ValueError("Use the dedicated Vibe_QL800 queue for the QL profile")
    if mode == "cups" and name.lower() == "vibe_ql800":
        raise ValueError("Select ql-cups for the managed QL queue")
    options = config.get("options", {})
    if not isinstance(options, dict):
        raise ValueError("Expected a mapping of CUPS options")
    if mode != "cups" and options not in ({}, {"print-scaling": "none"}):
        raise ValueError("The managed QL profile controls media, scaling and cutting")
    flags = []
    for key, value in options.items():
        if not isinstance(key, str) or not re.fullmatch(r"[\w.-]+", key):
            raise ValueError("Invalid CUPS option name")
        if not isinstance(value, (str, int, float)) or key.lower() in ("copies", "job-hold-until"):
            raise ValueError("Expected scalar, single-copy CUPS options")
        flags.extend(["-o", f"{key}={value}"])
    return name, mode, flags


def run(args, data=None, timeout=10):
    try:
        result = subprocess.run(args, input=data, capture_output=True, timeout=timeout,
                                env=dict(os.environ, LC_ALL="C"))
    except subprocess.TimeoutExpired:
        raise TimeoutError(f"{Path(args[0]).name} timed out") from None
    if result.returncode:
        detail = ""
        if args[0] == BACKEND:
            detail = result.stderr.decode(errors="replace").strip().splitlines()[-1:]
        raise RuntimeError(f"{Path(args[0]).name} failed ({result.returncode}) " + "".join(detail))
    return result


def queue_check(name):
    dest = run(["lpstat", "-h", HOST, "-v", name]).stdout.decode().strip()
    if dest != f"device for {name}: {ql_backend.URI}":
        raise ValueError("Unexpected QL printer URI")
    if run(["lpstat", "-h", HOST, "-o", name]).stdout.strip():
        raise ValueError("Resolve existing QL queue jobs first")
    if b"is idle." not in run(["lpstat", "-h", HOST, "-p", name]).stdout:
        raise ValueError("QL queue is busy or disabled")
    if not run(["lpstat", "-h", HOST, "-a", name]).stdout.startswith(f"{name} accepting requests".encode()):
        raise ValueError("QL queue is rejecting jobs")


def direct_check(name):
    # When CUPS is reachable, do not let direct mode jump a queued job.
    result = subprocess.run(["lpstat", "-h", HOST, "-o", name], timeout=5,
                            capture_output=True, env=dict(os.environ, LC_ALL="C"))
    if result.stdout.strip():
        raise RuntimeError("Resolve existing QL queue jobs before direct printing")
    if result.returncode and b"scheduler is not running" not in result.stderr.lower():
        raise RuntimeError("Could not verify local queue state before direct printing")


def render_ql(pdf, points):
    width, height = [round(p * 25.4 / 72, 3) for p in points]
    if width > 62 or height > 994:
        raise ValueError("Page exceeds 62 mm tape profile. Review orientation and size.")
    # Allow for 3 mm feed margins. Never shrink artwork to fit the roll.
    length = max(19, math.ceil(height + 6))
    args = ["/usr/sbin/cupsfilter", "-p", PPD, "-e", "-m", "printer/Vibe_QL800",
            "-i", "application/pdf", "-o", f"media=Custom.62x{length}mm",
            "-o", "orientation-requested=3", "-o", "print-scaling=none"]
    data = ql_backend.prepare(run(args, pdf, timeout=30).stdout)
    check_bounds(pdf, data)
    return data


def check_bounds(pdf, data):
    """Compare visible dimensions of the PDF and the final monochrome raster."""
    result = run(["pdftoppm", "-singlefile", "-gray", "-r", "300", "-"], pdf, timeout=30)
    source = ImageOps.invert(Image.open(io.BytesIO(result.stdout))).getbbox()
    rows = data[data.index(b"g\x00Z"):-1]
    bits = b"".join(rows[n+3:n+93] for n in range(0, len(rows), 93))
    actual = Image.frombytes("1", (720, len(rows) // 93), bits).getbbox()
    if not source or not actual:
        raise ValueError("Empty artwork")
    for axis in (0, 1):
        reference = source[axis+2] - source[axis]
        rendered = actual[axis+2] - actual[axis]
        if abs(reference - rendered) > 3:
            raise ValueError("Driver changed visible dimensions. Check fit and clipping.")


def wait_for_job(number):
    deadline = time.monotonic() + 65
    while time.monotonic() < deadline:
        args = ["ipptool", "-tv", "-T", "5", f"ipp://{HOST}/jobs/{number}",
                "get-job-attributes.test"]
        result = run(args).stdout.decode(errors="replace")
        match = re.search(r"job-state \(enum\) = ([\w-]+)", result)
        if not match:
            raise ValueError("Job state unavailable")
        state = match[1]
        if state == "completed":
            if "job-completed-with-errors" in result:
                raise RuntimeError("Queue reported errors")
            return
        if state not in ("pending", "processing"):
            raise RuntimeError(f"CUPS job is {state}")
        time.sleep(0.5)
    raise TimeoutError("Timed out waiting for CUPS completion")


@contextmanager
def history():
    root = Path("state")
    root.mkdir(exist_ok=True)
    with (root / "printing.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another print operation is active") from None
        db = sqlite3.connect(root / "printing.sqlite3", isolation_level=None)
        try:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                proof TEXT, digest TEXT, backend TEXT, spool INTEGER, status TEXT)""")
            yield db
        finally:
            db.close()


def review(report, resolve=None):
    with history() as db:
        if resolve is not None:
            row = db.execute("UPDATE jobs SET status='reviewed' WHERE id=? AND status='uncertain'",
                             (resolve,))
            if not row.rowcount:
                raise ValueError("No matching uncertain job")
            report.log(f"Marked job {resolve} reviewed. No job was sent or cancelled.")
        for row in db.execute("SELECT id,created,proof,backend,spool,status FROM jobs ORDER BY id DESC LIMIT 20"):
            report.log(f"#{row[0]} {row[1]} UTC {row[2]} {row[3]} spool={row[4]} {row[5]}")
        report.log("Print history checked", "success")


def dispatch(db, job_id, name, mode, flags, path, payload, report):
    if mode == "ql-usb":
        result = run([BACKEND, "--direct"], payload, timeout=60)
        if b"confirmed printing completed" not in result.stderr:
            raise RuntimeError("Missing device completion")
        return "device-confirmed"
    args = ["lp"]
    if mode == "ql-cups":
        args.extend(["-h", HOST, "-o", "raw"])
    args.extend(["-d", name, "-n", "1", *flags, "-t", path.name, "-"])
    response = run(args, payload).stdout.decode(errors="replace")
    match = re.search(r"request id is " + re.escape(name) + r"-(\d+)\b", response, re.I)
    if not match:
        raise RuntimeError("Missing CUPS job ID")
    number = int(match[1])
    db.execute("UPDATE jobs SET spool=? WHERE id=?", (number, job_id))
    report.log(f"CUPS accepted job {number}")
    if mode == "cups":
        return "submitted"
    wait_for_job(number)
    return "device-confirmed"


def submit(path, pdf, points, report, dry_run=False):
    name, mode, flags = settings()
    with history() as db:
        uncertain = db.execute("SELECT id FROM jobs WHERE status='uncertain'").fetchone()
        if uncertain:
            raise RuntimeError(f"Inspect job {uncertain[0]} and resolve it before another submission")
        payload = pdf
        if mode != "cups":
            report.log("Rendering one QL page with the installed ptouch driver")
            payload = render_ql(pdf, points)
            flags = []
            if mode == "ql-cups":
                queue_check(name)
            else:
                direct_check(name)
            status = run([BACKEND, "--status"]).stderr.decode(errors="replace").strip()
            if status != "INFO: 62 mm continuous":
                raise ValueError(f"Expected 62 mm continuous tape. Device response: {status}")
            report.log(f"QL-800 ready with 62 mm continuous tape. Prepared {len(payload)} bytes.")
        elif dry_run:
            run(["lpstat", "-p", name])
        if dry_run:
            report.log("Preflight passed. No job sent.", "success")
            return
        digest = hashlib.sha256(pdf).hexdigest()
        job = db.execute("INSERT INTO jobs(proof,digest,backend,status) VALUES(?,?,?,'uncertain')",
                         (str(path), digest, mode))
        report.log(f"Sending one copy as local job {job.lastrowid} via {mode}")
        try:
            outcome = dispatch(db, job.lastrowid, name, mode, flags, path, payload, report)
        except (Exception, KeyboardInterrupt):
            report.log(f"Job {job.lastrowid} uncertain. Check print-history and physical output before retrying.",
                       "uncertain")
            raise
        db.execute("UPDATE jobs SET status=? WHERE id=?", (outcome, job.lastrowid))
        report.log(f"Job {job.lastrowid} {outcome}", "success")

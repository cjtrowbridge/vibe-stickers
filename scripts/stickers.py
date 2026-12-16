"""Render versioned SVGs to PDF or submit the latest proof via CUPS.
Run through run.sh from the host root. Keep reports and cache local,
validate page dimensions before replacement and never modify designs.
"""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import time

import cairosvg
from defusedxml import ElementTree
from pypdf import PdfReader
import yaml

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import printing

POINTS = {"mm": 72 / 25.4, "cm": 72 / 2.54, "in": 72, "pt": 1, "px": 72 / 96}


def local(path):
    if path.absolute() != path.resolve():
        raise ValueError(f"Expected a local path without symlinks: {path}")
    return path


def save(path, data):
    local(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.close()
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


class Report:
    def __init__(self, action):
        self.base = Path("reports") / f"{time.time_ns()}-{action}"
        self.events = []

    def log(self, message, status="running"):
        print(message, flush=True)
        self.events.append(message)
        record = {"status": status, "events": self.events}
        save(self.base.with_suffix(".json"), json.dumps(record, indent=2).encode())
        narrative = f"# Sticker run ({status})\n\n" + "\n".join(f"- {e}" for e in self.events)
        save(self.base.with_suffix(".md"), (narrative + "\n").encode())


def size(svg, units):
    root = ElementTree.fromstring(svg)
    if root.tag.split("}")[-1] != "svg":
        raise ValueError("Expected an SVG root")
    points = []
    for key in ("width", "height"):
        value = root.get(key, "").strip()
        match = re.fullmatch(r"(\d+(?:\.\d*)?|\.\d+)([a-z]*)", value)
        if not match or (match[2] or "px") not in units:
            raise ValueError(f"Set an absolute SVG {key}, preferably in mm")
        length = float(match[1]) * POINTS[match[2] or "px"]
        if not math.isfinite(length) or length <= 0:
            raise ValueError(f"Invalid SVG {key}")
        points.append(length)
    return points


def check_pdf(data, expected):
    pages = PdfReader(io.BytesIO(data), strict=True).pages
    if len(pages) != 1:
        raise ValueError("Expected a single PDF page")
    box = pages[0].mediabox
    actual = [float(box.width), float(box.height)]
    if any(abs(a - b) > 0.01 for a, b in zip(actual, expected)):
        raise ValueError("PDF page dimensions differ from SVG")


def rejected(relative, data, reason):
    folder = local(Path("failures") / relative.parent)
    folder.mkdir(parents=True, exist_ok=True)
    sequence = 1
    while True:
        path = folder / f"{relative.stem}.{sequence:06}.rejected.pdf"
        if not path.exists():
            break
        sequence += 1
    save(path, data)
    note = (f"PDF validator rejected {relative}: {reason}\n"
            f"SHA-256 {hashlib.sha256(data).hexdigest()}\n"
            "No automatic retry. Inspect page count and size before rebuilding.\n")
    save(path.with_suffix(".explanation.md"), note.encode())
    return path


def signature(svg, pdf):
    source = hashlib.sha256(svg + cairosvg.__version__.encode()).hexdigest()
    return f"{source} {hashlib.sha256(pdf).hexdigest()}".encode()


def build(source, output, units, report):
    files = list(source.glob("*/*/*.svg"))
    report.log(f"Discovered {len(files)} SVGs")
    count = 0
    for path in sorted(files, key=lambda p: (p.stat().st_mtime_ns, p)):
        report.log(f"Checking {path}")
        svg = local(path).read_bytes()
        expected = size(svg, units)
        relative = path.relative_to(source).with_suffix(".pdf")
        target = local(output / relative)
        stamp = local(Path("state") / relative.with_suffix(".sha256"))
        if target.exists() and stamp.exists():
            if stamp.read_bytes() == signature(svg, target.read_bytes()):
                report.log(f"Unchanged {target}")
                continue
        report.log(f"Rendering and validating {target}")
        pdf = cairosvg.svg2pdf(bytestring=svg)
        try:
            check_pdf(pdf, expected)
        except Exception as error:
            evidence = rejected(relative, pdf, error)
            report.log(f"Rejected {evidence} with {evidence.with_suffix('.explanation.md')}")
            raise
        save(target, pdf)
        save(stamp, signature(svg, pdf))
        count += 1
        report.log(f"Built {target}")
    report.log(f"Built {count} of {len(files)} proofs", "success" if count else "no-op")


def print_latest(source, output, units, report, dry_run=False):
    files = list(output.glob("*/*/*.pdf"))
    if not files:
        raise ValueError("No proofs found. Build sticker proofs first.")
    path = local(max(files, key=lambda p: (p.stat().st_mtime_ns, p)))
    report.log(f"Selected {path}")
    relative = path.relative_to(output)
    svg = local(source / relative.with_suffix(".svg")).read_bytes()
    pdf = path.read_bytes()
    stamp = local(Path("state") / relative.with_suffix(".sha256"))
    if not stamp.exists() or stamp.read_bytes() != signature(svg, pdf):
        raise ValueError("Proof is stale or modified. Rebuild and review before printing.")
    points = size(svg, units)
    check_pdf(pdf, points)
    printing.submit(path, pdf, points, report, dry_run)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = ["build", "print-latest", "check-print", "print-history", "resolve-print"]
    parser.add_argument("action", choices=actions)
    parser.add_argument("job", nargs="?", type=int)
    args = parser.parse_args()
    action = args.action
    if (action == "resolve-print") != (args.job is not None):
        parser.error("Only resolve-print requires a local job number")
    report = Report(action)
    try:
        report.log(f"Starting {action}")
        if action in ("print-history", "resolve-print"):
            printing.review(report, args.job)
            return 0
        contract = yaml.safe_load(Path("pipeline.yaml").read_bytes())
        source = local(Path(contract["source"]))
        output = local(Path(contract["output"]))
        if source.parent != Path(".") or output.parent != Path(".") or source == output:
            raise ValueError("Use separate top-level source and output directories")
        if not source.is_dir():
            raise ValueError(f"Missing {source} directory")
        if action == "build":
            build(source, output, contract["dimensions"], report)
        else:
            print_latest(source, output, contract["dimensions"], report, action == "check-print")
        return 0
    except KeyboardInterrupt:
        report.log("Interrupted. Check the queue before repeating a print.", "interrupted")
        return 130
    except Exception as error:
        report.log(f"Failed: {error}", "failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())

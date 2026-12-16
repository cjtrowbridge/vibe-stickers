"""Check or repair the sticker workspace from the repository root.
Use Git, a private Python environment and the framework's hook installer.
Check mode performs read-only probes and never contacts a printer.
"""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
FRAMEWORK = ROOT / "agentic-pipelines"
PYTHON = ROOT / ".venv/bin/python"
HOOK = FRAMEWORK / "scripts/install_source_governance_hook.py"
STAMP = ROOT / ".venv/requirements.sha256"


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def framework_ready():
    status = subprocess.check_output(["git", "submodule", "status", "agentic-pipelines"])
    return status.startswith(b" ") and HOOK.is_file()


def init_framework():
    if not HOOK.exists():
        run("git", "submodule", "update", "--init", "--", "agentic-pipelines")
    else:
        print("Check local submodule changes before updating the pinned revision.")


def fingerprint():
    files = [ROOT / "requirements.txt", FRAMEWORK / "requirements.txt"]
    return hashlib.sha256(b"".join(path.read_bytes() for path in files)).hexdigest()


def dependencies_ready():
    if not STAMP.exists() or STAMP.read_text() != fingerprint():
        return False
    if not PYTHON.is_file():
        return False
    imports = "import cairosvg, defusedxml, jsonschema, pypdf, yaml"
    return subprocess.call([PYTHON, "-IB", "-c", imports]) == 0


def install():
    digest = fingerprint()
    run(sys.executable, "-m", "venv", "--without-pip", ".venv")
    # Debian can ship venv without ensurepip. Run a verified pip wheel locally.
    wheel = ROOT / ".venv/pip.whl"
    expected = "c46efd13b6aa8279f33f2864459c8ce587ea6a1a59ee20de055868d8f7688f7f"
    if not wheel.exists() or hashlib.sha256(wheel.read_bytes()).hexdigest() != expected:
        url = "https://files.pythonhosted.org/packages/py3/p/pip/pip-25.0.1-py3-none-any.whl"
        with urllib.request.urlopen(url, timeout=30) as response:
            data = response.read()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("Unexpected pip checksum")
        wheel.write_bytes(data)
    env = dict(os.environ, PYTHONPATH=str(wheel))
    run(PYTHON, "-m", "pip", "--isolated", "install", "--disable-pip-version-check",
        "--no-cache-dir", "--force-reinstall", "-r", "requirements.txt", env=env)
    STAMP.write_text(digest)


def hook_ready():
    return subprocess.call([PYTHON, "-B", HOOK, "--check"]) == 0


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--setup-ql", action="store_true",
                        help="Configure a Debian USB QL-800 queue using sudo for system changes")
    args = parser.parse_args()
    checks = [
        ("Pinned framework", framework_ready, init_framework),
        ("Python packages and Cairo", dependencies_ready, install),
        ("Pre-commit hook", hook_ready, lambda: run(PYTHON, HOOK)),
    ]
    if args.setup_ql:
        import ql_setup
        checks.extend(ql_setup.checks())
    failures = 0
    for name, probe, repair in checks:
        if failures and not args.check:
            print("FAIL", name, "(blocked by previous requirement)")
            failures += 1
            continue
        try:
            ready = probe()
            if not ready and not args.check:
                print("Setting up", name, flush=True)
                repair()
                ready = probe()
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            print(error)
            ready = False
        print("PASS" if ready else "FAIL", name, flush=True)
        if not ready:
            failures += 1
    print(f"{len(checks) - failures} passed, {failures} failed")
    return int(bool(failures))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("Setup interrupted")
        sys.exit(130)

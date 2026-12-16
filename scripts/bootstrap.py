"""Stable setup command for developers and VS Code.
Forward arguments and the exit status to the selected host implementation.
"""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    version = Path(__file__).with_name("bootstrap-v1.py")
    try:
        sys.exit(subprocess.call([sys.executable, "-B", str(version), *sys.argv[1:]]))
    except KeyboardInterrupt:
        print("Bootstrap interrupted")
        sys.exit(130)

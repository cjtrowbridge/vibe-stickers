"""Optional Debian 13 printer setup invoked only by bootstrap --setup-ql.
Install the distribution driver and an unprivileged, local-only CUPS backend.
Leave unrelated queues, default printer and user configuration alone.
"""
import os
from pathlib import Path
import subprocess
import tempfile

BACKEND = Path("/usr/lib/cups/backend/vibeql")
DRIVER = Path("/usr/lib/cups/driver/ptouch")
RULE = Path("/etc/udev/rules.d/71-vibe-ql800.rules")
ACCESS = b'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="04f9", ATTR{idProduct}=="209b", TAG+="uaccess"\n'
QUEUE = "Vibe_QL800"
URI = "vibeql:/QL-800"
PPD = Path(".agentic-pipelines/QL800.ppd")
HOST = "localhost:631"


def command(*args, timeout=30):
    return subprocess.check_output(args, timeout=timeout, env=dict(os.environ, LC_ALL="C"))


def admin(*args, timeout=30):
    print("Administrator action:", args[0], flush=True)
    command("sudo", "--", *args, timeout=timeout)


def packages():
    return (DRIVER.exists() and Path("/usr/lib/cups/filter/foomatic-rip").exists()
            and Path("/usr/bin/ipptool").exists() and Path("/usr/bin/pdftoppm").exists()
            and subprocess.call(["/usr/bin/python3", "-I", "-c", "import usb.core, usb.backend.libusb1"]) == 0)


def install_packages():
    if "ID=debian" not in Path("/etc/os-release").read_text():
        raise ValueError("Automatic QL setup supports Debian. Install equivalent packages manually.")
    admin("/usr/bin/apt-get", "install", "-y", "--no-install-recommends", "--no-upgrade",
          "printer-driver-ptouch", "python3-usb", "cups-filters", "cups-ipp-utils",
          "poppler-utils", timeout=240)


def backend_bytes():
    return Path(__file__).with_name("ql_backend.py").read_bytes()


def backend_ready():
    return (BACKEND.is_file() and BACKEND.read_bytes() == backend_bytes()
            and BACKEND.stat().st_mode & 0o777 == 0o755 and RULE.is_file()
            and RULE.read_bytes() == ACCESS)


def install_backend():
    for path, data, mode in [(BACKEND, backend_bytes(), "0755"), (RULE, ACCESS, "0644")]:
        if path.is_symlink():
            raise ValueError(f"Refusing symlink at {path}")
        if path.exists() and path.read_bytes() == data and path.stat().st_mode & 0o777 == int(mode, 8):
            continue
        if path.exists() and (path == RULE or b"Installed as the unprivileged CUPS vibeql backend" not in path.read_bytes()):
            raise ValueError(f"Unexpected existing file at {path}")
        with tempfile.NamedTemporaryFile() as source:
            source.write(data)
            source.flush()
            admin("/usr/bin/install", "-o", "root", "-g", "root", "-m", mode, source.name, path)
    admin("/usr/bin/udevadm", "control", "--reload-rules")
    admin("/usr/bin/udevadm", "trigger", "--action=change", "--subsystem-match=usb",
          "--attr-match=idVendor=04f9", "--attr-match=idProduct=209b", "--settle")


def driver_ppd():
    driver = "ptouch:0/ppd/ptouch-driver/Brother-QL-800-ptouch-ql.ppd"
    data = command(DRIVER, "cat", driver)
    disabled = b"StatusNoti&&\nfication=1 "
    if data.count(disabled) != 1:
        raise ValueError("Review changed ptouch notification settings before installing")
    return data.replace(disabled, b"StatusNoti&&\nfication=0 ")


def destinations():
    result = subprocess.run(["lpstat", "-h", HOST, "-v"], env=dict(os.environ, LC_ALL="C"),
                            timeout=10, capture_output=True, text=True)
    if result.returncode and "No destinations added" not in result.stderr:
        raise ValueError("Local CUPS scheduler unavailable")
    return [line for line in result.stdout.splitlines() if line.startswith(f"device for {QUEUE}: ")]


def queue_ready():
    return (destinations() == [f"device for {QUEUE}: {URI}"] and PPD.is_file()
            and PPD.read_bytes() == driver_ppd())


def configure_queue():
    existing = destinations()
    if existing and existing != [f"device for {QUEUE}: {URI}"]:
        raise ValueError("Queue name already in use")
    if existing and command("lpstat", "-h", HOST, "-o", QUEUE).strip():
        raise ValueError("Resolve pending jobs before updating the queue")
    PPD.parent.mkdir(exist_ok=True)
    PPD.write_bytes(driver_ppd())
    admin("/usr/sbin/lpadmin", "-h", HOST, "-p", QUEUE, "-v", URI, "-P", str(PPD.resolve()),
          "-o", "printer-is-shared=false", "-o", "printer-error-policy=abort-job", "-E")


def checks():
    return [
        ("QL driver and USB dependencies", packages, install_packages),
        ("QL backend and local seat USB access", backend_ready, install_backend),
        ("Private QL CUPS queue", queue_ready, configure_queue),
    ]

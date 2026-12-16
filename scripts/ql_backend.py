#!/usr/bin/python3 -I
"""Deliver one validated Debian ptouch raster through PyUSB, or check the roll.
Installed as the unprivileged CUPS vibeql backend. No workspace imports,
shell commands, persistent configuration or device reset in this process.
"""
import contextlib
import os
import sys
import time
from pathlib import Path

URI = "vibeql:/QL-800"
LIMIT = 1200000
REQUEST = b"\x1biS"


def decode(data):
    if len(data) != 32 or data[:6] != b"\x80\x20B480":
        raise ValueError("Invalid QL-800 status packet")
    if data[8] or data[9] or data[18] == 2:
        raise ValueError(f"Printer error flags {data[8]:02x}/{data[9]:02x}")
    kind = {10: "continuous", 74: "continuous", 11: "die-cut", 75: "die-cut"}.get(data[11])
    if not kind or not data[10] or bool(data[17]) != (kind == "die-cut"):
        raise ValueError("Missing or unrecognized media")
    return (data[10], kind, data[17]), data[18], data[19]


def prepare(job):
    # Restrict this backend to one monochrome QL page from the ptouch PPD.
    # Reject raw PDF, additional commands, incomplete rows and multiple copies.
    prefix = (b"\x1b@\x1bia\x01\x1bi!\x00\x1biM\x40"
              b"\x1biK\x08\x1biA\x00\x1bid\x23\x00\x1bizF\x0a\x3e\x00")
    data = job.lstrip(b"\x00")
    if not data.startswith(prefix) or len(job) - len(data) != 350:
        raise ValueError("Expected QL-800 ptouch 62 mm continuous single-page header")
    start = len(prefix)
    count = int.from_bytes(data[start:start+4], "little")
    rows = data[start+6:-1]
    if data[start+4:start+6] != bytes(2) or data[-1:] != b"\x1a":
        raise ValueError("Missing page terminator")
    if not 150 <= count <= 11741 or len(rows) != count * 93:
        raise ValueError("Incorrect raster length")
    if any(rows[n:n+3] != b"g\x00Z" for n in range(0, len(rows), 93)):
        raise ValueError("Unexpected raster command")
    if not any(any(rows[n+3:n+93]) for n in range(0, len(rows), 93)):
        raise ValueError("Refusing an empty label")
    return job


@contextlib.contextmanager
def connection():
    import usb.core
    import usb.util

    devices = list(usb.core.find(find_all=True, idVendor=0x04f9, idProduct=0x209b))
    if len(devices) != 1:
        raise RuntimeError("Expected exactly one USB QL-800")
    device = devices[0]
    detached = False
    claimed = False
    try:
        if device.is_kernel_driver_active(0):
            device.detach_kernel_driver(0)
            detached = True
        usb.util.claim_interface(device, 0)
        claimed = True
        yield device
    finally:
        try:
            if claimed:
                usb.util.release_interface(device, 0)
        finally:
            if detached:
                device.attach_kernel_driver(0)
            usb.util.dispose_resources(device)


def remaining(end):
    left = end - time.monotonic()
    if left <= 0:
        raise TimeoutError("QL-800 deadline exceeded")
    return max(1, int(left * 1000))


def send(device, data, end):
    offset = 0
    while offset < len(data):
        chunk = data[offset:offset+16384]
        written = device.write(0x02, chunk, timeout=remaining(end))
        if not 0 < written <= len(chunk):
            raise IOError("Invalid USB transfer count")
        offset += written
        if data != REQUEST:
            print(f"INFO: Transferred {offset}/{len(data)} bytes", file=sys.stderr, flush=True)


def receive(device, end):
    while True:
        data = bytes(device.read(0x81, 32, timeout=remaining(end)))
        if data:
            return decode(data)
        time.sleep(0.03)


def deliver(device, job=None):
    end = time.monotonic() + 5
    send(device, REQUEST, end)
    while True:
        media, event, phase = receive(device, end)
        if (event, phase) == (0, 0):
            break
        if (event, phase) != (6, 0):
            raise RuntimeError("Unexpected pending printer event")
    width, kind, length = media
    detail = f"{width} mm {kind}" if not length else f"{width} x {length} mm {kind}"
    if job is None:
        return detail
    if media != (62, "continuous", 0):
        raise ValueError(f"Loaded {detail}. This queue requires 62 mm continuous.")
    send(device, job, time.monotonic() + 10)
    end = time.monotonic() + 40
    while True:
        stock, event, phase = receive(device, end)
        if stock != media:
            raise RuntimeError("Media changed during job")
        if event == 1:
            return "QL-800 confirmed printing completed"
        if event not in (5, 6):
            raise RuntimeError("Unexpected status during printing")


def main(args):
    if not args:
        print(f'direct {URI} "Brother QL-800" "Vibe QL-800 (62 mm continuous)"')
        return
    if args == ["--status"]:
        job = None
    elif args == ["--direct"]:
        job = prepare(sys.stdin.buffer.read(LIMIT + 1))
    else:
        if len(args) not in (5, 6) or args[3] != "1" or os.environ.get("DEVICE_URI") != URI:
            raise ValueError("Expected one CUPS job for vibeql")
        if len(args) == 6:
            with Path(args[5]).open("rb") as stream:
                payload = stream.read(LIMIT + 1)
        else:
            payload = sys.stdin.buffer.read(LIMIT + 1)
        # A dedicated non-printing diagnostic exercises the real CUPS path.
        job = None if payload == b"VIBEQL-STATUS-ONLY\n" else prepare(payload)
    with connection() as device:
        message = deliver(device, job)
    print("INFO: " + message, file=sys.stderr)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except KeyboardInterrupt:
        print("ERROR: Interrupted", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(5)  # CUPS_BACKEND_CANCEL prevents automatic retry.

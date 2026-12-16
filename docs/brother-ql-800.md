# Brother QL-800 discovery and print checks

**Find the device and read its current roll before asking the operator.** Start on the computer physically connected to the printer. A remote development container, VM or sandbox may see a different CUPS server or no USB devices. Use authorized host access when needed. Discovery never authorizes a test print, queue change, reset or retry.

## Managed queue

For the Debian 13 profile, start with **Check latest proof and printer** or `sh scripts/run.sh check-print` on the USB host. This performs no submission. To inspect just the roll on an idle, configured host, run `/usr/lib/cups/backend/vibeql --status`. Run one probe at a time.

### Setup and scope

Use a machine with CUPS 2.x running locally, Python 3, sudo and a local desktop session. Run `python3 scripts/bootstrap.py --setup-ql --check` for inventory, then `python3 scripts/bootstrap.py --setup-ql` to apply missing requirements. Ordinary build and print commands never run the administrative installer.

- The explicit installer uses Debian packages for the ptouch driver, PyUSB, CUPS filters and IPP tools, and Poppler. Existing system packages are retained. This implementation requires the classic PPD and filter support present on Debian 13.
- It installs the [backend](../scripts/ql_backend.py) as root-owned, mode 0755 at `/usr/lib/cups/backend/vibeql` so CUPS runs it as an unprivileged service user. A narrowly matched `/etc/udev/rules.d/71-vibe-ql800.rules` grants the active local seat access to QL-800 USB devices. Headless sessions may require separate access provisioning.
- It creates the unshared `Vibe_QL800` queue on localhost with URI `vibeql:/QL-800` and abort-on-error policy. It leaves the default queue unchanged. The installer generates an ignored `.agentic-pipelines/QL800.ppd` from the distribution driver and enables automatic status notifications. Re-run setup after backend or driver changes. Never run the full workspace as root.
- Select `backend: ql-cups` and `printer: Vibe_QL800` in the local YAML. The profile owns the media, resolution and cut settings. It checks for an idle queue, renders at 300 dpi and validates the single-page raster before sending it. It compares the printed artwork bounds with an independent PDF raster, allowing three pixels of rounding and antialiasing difference on each axis. Inspect the design separately for internal detail. Very light or edge-to-edge art can fail these checks.
- CUPS receives the already filtered raster with the raw option to avoid a second conversion. The backend checks the command layout and roll again while holding the USB interface, transfers the buffered page and waits for completion. A failed backend exits with CUPS cancellation status. Successful submission is followed by IPP job polling. The managed queue is intended for this workflow.
- For an explicitly selected direct transfer, first inspect all pending queue and local jobs. With the same driver and backend installed, set `backend: ql-usb` and retain the same printer name. This runs the checked transport directly with the prepared raster. Restore `ql-cups` afterward. A timeout never triggers automatic failover.
- To retire the integration, first reconcile any unsettled jobs. An administrator can remove the dedicated queue with `sudo lpadmin -x Vibe_QL800`, then remove only the two managed files above and reload udev rules. Leave shared packages installed. Disconnect and reconnect the idle device after removing the rule.

See [local job history and recovery](../README.md#interrupted-or-uncertain-jobs) for the review step. If the site has other models or multiple QL-800s, use an explicitly configured PDF-capable queue until the hardware profile supports that topology.

## 1. Identify the device and check for existing work

Read the ignored `config.local.yaml` locally. Treat the queue name as a lead. Keep local names, URIs, serial numbers and diagnostics out of committed files. A missing configuration or `printer: null` means the print task has no destination. The printer can still be connected.

On Linux or macOS with CUPS, run these on the host.

```sh
lpstat -H
lpstat -r
lpstat -p -d
lpstat -v
lpstat -o
```

- Check the server, scheduler, configured queues, device URIs and outstanding jobs in that order. Compare the USB URI model and serial to the intended physical printer. A running scheduler with no destinations means no queues have been added on that server.
- On Linux, check `lsusb`, `lsusb -t` and `lsusb -d 04f9:209b`. The last command targets the QL-800 USB identity observed here. Check the actual product name if IDs differ. Bus numbers, device numbers and `/dev/usb/lpN` can change on reconnect. The USB bus device and printer character device use different numbering.
- On macOS, use `system_profiler SPUSBDataType` to match the physical device and `lpstat -v` to match its queue. On Windows, use PowerShell `Get-Printer | Select-Object Name,DriverName,PortName,PrinterStatus` and `Get-PrintJob -PrinterName 'QUEUE'` with the discovered name. This repository's print task uses CUPS.
- If another job is active or a previous transfer is unresolved, inspect the spooler and available status history first. Leave direct USB alone while printing. An empty queue cannot rule out an unfinished direct USB job.

For an idle CUPS device, use `lpinfo -v` for discovered backends and `lpinfo -m` for available drivers. Try `/usr/sbin/lpinfo` if it is outside PATH. Filter locally with `grep -iE 'brother|ql[-_ ]?800|ptouch'`. An installed driver, discovered USB device and configured queue are three separate facts. For a known queue substitute its name below.

```sh
queue='QUEUE'
lpstat -l -p "$queue"
lpoptions -p "$queue"
lpoptions -p "$queue" -l
lpstat -W completed -o "$queue"
```

Inspect media choices, custom page support, resolution, scaling, cut controls and color modes. The starred choice in the driver list is a default. Completed job history may be unavailable. Neither establishes the loaded roll. See [CUPS command-line printing](https://www.cups.org/doc/options.html).

## 2. Read the installed media

Choose one available method. Close other applications using the printer before a direct probe. Repeat after changing the roll or reconnecting the printer.

### Brother software

In supported versions of P-touch Editor, select the exact printer, open **File → Printer / Page Setup → Page Setup → Check Media** and read the detected dimensions and roll type. This is Brother's [automatic DK roll detection procedure](https://support.brother.com/g/b/faqend.aspx?c=ca&faqid=faqp00001067_002&lang=en&prod=lpql800eus). Use this when available on a desktop, especially where Linux device nodes do not exist. A saved document page size is insufficient.

### Linux USB with the usblp driver

Run `ls -l /dev/usb/lp*`, `id` and, if available, `getfacl /dev/usb/lp*`. The kernel's `usblp` driver exposes these nodes. A libusb backend can see a printer without one. If a node is missing, check host access, driver binding and Brother software before drawing conclusions. Do not detach a driver, grant global device access or install a queue just to discover stock.

The following self-contained Python 3 example uses only the standard library. Run the block unchanged for **inventory only**. It maps each printer node back to its USB parent and prints no serials. For multiple matches, compare each `/sys/class/usbmisc/lpN/device/../serial` locally to the queue URI. Never choose by enumeration order.

Once the printer is confirmed idle and free of other clients, replace `inventory` on the first line with `query /dev/usb/lpN`, using the actual matching path. Read and write access are required because the query sends three bytes. Use the host's approved device access process if denied. The only command sent is the [Brother status request](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=26). To check a captured response offline instead, replace `inventory` with `decode 'HEX BYTES'`.

```sh
python3 -I - inventory <<'PY'
import os
from pathlib import Path
import select
import stat
import sys
import time

def identify(node):
    info = node.stat()
    if not stat.S_ISCHR(info.st_mode) or node.is_symlink():
        raise SystemExit("Expected a printer character device")
    dev = info.st_rdev
    entry = Path(f"/sys/dev/char/{os.major(dev)}:{os.minor(dev)}")
    usb = (entry / "device").resolve(strict=True).parent
    return tuple((usb / key).read_text().strip() for key in ("idVendor", "idProduct", "product"))

def query(node):
    if node not in Path("/dev/usb").glob("lp[0-9]*") or identify(node) != ("04f9", "209b", "QL-800"):
        raise SystemExit("Unexpected device. Verify the USB identity.")
    fd = os.open(node, os.O_RDWR | os.O_NONBLOCK | os.O_NOFOLLOW)
    try:
        if select.select([fd], [], [], 0)[0]:
            raise SystemExit("Pending device data. Resolve prior work first.")
        if os.write(fd, bytes.fromhex("1b 69 53")) != 3:
            raise SystemExit("Incomplete request. Stop.")
        data = bytearray()
        deadline = time.monotonic() + 5
        while len(data) < 32:
            wait = deadline - time.monotonic()
            if wait <= 0 or not select.select([fd], [], [], wait)[0]:
                raise SystemExit(f"Timed out after {len(data)} bytes. State unknown.")
            try:
                chunk = os.read(fd, 32 - len(data))
            except BlockingIOError:
                continue
            if not chunk:
                time.sleep(0.05)
                continue
            data.extend(chunk)
        return data
    finally:
        os.close(fd)

def decode(data):
    if len(data) != 32 or data[:6] != bytes.fromhex("80 20 42 34 38 30"):
        raise SystemExit("Incomplete or unexpected QL-800 packet")
    width, kind, length = data[10], data[11], data[17]
    print(f"errors={data[8]:02x}/{data[9]:02x} status={data[18]:02x} phase={data[19]:02x}")
    if data[8] or data[9] or data[18] or data[19]:
        raise SystemExit("Error, event or busy printer. See status table.")
    if kind in (0x0a, 0x4a) and width and length == 0:
        print(f"{width} mm continuous")
    elif kind in (0x0b, 0x4b) and width and length:
        print(f"{width} x {length} mm die-cut")
    else:
        raise SystemExit(f"Missing or unknown media: {width=} {kind=:02x} {length=}")

args = sys.argv[1:]
if args == ["inventory"]:
    nodes = sorted(Path("/dev/usb").glob("lp[0-9]*"))
    if not nodes:
        raise SystemExit("No usblp nodes visible here. Check the host and driver.")
    for node in nodes:
        print(node, *identify(node))
elif len(args) == 2 and args[0] == "query":
    decode(query(Path(args[1])))
elif len(args) == 2 and args[0] == "decode":
    decode(bytes.fromhex(args[1]))
else:
    raise SystemExit("Use inventory, query DEVICE or decode HEX")
PY
```

### Interpret the 32-byte packet

Offsets start at zero. Values below are hexadecimal unless marked as dimensions. See the [Brother QL-800 raster reference, status tables](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=27) and [LPrint's combined Brother reference](https://github.com/michaelrsweet/lprint/blob/master/devdocs/BROTHER.md) for media code variants.

| Offset | Interpretation |
| --- | --- |
| 0–5 | Expected QL-800 prefix `80 20 42 34 38 30`. Stop on a model mismatch. |
| 8 | Error bits include `01` missing media, `02` end of roll, `04` cutter jam, `10` busy. |
| 9 | Error bits include `01` replace media, `02` buffer full, `04` communication error, `10` cover open, `40` feed failure. Stop on any error bit in either byte. |
| 10 | Width in mm. Convert the byte from hex to decimal. |
| 11 | `0a` or `4a` continuous, `0b` or `4b` die-cut, `00` no medium. |
| 17 | Length in mm for die-cut stock. Zero is expected for continuous tape. |
| 18 | `00` query reply, `01` print completed, `02` error, `04` turned off, `05` notification, `06` phase change. |
| 19 | `00` receiving, `01` printing. A phase change alone cannot confirm completion. |

Example captured during setup, provided for offline decoding only.

```text
80 20 42 34 38 30 00 00 00 00 3e 0a 00 00 15 00
00 00 00 00 00 00 00 00 00 01 00 00 00 00 00 00
```

Here `3e` equals 62, `0a` means continuous and length is zero. Both error fields are clear. This established **62 mm continuous tape at that moment**. It cannot establish the current stock, exact SKU, remaining length, adhesive or color capability. Check the roll identifier or vendor utility when those properties matter.

## 3. Check fit and delivery

- Inspect the intended PDF with `pdfinfo` if available. Multiply points by 25.4/72 for mm. Compare with the detected stock, printer margins and driver rotation. On die-cut media check both dimensions. On continuous rolls, account for the full roll width, feed and cut length.
- The [Brother page and feed tables](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=20) specify 12.7 mm minimum continuous length and 3 mm minimum feed margin. At 300 dpi the [62 mm raster layout](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=23) has 696 printable dots across, about 58.9 mm. Check driver limits as well. A 38 × 12 mm design on this stock needs extra material and trimming. Keep the artwork at actual size.
- For an authorized print, use a PDF-capable CUPS queue and the [local settings procedure](../README.md#configure-a-printer-locally). Match the driver's exact media option and verify the newest proof is the requested version. The generic CUPS profile sends PDF. The managed profile pre-renders with ptouch. Never send PDF to a raw USB node.
- Record the returned job ID privately and check `lpstat -o` and completed history. Distinguish submission, spooler completion, device confirmation and physical inspection. A direct USB transfer has no CUPS job ID.

## 4. Resolve uncertainty before asking

| Symptom | Next action |
| --- | --- |
| Scheduler unavailable or no printer visible | Compare host and sandbox environments. Check the selected CUPS server, USB enumeration, device permissions and alternate vendor utility. |
| Permission denied or busy | Identify the device owner and existing jobs. Use authorized access or a vendor media check. Avoid competing with the spooler. |
| Empty read, truncated packet, timeout or unexpected phase | Treat state as unknown. Check prior work and connectivity. Do not infer a roll size or start a job from a stale reply. |
| Partial transfer or missing completion | Stop automatic retries. Preserve the byte count and last status. Check the queue, outstanding device events and physical output. A short write can leave the printer expecting the rest of a job. A transport must track the actual bytes accepted. Never replay the whole job blindly. |
| Still blocked | Report the checks performed, the last reliable result and the single missing fact or physical action. Ask only when it requires the operator, such as distinguishing two identical printers without a local mapping, clearing a physical fault or confirming whether an interrupted job produced a label. |

See [Brother's USB flow charts](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=40) for handling asynchronous events.

## 5. Diagnose a stuck USB print channel

**Require a fresh, valid Brother status reply before resuming direct USB printing after a stall.** The USB product name, a successful reset call, an active power state and even a printer-class status of `0x18` can all coexist with a blocked print channel. The standard port flags alone failed to predict readiness during a real QL-800 transfer.

1. Identify the current node using inventory above. Use `fuser -v /dev/usb/lpN` and `ps -p PID -o pid,etime,stat,wchan,comm` with the discovered values. On Linux, `usblp_wwait` indicates a writer waiting on USB output. Check whether the byte count is advancing. Inspect recent kernel messages for the specific device with `journalctl -k --since "10 minutes ago"`. Do not stop another application's process.
2. Bound both reads and writes. Record progress after each write. A timed-out write can have transmitted some bytes before blocking. On failure, stop your own blocked sender and confirm it exited. Avoid leaving an unattended retry or queued copy. A partial page may already have fed because [Brother starts printing while data arrives](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=8).
3. For a known interrupted direct transfer, consult [Brother's invalidate and initialize procedure](https://download.brother.com/welcome/docp100278/cv_ql800_eng_raster_101.pdf#page=26). Resolve device ownership before any authorized recovery. Do not use dummy rows, end-of-page commands or new artwork as connectivity tests. They can advance stock. With no active job, check for a complete status reply after recovery. Stop if the channel remains silent.
4. Trace the actual USB parent with `readlink -f /sys/class/usbmisc/lpN/device` and `lsusb -t`. Use `lsusb -v -s BUS:DEVICE` with the printer's numbers to check for self power and with the parent hub's numbers to inspect its switching mode. A self-powered printer can stay on when USB disconnects. Ganged switching can interrupt unrelated devices. Leave a shared hub powered.
5. USB reset, device reauthorization and runtime suspend affect the connection. They cannot establish that the printer controller restarted. If the host lacks isolated control of the printer's power and the device remains unresponsive, report that specific limit. After a physical restart, rediscover the node, inspect any output and pending jobs, then verify live media and readiness before printing.

## 6. Recognize a completed direct USB job

The following sequence succeeded with the QL-800 after a physical restart. It documents a direct libusb recovery print. The managed queue uses the same status protocol with a driver-generated raster.

1. Rediscover the device and check for active jobs or writers. Verify that the print raster comes from the reviewed PDF. Prepare the complete job before starting transmission.
2. Claim the interface once. Keep it open from the initial status request through completion, then release it and restore the host driver. Require a fresh matching model, clear error flags, receiving state and matching media before sending artwork.
3. Use bounded transfers and inspect the actual byte counts. The verified v003 job fit in one 14,193-byte bulk transfer with a five-second timeout. Other jobs can have different lengths. On a successful short write continue only with the unsent suffix in the same session. On timeout or error preserve the transferred count and stop. Avoid starting over.
4. Read asynchronous status packets with a deadline. In the successful job the status and phase bytes went from `00 00` (ready reply) through `06 01` (printing) to `01 01` (completed), with both error bytes clear throughout. The completion event arrived while the phase byte still indicated printing. Check byte 18 for completion. A full write by itself proves only transport acceptance.
5. If completion is uncertain, record that outcome and block unattended replays. If completion is confirmed, do not send another copy to check status. Review the physical label separately for legibility and fit.

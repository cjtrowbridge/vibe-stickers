# vibe-stickers

Design stickers in SVG, build printable PDF proofs, review them on screen and on paper, then save the next iteration as a new version. The first target is a Brother QL-800. The same PDFs work with other printers, and each user keeps their queue and stock settings local.

## Run the pipeline

Open this repository as the VS Code workspace. **Run and Debug → Build sticker proofs** (F5) is the main action. It never prints. The following actions are also available under **Tasks → Run Task**.

| VS Code action | Terminal equivalent | What happens |
| --- | --- | --- |
| Build sticker proofs | `sh scripts/run.sh build` | Render new or changed SVGs, validate their page sizes and list the PDF paths. |
| Print latest sticker proof | `sh scripts/run.sh print-latest` | Send one copy of the latest verified proof through the configured backend. |
| Check latest proof and printer | `sh scripts/run.sh check-print` | Validate the proof and destination. The QL profile also renders the driver output and reads the roll. No label is printed. |
| Show print history | `sh scripts/run.sh print-history` | Show the latest 20 local jobs, spool IDs and outcomes. |
| Resolve inspected print job | `sh scripts/run.sh resolve-print NUMBER` | Mark an uncertain local job reviewed after inspecting it. Never submits or cancels work. |
| Install QL-800 queue on Debian (administrator) | `python3 scripts/bootstrap.py --setup-ql` | Install the optional QL-800 driver, USB access rule and private queue. |
| Check QL-800 installation | `python3 scripts/bootstrap.py --setup-ql --check` | Inspect the installation without changes. |
| Set up sticker workspace | `python3 scripts/bootstrap.py` | Check and repair project prerequisites. Build and print run this automatically. |
| Check sticker setup | `python3 scripts/bootstrap.py --check` | Check prerequisites without making changes. Printer setup is separate. |

## First proof

Use Linux or macOS with Git, a POSIX shell, Python 3.10+ with `venv`, and the Cairo shared library. On Debian or Ubuntu the relevant packages include `python3-venv` and `libcairo2`. First setup needs network access. Run from the repository root.

```sh
git submodule update --init --recursive
sh scripts/run.sh build
```

Open [the generated calibration proof](output/calibration/v001/ruler.pdf). It should be one 62 × 29 mm page. The long ticks at either end of the ruler are 50 mm apart. Check that the page fits your stock before printing. Measure the printed line to detect scaling and check the border for clipping.

Bootstrap checks the pinned [Agentic Pipelines](agentic-pipelines/README.md) submodule, initializes it if missing, installs declared dependencies with a checksum-verified pip wheel under ignored `.venv/`, and installs the framework's staged source check in the repository's Git hooks, preserving an existing pre-commit hook. Only the explicit `--setup-ql` action installs printer software on the host. No model or API setup is needed.

## Design and iterate
Use the [canonical design review](docs/design-review.md) for every revision. Record the composition checks and remaining print tests in `review.md` alongside the SVG.

**Never end a sticker title with punctuation.** Apply this rule when writing and reviewing titles, including single-line labels. For example, use `christmas tree`.

Use one folder per project under `design/`, then one per version. Each SVG produces a PDF with the same base name.

```text
design/calibration/v001/ruler.svg  →  output/calibration/v001/ruler.pdf
design/calibration/v002/ruler.svg  →  output/calibration/v002/ruler.pdf
```

1. Start with the [example SVG](design/calibration/v001/ruler.svg) or create `design/<project>/v001/<name>.svg`. Set explicit width and height in millimetres and use a matching viewBox. Use self-contained artwork and convert critical lettering to paths for consistent results across machines.
2. Build and open the PDF. Check the lettering, contrast, margins and cut position. The renderer checks page count and physical dimensions. You decide whether the design looks right.
3. Print a test, record observations alongside the SVG in a Markdown file, then copy the version folder to `v002/` and edit that copy. Commit the source and review notes so others can reproduce and improve the design.

The build processes changed sources in modification order, oldest first. It leaves unchanged PDFs untouched. Printing selects the newest PDF by modification time across all projects, with the lexicographically last path breaking ties. It checks that the PDF still matches its source and build record. A missing source or stale proof stops the job. Remove obsolete output when retiring a design. To print a specific older version, open that PDF in your viewer.

## Configure a printer locally

For a **Brother QL-800**, start with the [printer discovery and troubleshooting guide](docs/brother-ql-800.md). It covers queue discovery, automatic roll detection, USB status decoding, printable area and interrupted jobs. You can identify the loaded media before configuring a queue.

### Brother QL-800 on Debian 13

The managed profile supports a single USB QL-800 with **62 mm continuous tape**. It checks the loaded stock before printing. Other widths and die-cut media stop this profile before delivery. See [installation and recovery](docs/brother-ql-800.md#managed-queue) for system changes and limitations.

With CUPS running locally, run `python3 scripts/bootstrap.py --setup-ql`. This optional setup uses sudo. Set these values in the ignored `config.local.yaml`.

```yaml
backend: ql-cups
printer: Vibe_QL800
```

Run `sh scripts/run.sh check-print`, then use **Print latest sticker proof** when ready. The driver uses actual size, adds feed margins and cuts across the full roll. A narrower design needs trimming. The QL pipeline waits for device confirmation. The direct `ql-usb` mode is an explicit fallback only.

### Other CUPS printers

Install the printer and its driver in your operating system first. For the print task, use a CUPS queue that accepts PDF jobs. To create the ignored settings file and list queues, run

```sh
cp -n config.sample.yaml config.local.yaml
lpstat -p
```

Replace `null` in `config.local.yaml` with the exact queue name. For example, if your queue is called `LabelPrinter`, use

```yaml
backend: cups
printer: LabelPrinter
options:
  print-scaling: none
```

Use `lpoptions -p LabelPrinter -l` with your queue name to find supported media and driver settings. Add those under `options` as key/value pairs. Match the roll or sheet size and print at actual size. Each option is passed separately to `lp`. A successful submission means the queue accepted the job. For printers without CUPS, print the same PDF from a viewer.

### Interrupted or uncertain jobs

Only one print action runs per checkout. Before submission the pipeline saves a job number, proof path, PDF hash, time and backend in ignored `state/printing.sqlite3`. It records the CUPS job ID when available. Generic CUPS reports `submitted`. The managed QL-800 reports `device-confirmed` after the printer acknowledges completion.

A crash, timeout or missing acknowledgment leaves an `uncertain` job and blocks another submission, including a change of backend. Use `sh scripts/run.sh print-history`, inspect `lpstat -o`, completed jobs and physical output. Resolve pending work first. Run `sh scripts/run.sh resolve-print NUMBER` with the **local** job number once you know the outcome. This clears the block without resending. Print again only if another copy is needed.

## Development

The host reads [pipeline.yaml](pipeline.yaml) and uses CairoSVG at 96 CSS pixels per inch. Delete a generated PDF to force a rebuild after changing local fonts. Generated proofs, build records, run reports, rejected PDFs, printer settings and `third_party/` stay out of Git. The optional reference checkouts are [vibe-modeling](https://github.com/cjtrowbridge/vibe-modeling) and [vibe-cutting](https://github.com/cjtrowbridge/vibe-cutting).

After setup, run the offline tests and the framework source check with

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python agentic-pipelines/scripts/check_source_governance.py --repo-root .
```

# vibe-stickers

Design stickers in SVG, build printable PDF proofs, review them on screen and on paper, then save the next iteration as a new version. The first target is a Brother QL-800. The same PDFs work with other printers, and each user keeps their queue and stock settings local.

## Run the pipeline

Open this repository as the VS Code workspace. **Run and Debug → Build sticker proofs** (F5) is the main action. It never prints. The following actions are also available under **Tasks → Run Task**.

| VS Code action | Terminal equivalent | What happens |
| --- | --- | --- |
| Build sticker proofs | `sh scripts/run.sh build` | Render new or changed SVGs, validate their page sizes and list the PDF paths. |
| Print latest sticker proof | `sh scripts/run.sh print-latest` | Immediately submit the most recently modified proof to the configured CUPS queue. |
| Set up sticker workspace | `python3 scripts/bootstrap.py` | Check and repair project prerequisites. Build and print run this automatically. |
| Check sticker setup | `python3 scripts/bootstrap.py --check` | Check prerequisites without making changes. Printer setup is separate. |

## First proof

Use Linux or macOS with Git, a POSIX shell, Python 3.10+ with `venv`, and the Cairo shared library. On Debian or Ubuntu the relevant packages include `python3-venv` and `libcairo2`. First setup needs network access. Run from the repository root.

```sh
git submodule update --init --recursive
sh scripts/run.sh build
```

Open [the generated calibration proof](output/calibration/v001/ruler.pdf). It should be one 62 × 29 mm page. The long ticks at either end of the ruler are 50 mm apart. Check that the page fits your stock before printing. Measure the printed line to detect scaling and check the border for clipping.

Bootstrap checks the pinned [Agentic Pipelines](agentic-pipelines/README.md) submodule, initializes it if missing, installs declared dependencies with a checksum-verified pip wheel under ignored `.venv/`, and installs the framework's staged source check in the repository's Git hooks, preserving an existing pre-commit hook. It does not install system packages or printer drivers. No model or API setup is needed.

## Design and iterate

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

Install the printer and its driver in your operating system first. For the print task, use a CUPS queue that accepts PDF jobs. To create the ignored settings file and list queues, run

```sh
cp -n config.sample.yaml config.local.yaml
lpstat -p
```

Replace `null` in `config.local.yaml` with the exact queue name. For example, if your queue is called `Brother_QL_800`, use

```yaml
printer: Brother_QL_800
options:
  print-scaling: none
```

Use `lpoptions -p Brother_QL_800 -l` with your queue name to find supported media and driver settings. Add those under `options` as key/value pairs. Match the roll or sheet size and print at actual size. Each option is passed separately to `lp`. A successful submission means the queue accepted the job. For printers without CUPS, print the same PDF from a viewer.

## Development

The host reads [pipeline.yaml](pipeline.yaml) and uses CairoSVG at 96 CSS pixels per inch. Delete a generated PDF to force a rebuild after changing local fonts. Generated proofs, build records, run reports, rejected PDFs, printer settings and `third_party/` stay out of Git. The optional reference checkouts are [vibe-modeling](https://github.com/cjtrowbridge/vibe-modeling) and [vibe-cutting](https://github.com/cjtrowbridge/vibe-cutting).

After setup, run the offline tests and the framework source check with

```sh
.venv/bin/python -m unittest discover -s tests
.venv/bin/python agentic-pipelines/scripts/check_source_governance.py --repo-root .
```

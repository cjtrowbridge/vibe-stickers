# Sticker workspace

Apply the [canonical design review](docs/design-review.md) to every sticker proof before presenting it. Record measurements, visual findings and pending physical checks beside the versioned SVG.
Follow the [sticker design rules](README.md#design-and-iterate) on every design and review. Never end a sticker title or standalone label with punctuation, even when punctuation appears at the end of quoted wording in a request.

Start with [the framework router](agentic-pipelines/AGENTS.md) and follow the relevant playbooks. Initialize the pinned submodule if necessary. Maintain host plans under `plans/` and record decisions in `journal/`. Keep [TODO.md](TODO.md) as the human checklist.

[README.md](README.md) describes the host actions. Use `sh scripts/run.sh build` for versioned proofs. Review appearance and stock fit with the operator. Printing is an explicit physical action. Use the mocked tests for verification. Keep local configuration, generated files and reference clones private. Preserve earlier design versions.

## Printer discovery

Use `sh scripts/run.sh check-print` on the USB host for a non-printing check and `sh scripts/run.sh print-latest` for an authorized print. Use the installed driver and managed queue when configured. Inspect `print-history` before resolving ambiguous jobs. Keep fallback selection explicit.

Before asking about a Brother QL-800, follow the [printer discovery guide](docs/brother-ql-800.md). Identify the host, device, queue, outstanding jobs and loaded stock using live evidence. Never assume a prior roll, device node or driver default still applies. Ask only for unresolved decisions or physical checks after exhausting authorized diagnostics. Keep machine identifiers local. Never resend an unconfirmed job automatically.

## Verification

Before committing, run the tests and the framework source governance check documented in the README. The host uses deterministic document rendering and has no model stages.

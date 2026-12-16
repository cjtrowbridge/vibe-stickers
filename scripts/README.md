# Sticker pipeline commands

- `bootstrap.py`: delegates setup and read-only checks to the selected version.
- `bootstrap-v1.py`: checks the Git pin, private Python environment and staged source hook.
- `run.sh`: bootstraps the host and invokes the requested action.
- `stickers.py`: builds validated proofs, records results and submits explicit print jobs.
- `ql_setup.py`: configures the optional local Debian driver, USB access and queue.
- `ql_backend.py`: validates the complete driver raster, checks stock and waits for USB completion.
- `printing.py`: prepares jobs, locks delivery, tracks CUPS and manages persistent print history.

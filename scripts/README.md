# Sticker pipeline commands

- `bootstrap.py`: delegates setup and read-only checks to the selected version.
- `bootstrap-v1.py`: checks the Git pin, private Python environment and staged source hook.
- `run.sh`: bootstraps the host and invokes the requested action.
- `stickers.py`: builds validated proofs, records results and submits explicit print jobs.

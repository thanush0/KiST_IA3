# Installer and local development helpers

- `setup_local.py` creates unique local development secrets and `.env` files without overwriting existing configuration.
- `start_local.sh` starts the Central Server and Streamlit dashboard on localhost (Linux/macOS shell).
- `start_local.ps1` does the same on Windows PowerShell.

These are development launch helpers, not signed native installers or production service installers. Review configuration before running. The scripts bind to localhost and use HTTP for local development only.

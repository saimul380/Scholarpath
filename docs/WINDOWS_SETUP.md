# Windows setup (clean environment)

Do not copy or share `.venv` between computers. It is generated locally and is intentionally excluded from the project ZIP.

Use PowerShell from the project root. Close VS Code/Jupyter terminals and any running ScholarPath Python process first.

```powershell
# If the environment is active, leave it first
deactivate

# Install and select the project Python version
uv python install 3.13

# Remove only the generated virtual environment (not project/source files)
if (Test-Path .venv) {
    Remove-Item -Recurse -Force .venv
}

# Create a fresh Windows environment and install locked dependencies
uv venv --python 3.13
uv sync --python 3.13

# Run tests and build the local document index
uv run --python 3.13 pytest -q
uv run --python 3.13 python scripts/build_index.py
```

If `Remove-Item` reports `Access is denied`, close VS Code (including notebook kernels), all terminals running Python/Uvicorn, and any Python processes using this project. Open a new PowerShell window and retry the removal. Do not delete `data/`, `tests/`, `notebooks/`, or source-code folders.

Start the backend and frontend using the commands in `docs/SETUP.md`. Keep your existing `.env` file; it contains local credentials and is not distributed in the ZIP.

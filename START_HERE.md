# ProofStack — Start Here

## Launch in GitHub Codespaces (recommended)

1. Open the repository/project root in Codespaces.
2. Open Terminal.
3. Run this exact command:

```bash
bash run_proofstack.sh
```

The script creates a local `.venv`, installs the pinned packages on first launch, runs the included test suite, and then starts ProofStack in Flet web mode. Codespaces should show a forwarded-port/browser prompt when the server starts.

## Windows

Double-click `run_proofstack_windows.bat`. It requires Python 3.12 (`py -3.12`).

## Manual launch

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
.venv/bin/flet run --web --port 8550 app/main.py
```

## Diagnostic commands

```bash
python --version
.venv/bin/python -m pip show flet
.venv/bin/python -m compileall -q app tests
.venv/bin/python -m pytest -q
```

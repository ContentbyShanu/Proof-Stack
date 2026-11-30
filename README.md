# ProofStack — Reliability Investigator

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7?style=for-the-badge&logo=render&logoColor=white)](https://proof-stack.onrender.com)
[![Python](https://img.shields.io/badge/Python-3.10%20--%203.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Flet](https://img.shields.io/badge/Flet-0.27.0-02569B?style=for-the-badge)](https://flet.dev/)
[![Version](https://img.shields.io/badge/Version-1.2.0-blue?style=for-the-badge)](https://github.com/ContentbyShanu/Proof-Stack)

**ProofStack** is a local-first Python software reliability intelligence platform that checks the health of Python projects. It scans code without running it, maps the dependency graph, predicts what a change can break, runs tests when you confirm, and collects evidence into a PDF report — with no cloud service or API key required.

---

## Live Application

**Try ProofStack Live:** [https://proof-stack.onrender.com](https://proof-stack.onrender.com)

> **Note:** The live demo is hosted on Render's free tier. If the app has been inactive, the first load may take **30–50 seconds** to wake up.

---

## Visual Preview

![ProofStack Chart Preview](docs/chart-preview.png)

---

## Key Features

- **Local-First, Read-Only Engine:** Analyzes Python repositories statically without executing untrusted code or modifying project files.
- **8 Interactive Screens:** Complete reliability workflow with Light and Dark theme support.
- **Visual Analytics & Graphs:** Reliability health gauges, findings trend charts, severity heatmaps, risk flows, and interactive module dependency graphs.
- **Change Impact Prediction:** Evaluates downstream blast radius before shipping code changes.
- **Evidence-Backed PDF Reports:** Exports structured, audit-ready PDF reliability reports powered by ReportLab.
- **Fast Loading & Caching:** Optimized memoization and scan caching in `v1.2.0`.

---

## Application Screens

| Screen | Description |
| :--- | :--- |
| **Dashboard** | System Health Pulse, overall reliability score (Grade A–F), open findings, critical/high alerts, test pass rate, findings trend, and severity mix. |
| **Projects** | Register Python repositories, manage active workspaces, and run full or incremental read-only scans. |
| **Architecture** | Interactive module dependency graph and structural mapping powered by NetworkX. |
| **Testing** | Discover and execute `pytest` suites upon confirmation and track per-project pass rates. |
| **Impact Analysis** | Analyze change impact to identify affected modules and downstream dependencies before modifying code. |
| **Risk Center** | Risk flow, severity heatmap, and prioritized rule-based security and reliability findings (Critical, High, Medium, Low). |
| **Evidence Center** | Inspect verifiable scan evidence and export downloadable PDF reliability reports. |
| **Settings** | Manage scanning preferences, local storage options, and toggle between Light and Dark modes. |

---

## Tech Stack

- **UI & Web Framework:** [Flet](https://flet.dev/) (`0.27.0`), FastAPI (`<0.145`)
- **Graph & Static Analysis:** NetworkX (`3.4.2`), Python AST-based custom analyzers
- **PDF Reporting & Assets:** ReportLab (`4.3.1`), Pillow (`>=10.1`)
- **Database:** Local SQLite persistence (`app/database.py`)
- **Testing:** Pytest (`8.3.4`)

---

## Project Structure

```text
Proof-Stack/
├── app/
│   ├── main.py                     # Application entry point
│   ├── database.py                 # Local SQLite database layer
│   ├── memo.py                     # Caching & memoization utilities
│   ├── navigation.py               # Multi-screen navigation router
│   ├── theme.py                    # Light & Dark theme styling
│   ├── assets/fonts/               # Inter font assets
│   ├── charts/                     # Custom canvas, basic charts & dependency graphs
│   ├── components/                 # Sidebar, topbar, logo & reusable UI components
│   ├── engine/                     # Core static analysis engine
│   │   ├── scanner.py              # Read-only repository scanner
│   │   ├── dependency_analyzer.py  # Dependency mapping
│   │   ├── impact_analyzer.py      # Change impact evaluation
│   │   ├── reliability.py          # Reliability score calculation
│   │   ├── risk_analyzer.py        # Risk & security rule evaluation
│   │   ├── test_analyzer.py        # Test verification analyzer
│   │   └── analytics.py            # Metrics & trend aggregation
│   ├── reports/
│   │   └── pdf_export.py           # PDF report export engine
│   └── screens/                    # 8 application screens
│       ├── dashboard.py
│       ├── projects.py
│       ├── architecture.py
│       ├── testing.py
│       ├── impact_analysis.py
│       ├── risk_center.py
│       ├── evidence_center.py
│       └── settings.py
├── docs/
│   └── chart-preview.png           # Architecture & Risk Center chart preview
├── tests/
│   ├── test_scanner.py
│   ├── test_cache.py
│   └── test_reliability.py
├── requirements.txt
├── pyproject.toml
├── run_proofstack.sh               # Quick launcher (Linux / macOS / Codespaces)
├── run_proofstack_windows.bat      # Quick launcher (Windows)
└── START_HERE.md
```

---

## Getting Started (Run Locally)

### Prerequisites
- **Python 3.10, 3.11, or 3.12**

### Option 1: One-Command Launch (Recommended)

**Linux / macOS / GitHub Codespaces:**
```bash
git clone https://github.com/ContentbyShanu/Proof-Stack.git
cd Proof-Stack
chmod +x run_proofstack.sh
./run_proofstack.sh
```

**Windows:**
```bat
git clone https://github.com/ContentbyShanu/Proof-Stack.git
cd Proof-Stack
run_proofstack_windows.bat
```

The launcher automatically sets up an isolated `.venv`, installs dependencies, runs the test suite, and launches ProofStack on port `8550`.

### Option 2: Manual Setup

```bash
git clone https://github.com/ContentbyShanu/Proof-Stack.git
cd Proof-Stack

python3 -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate

pip install -r requirements.txt
flet run --web --port 8550 app/main.py
```

Then open `http://localhost:8550` in your browser.

---

## Running Tests

```bash
pytest -q
```

---

## Deployment (Render)

To deploy ProofStack as a Python Web Service on [Render](https://render.com):

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `flet run --web --host 0.0.0.0 --port $PORT app/main.py`

---

## Author

Built by **[ContentbyShanu](https://github.com/ContentbyShanu)**

### How to Test the Live Demo
Since the live app runs on Render's free tier, the server sleeps after 15 minutes of inactivity and resets the temporary database. If the dashboard appears empty, you can test it in 5 seconds using the pre-loaded repository on the server:

1. Go to **Projects** in the left sidebar.
2. **Project name:** `Sentinel` *(or `ProofStack`)*
3. **Local folder path:** `./sentinel` *(or `.` to scan ProofStack itself)*
4. Click **Add project** and run a scan to explore the live health pulse, dependency graph, and risk reports.

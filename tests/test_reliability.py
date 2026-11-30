"""Automated tests for reliability scoring, risk prioritization, SQLite, graphs, impact, and PDF export."""

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest

from app.database import Database
from app.engine.dependency_analyzer import analyze_dependencies
from app.engine.impact_analyzer import analyze_file_impact
from app.engine.reliability import calculate_reliability_score
from app.engine.risk_analyzer import analyze_risks
from app.engine.scanner import ProjectScanner
from app.engine.test_analyzer import discover_tests
from app.reports.pdf_export import generate_reliability_pdf


class TestReliabilityAndPersistence(unittest.TestCase):
    """Verify scoring, risk triage, SQLite persistence, graph impact, and PDF export."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)
        self.db_path = self.tmp_dir / "test_proofstack.db"
        self.db = Database(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_reliability_score_calculation(self) -> None:
        clean = calculate_reliability_score([])
        self.assertEqual(clean.score, 100.0)
        self.assertEqual(clean.grade, "A")

        findings = [
            {"severity": "critical"},
            {"severity": "high"},
            {"severity": "medium"},
            {"severity": "low"},
        ]
        # 100 - (18 + 10 + 4 + 1.5) = 66.5
        scored = calculate_reliability_score(findings, circular_dependency_count=1)
        # minus 4.0 for 1 circular dependency = 62.5
        self.assertEqual(scored.score, 62.5)
        self.assertEqual(scored.grade, "C")

    def test_risk_prioritization_and_classification(self) -> None:
        findings = [
            {
                "id": 1,
                "project_id": 1,
                "project_name": "demo",
                "rule": "PS-HEU001",
                "severity": "low",
                "category": "heuristic_risk_indicator",
                "title": "Long function",
                "description": "Long",
                "file_path": "a.py",
                "line_number": 10,
            },
            {
                "id": 2,
                "project_id": 1,
                "project_name": "demo",
                "rule": "PS-SYN001",
                "severity": "critical",
                "category": "confirmed_syntax_error",
                "title": "Syntax error",
                "description": "Broken",
                "file_path": "b.py",
                "line_number": 2,
            },
            {
                "id": 3,
                "project_id": 1,
                "project_name": "demo",
                "rule": "PS-SEC001",
                "severity": "critical",
                "category": "static_analysis_warning",
                "title": "eval call",
                "description": "Unsafe",
                "file_path": "c.py",
                "line_number": 5,
            },
        ]
        summary = analyze_risks(findings)
        self.assertEqual(summary.overall_risk, "Critical")
        # Confirmed syntax error (100+15=115) should rank above static warning (100+10=110)
        self.assertEqual(summary.prioritized_findings[0].rule, "PS-SYN001")
        self.assertEqual(summary.prioritized_findings[1].rule, "PS-SEC001")
        self.assertEqual(summary.prioritized_findings[2].rule, "PS-HEU001")

    def test_database_projects_findings_and_evidence_persistence(self) -> None:
        repo = self.tmp_dir / "sample_repo"
        repo.mkdir()
        (repo / "app.py").write_text("eval('2+2')\n", encoding="utf-8")

        proj = self.db.create_project("Sample Repo", str(repo))
        self.assertEqual(proj["name"], "Sample Repo")

        projects = self.db.list_projects()
        self.assertEqual(len(projects), 1)

        scan_res = ProjectScanner().scan(repo)
        count = self.db.replace_project_findings(proj["id"], scan_res.findings)
        self.assertGreaterEqual(count, 1)

        stored_findings = self.db.list_findings(project_id=proj["id"])
        self.assertEqual(len(stored_findings), len(scan_res.findings))

        ev = self.db.add_evidence(
            proj["id"],
            "Confirmed eval usage",
            "Verification",
            "Reviewed app.py line 1 and scheduled replacement.",
        )
        self.assertEqual(ev["title"], "Confirmed eval usage")

        evidence_rows = self.db.list_evidence(project_id=proj["id"])
        self.assertEqual(len(evidence_rows), 1)

        # Settings persistence
        self.db.set_setting("theme", "light")
        self.assertEqual(self.db.get_setting("theme"), "light")

        # PDF export produces a valid PDF file
        pdf_out = self.tmp_dir / "report.pdf"
        generated = generate_reliability_pdf(proj, stored_findings, evidence_rows, pdf_out)
        self.assertTrue(generated.exists())
        self.assertTrue(generated.read_bytes().startswith(b"%PDF"))

    def test_dependency_graph_and_impact_analysis(self) -> None:
        repo = self.tmp_dir / "graph_repo"
        pkg = repo / "pkg"
        pkg.mkdir(parents=True)
        (pkg / "__init__.py").write_text("", encoding="utf-8")
        (pkg / "core.py").write_text("VALUE = 1\n", encoding="utf-8")
        (pkg / "service.py").write_text("from pkg import core\n", encoding="utf-8")
        (pkg / "api.py").write_text("from pkg import service\n", encoding="utf-8")
        (pkg / "isolated.py").write_text("X = 10\n", encoding="utf-8")
        (pkg / "cycle_a.py").write_text("from pkg import cycle_b\n", encoding="utf-8")
        (pkg / "cycle_b.py").write_text("from pkg import cycle_a\n", encoding="utf-8")
        (repo / "test_smoke.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")

        report = analyze_dependencies(repo)
        self.assertGreaterEqual(report.total_modules, 7)
        self.assertIn(("pkg.service", "pkg.core"), report.relationships)
        self.assertIn(("pkg.api", "pkg.service"), report.relationships)
        self.assertIn("pkg.isolated", report.isolated_modules)
        self.assertTrue(
            any({"pkg.cycle_a", "pkg.cycle_b"}.issubset(set(c)) for c in report.circular_dependencies)
        )

        # Reverse-dependency impact of changing pkg/core.py should reach service (1 hop) and api (2 hops)
        impact = analyze_file_impact(report, "pkg/core.py")
        self.assertEqual(impact.total_affected, 2)
        self.assertEqual(impact.direct_count, 1)
        self.assertEqual(impact.transitive_count, 1)
        affected_names = [m.module_name for m in impact.affected_modules]
        self.assertEqual(affected_names, ["pkg.service", "pkg.api"])

        # Test discovery finds test_smoke.py without running it
        discovered = discover_tests(repo)
        self.assertEqual(discovered, ["test_smoke.py"])


if __name__ == "__main__":
    unittest.main()

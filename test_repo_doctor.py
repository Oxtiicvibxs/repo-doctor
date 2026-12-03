import json
import tempfile
import unittest
from pathlib import Path

from repo_doctor import audit_repository, apply_safe_fixes, main


class RepoDoctorTests(unittest.TestCase):
    def test_healthy_repo_scores_a_plus(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Demo\n\n## Features\n" + ("Great tool documentation. " * 20) + "\n## Usage\nRun it.\n",
                encoding="utf-8",
            )
            (root / "LICENSE").write_text("MIT License\n", encoding="utf-8")
            (root / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")
            (root / "app.py").write_text("print('hello')\n", encoding="utf-8")

            report = audit_repository(root)
            self.assertEqual(report.score, 100)
            self.assertEqual(report.grade, "A+")
            self.assertEqual(report.secrets_found, [])
            self.assertIn("Python", report.languages)

    def test_detects_secret_leak_and_broken_link(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text(
                "# Broken\n\n![Missing](nope.png)\n",
                encoding="utf-8",
            )
            (root / ".env").write_text("API_KEY=secret\n", encoding="utf-8")
            (root / "config.py").write_text(
                'TOKEN = "ghp_' + ("A" * 36) + '"\n',
                encoding="utf-8",
            )

            report = audit_repository(root)
            self.assertGreaterEqual(len(report.secrets_found), 2)
            self.assertIn("nope.png", report.broken_links)
            self.assertLess(report.score, 60)

    def test_fix_scaffolds_missing_files_safely(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_text("x = 1\n", encoding="utf-8")
            before = audit_repository(root)
            created = apply_safe_fixes(root, before)
            self.assertIn(".gitignore", created)
            self.assertIn("LICENSE", created)
            self.assertTrue((root / ".gitignore").is_file())
            self.assertTrue((root / "LICENSE").is_file())

    def test_cli_json_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Hi\n", encoding="utf-8")
            code = main([str(root), "--json"])
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()

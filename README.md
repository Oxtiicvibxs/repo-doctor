![RepoDoctor Banner](repodoctor-banner.jpg)

# RepoDoctor :stethoscope:

A **zero-dependency Python CLI** that audits any local project folder in under a second and gives it a **GitHub Readiness Score (0-100)** — catching accidental secret leaks, broken README links, giant files, and missing open-source essentials before you push.

![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-34D399?style=for-the-badge)
![MIT License](https://img.shields.io/badge/License-MIT-38BDF8?style=for-the-badge)

---

## :sparkles: Features

- **GitHub Readiness Score (`A+` to `F`):** Instant 0-100 audit across documentation, licensing, `.gitignore`, security, and repo size.
- **Secret Leak Scanner:** Catches committed `.env` files, GitHub tokens (`ghp_` / `github_pat_`), AWS keys, Google API keys, and private key headers before they hit public GitHub.
- **Broken README Link Checker:** Verifies every relative image and file link inside your `README.md`.
- **Language & LOC Breakdown:** Renders clean terminal bar charts showing your project's line counts by language.
- **Safe Auto-Fix (`--fix`):** Generates a language-aware `.gitignore` and MIT `LICENSE` without overwriting existing files.
- **CI / JSON Ready (`--json`):** Exports structured JSON and returns exit code `1` if secrets are detected.

---

## :rocket: Quick Start

Works out of the box with **Python 3.10+** — no `pip install` needed:

```bash
# Audit the current folder
python repo_doctor.py .

# Audit another project and auto-create missing .gitignore / LICENSE
python repo_doctor.py ./my-project --fix

# Output JSON for GitHub Actions / CI scripts
python repo_doctor.py . --json
```

Or install it as a global CLI command:

```bash
pip install .
repo-doctor .
```

---

## :desktop_computer: Example Output

```text
=== RepoDoctor v1.0.0 ===
Target : /projects/pixel-forge
Score  : 100/100 (Grade A+)
Files  : 6 files | 812 lines scanned

Health Checks:
  [PASS] README & Links       (30/30)  Found (245 words, 4 headings)
  [PASS] Open-Source License  (20/20)  LICENSE found
  [PASS] .gitignore Hygiene   (15/15)  .gitignore found
  [PASS] Secret Leak Scan     (25/25)  No exposed tokens or .env files detected
  [PASS] File Size Check      (10/10)  All files under 10 MB

Language Breakdown:
  JavaScript   ############          59.4% (482 lines)
  CSS          #####                 24.6% (200 lines)
  HTML         ###                   16.0% (130 lines)
```

---

## :test_tube: Run Tests

```bash
python -m unittest discover -v
```

## :page_facing_up: License

MIT License — see [LICENSE](LICENSE).

"""Run the whole test suite once and save the real numbers to docs/results.json.

The slides and the PDF guide are generated from this file, so they never
contain made-up figures.   Usage:  python tools/collect_results.py
"""
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def run_pytest(extra, output_name):
    command = [sys.executable, "-m", "pytest", *extra]
    result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True)
    (DOCS / output_name).write_text(result.stdout + result.stderr, encoding="utf-8")
    return result


def read_junit(path):
    suite = ET.parse(path).getroot()
    if suite.tag == "testsuites":
        suite = suite[0]
    passed = failed = skipped = xfailed = 0
    by_file = Counter()
    skip_reasons = []
    for case in suite.iter("testcase"):
        parts = [p for p in case.get("classname", "").split(".") if p.startswith("test_")]
        module = parts[0] if parts else "?"
        by_file[module] += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed += 1
            continue
        skip = case.find("skipped")
        if skip is None:
            passed += 1
        elif skip.get("type") == "pytest.xfail":
            xfailed += 1
            skip_reasons.append({"kind": "xfail", "test": case.get("name"), "reason": skip.get("message", "")})
        else:
            skipped += 1
            skip_reasons.append({"kind": "skip", "test": case.get("name"), "reason": skip.get("message", "")})
    return {
        "total": passed + failed + skipped + xfailed,
        "passed": passed,
        "failed": failed,
        "skipped": skipped,
        "xfailed": xfailed,
        "seconds": round(float(suite.get("time", 0)), 2),
    }, dict(sorted(by_file.items())), skip_reasons


def read_coverage(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    modules = []
    for name, info in sorted(data["files"].items()):
        summary = info["summary"]
        short = name.replace("\\", "/").split("finance_app/", 1)[-1]
        modules.append({
            "name": short,
            "statements": summary["num_statements"],
            "missed": summary["missing_lines"],
            "percent": round(summary["percent_covered"], 1),
            "missing_lines": info["missing_lines"],
            "group": "gui" if short.startswith("gui/") else "core",
        })
    totals = data["totals"]
    return {
        "percent": round(totals["percent_covered"], 1),
        "statements": totals["num_statements"],
        "missed": totals["missing_lines"],
        "modules": modules,
    }


def main():
    DOCS.mkdir(exist_ok=True)
    run_pytest(["-v"], "output_verbose.txt")
    result = run_pytest(
        [
            "-q",
            f"--junitxml={DOCS / 'junit.xml'}",
            "--cov=finance_app",
            "--cov-branch",
            f"--cov-report=json:{DOCS / 'coverage.json'}",
            f"--cov-report=html:{DOCS / 'htmlcov'}",
            "--cov-report=term-missing",
        ],
        "output_coverage.txt",
    )
    tests, by_file, skip_reasons = read_junit(DOCS / "junit.xml")
    results = {
        "tests": tests,
        "by_file": by_file,
        "skip_reasons": skip_reasons,
        "coverage": read_coverage(DOCS / "coverage.json"),
        "exit_code": result.returncode,
    }
    (DOCS / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({k: results[k] for k in ("tests", "by_file", "exit_code")}, indent=2))
    print("coverage:", results["coverage"]["percent"], "%")


if __name__ == "__main__":
    main()

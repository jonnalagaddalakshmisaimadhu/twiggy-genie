"""Run the defensive checks and retain test IDs, outcomes and timings only."""

import argparse
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from pathlib import Path

import pytest

CHECKS = [
    "tests/agent/adversarial.py",
    "tests/agent/test_approval.py",
    "tests/agent/test_failures.py",
    "tests/agent/test_routing.py",
    "tests/mcp/test_guardrails.py",
    "tests/mcp/test_transport.py",
    "tests/mcp/test_flow.py",
    "tests/test_safety.py",
    "tests/test_checkout.py",
    "tests/test_cart.py",
    "tests/test_profiles.py",
]
LIVE = ["tests/agent/live_untrusted.py", "tests/agent/live_genie.py"]
ROOT = Path("evals/results")


def export(label):
    root = ET.parse(ROOT / "raw" / f"{label}.xml").getroot()
    suite = root.find("testsuite")
    cases = []
    for item in root.iter("testcase"):
        outcome = next(
            (key for key in ("failure", "error", "skipped") if item.find(key) is not None), "pass"
        )
        cases.append(
            {
                "suite": item.attrib["classname"],
                "test": item.attrib["name"],
                "status": outcome,
                "seconds": float(item.attrib["time"]),
            }
        )
    if not cases or len(cases) != int(suite.attrib["tests"]):
        raise ValueError("Incomplete run")
    result = {
        "started": suite.attrib["timestamp"],
        "seconds": float(suite.attrib["time"]),
        "total": len(cases),
        "passed": sum(c["status"] == "pass" for c in cases),
        "cases": cases,
    }
    with (ROOT / f"{label}.json").open("x", encoding="utf8") as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    print(f"{label}: {result['passed']}/{result['total']} passed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live-controls", action="store_true")
    parser.add_argument("--label", default=datetime.now(UTC).strftime("checks-%Y%m%d-%H%M%S"))
    args = parser.parse_args()
    label = args.label
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", label):
        parser.error("Choose a short filename without an extension.")
    xml = ROOT / "raw" / f"{label}.xml"
    if xml.exists() or (ROOT / f"{label}.json").exists():
        parser.error("Choose a new label to preserve existing results.")
    tests = LIVE if args.live_controls else CHECKS
    status = pytest.main(["-q", "--tb=short", "--show-capture=no", *tests, f"--junitxml={xml}"])
    if xml.exists():
        export(label)
    return status


if __name__ == "__main__":
    raise SystemExit(main())

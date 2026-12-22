"""python -m evals.runner --label local"""

import argparse
import os
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", default=datetime.now(UTC).strftime("run-%Y%m%d-%H%M%S"))
    label = parser.parse_args().label
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", label):
        parser.error("Use a short filename without an extension.")
    root = Path("evals/results")
    root.mkdir(exist_ok=True)
    if any(root.glob(label + ".*")):
        parser.error("Choose a new label to preserve the measured run.")
    os.environ["GENIE_RUN_LABEL"] = label
    return pytest.main(["-q", "-s", "--tb=short", "tests/evaluation.py"])


if __name__ == "__main__":
    raise SystemExit(main())

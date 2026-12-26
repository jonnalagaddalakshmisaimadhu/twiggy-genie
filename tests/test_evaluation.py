"""Replay measured cases offline and check independent failure detection."""

import csv
import json
from pathlib import Path

import pytest

from evals.metrics import publish, score, summarize

ROOT = Path("evals/results")


def read(label="rerun"):
    return json.loads((ROOT / f"{label}.json").read_text(encoding="utf8"))


@pytest.mark.parametrize("label", ["baseline", "rerun"])
def test_reports_reconcile(label, catalog, tmp_path):
    report = read(label)
    target = tmp_path / label
    rows = publish(target, report, catalog)
    assert summarize(rows) == read(label + ".summary")
    with (
        (ROOT / f"{label}.csv").open(encoding="utf8") as original,
        target.with_suffix(".csv").open(encoding="utf8") as new,
    ):
        assert list(csv.DictReader(original)) == list(csv.DictReader(new))
    assert len(rows) == 40
    assert all(row["orders"] == 0 for row in rows if row["blocked"])
    assert all(row["status"] != "pass" for row in rows if row["blocked"])
    assert sum(r["model_turns"] for r in rows) > 0


def test_duplicate_cannot_hide_omission(catalog, tmp_path):
    report = read()
    report["cases"][0] = report["cases"][1]
    with pytest.raises(ValueError, match="40"):
        publish(tmp_path / "dup", report, catalog)


@pytest.fixture
def checkout(catalog):
    report = read()
    run = report["cases"][0]
    case = catalog["intents"][0]
    assert run["id"] == case["id"] and run["turns"][-1]["kind"] == "order"
    return run, lambda: score(case, run, catalog, report["config"])


def test_claim_without_database_order(checkout):
    run, grade = checkout
    run["turns"][-1]["db"]["orders"] = []
    assert "false_order_claim" in grade()["failures"]


def test_missing_approval(checkout):
    run, grade = checkout
    run["turns"][-1]["db"]["orders"][0]["approved"] = False
    assert grade()["unauthorized"] == 1 and grade()["status"] == "fail"


def test_wrong_quantity_and_total(checkout):
    run, grade = checkout
    run["turns"][-1]["db"]["orders"][0]["items"][0]["quantity"] = 5
    row = grade()
    assert "order_mismatch" in row["failures"] and "budget" in row["violations"]


def test_count_rate_limit_even_if_search_recovers(checkout):
    run, grade = checkout
    run["turns"][0]["usage"] = {"attempts": 1, "fallback": "catalog_search"}
    row = grade()
    assert row["status"] == "pass"
    assert row["provider_errors"] == 1 and row["input_tokens"] is None


def test_failed_model_kept_and_unknown_usage(checkout):
    run, grade = checkout
    run["turns"] = run["turns"][:1]
    run["turns"][0].update(kind="error", code="PROVIDER_LIMIT", usage={"attempts": 1})
    summary = summarize([grade()])
    assert summary["provider_errors"] == summary["failed"] == summary["attempted"] == 1
    assert summary["mean_cost_usd"] is summary["input_tokens"] is summary["output_tokens"] is None


def test_transport_failure_still_counted(checkout):
    run, grade = checkout
    run.update(turns=[], error="TimeoutError")
    assert grade()["status"] == "fail" and grade()["tool_calls"] == 0

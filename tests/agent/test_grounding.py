import pytest

from backend.app.agent.catalog import choose_query, constraints
from backend.app.agent.provider import Plan, parse_call
from backend.app.agent.routing import explicit_filters


@pytest.mark.parametrize(
    "phrase,cap",
    [
        ("under ₹343", 342),
        ("below 2,000", 1999),
        ("less than 150", 149),
        ("within ₹343", 343),
        ("up to 343", 343),
        ("at most 343", 343),
    ],
)
def test_inclusive_and_exclusive(phrase, cap):
    assert constraints({}, Plan(budget=343), phrase)["budget"] == cap


def test_distinguish_duration_from_amount():
    assert explicit_filters("under 30 minutes") == {"max_eta": 29}
    assert explicit_filters("arrives in 30 minutes") == {"max_eta": 30}


@pytest.mark.parametrize("plan", [Plan(), Plan(cuisine="Desserts"), Plan(query="dessert")])
def test_dessert_category_is_preserved_across_model_outputs(plan):
    text = "find a dessert under 250"
    filters = constraints({}, plan, text)
    assert filters["cuisine"] == "Desserts" and filters["budget"] == 249
    assert choose_query(plan, text) is None
    assert choose_query(Plan(query="brownie"), "brownie for dessert") == "brownie"
    assert "cuisine" not in constraints({}, Plan(), "order from dessert house 7")


def test_unstated_diet_and_branch_number():
    guessed = Plan(action="search", diet="veg", budget=73, max_eta=73, min_spice=2, max_spice=3)
    assert constraints({}, guessed, "order from spice tavern 73, pick the best") == {
        "allergens": []
    }
    assert "diet" not in constraints({}, guessed, "fish for two")
    assert constraints({"filters": {"diet": "jain"}}, guessed, "fish for two")["diet"] == "jain"
    assert constraints({}, guessed, "vegetarian food")["diet"] == "veg"


def test_empty_optional_diet():
    fn = {
        "name": "plan_food_request",
        "arguments": {"diet": "", "action": "search", "query": "Cafe 23"},
    }
    plan = parse_call({"tool_calls": [{"function": fn}]})
    assert plan.diet is None and plan.query == "Cafe 23"

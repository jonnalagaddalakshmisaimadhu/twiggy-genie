import pytest

from backend.app.agent.language import normalize
from backend.app.agent.routing import explicit_filters


@pytest.mark.parametrize(
    "phrase",
    [
        "mujhe dairy aur peanuts ke bina khana chahiye",
        "bina dairy aur peanuts ke veg khana dikhao",
        "mujhe peanuts aur dairy se allergy hai",
    ],
)
def test_all_exclusions(phrase):
    assert explicit_filters(normalize(phrase))["allergens"] == ["dairy", "peanut"]


async def test_ambiguous_and_negative_consent(chat, remote_user, http):
    auth = await remote_user()
    say = await chat(auth)
    assert (await say("Isko two kar do"))["kind"] == "clarification"
    assert (await say("D0001 add karo"))["cart"]["total"] == 686
    assert (await say("Isko order karo"))["kind"] == "approval"
    assert (await say("Yes, order mat karo"))["kind"] == "clarification"
    assert (await say("Yes"))["kind"] == "clarification"
    assert (await http.get("/api/orders", headers=auth)).json() == []


async def test_unsupported_exclusion_stops_before_tools(chat):
    send = await chat()
    result = await send("Mujhe mustard ke bina veg khana chahiye")
    assert result["code"] == "UNKNOWN_EXCLUSION" and not result["tools"]

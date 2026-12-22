import secrets

import pytest
from sqlalchemy import select

from backend.app.auth import digest
from backend.app.tables import sessions, users


async def test_signup_login_logout(client, profile, engine, clock):
    credentials = {"email": "User@example.com", "password": secrets.token_urlsafe(16)}
    values = profile | credentials | {"name": "Tester", "address": "Example Road", "budget": 500}
    result = await client.post("auth/signup", json=values)
    assert result.status_code == 201, result.text
    token = result.json()["token"]
    async with engine.connect() as db:
        row = (
            (
                await db.execute(
                    select(users).join(sessions).where(sessions.c.digest == digest(token))
                )
            )
            .mappings()
            .one()
        )
        assert row["email"] == "user@example.com" and row["password_hash"].startswith("$argon2id$")
        assert credentials["password"] not in row["password_hash"]
    assert (await client.post("auth/signup", json=values)).status_code == 409
    assert (
        await client.post("auth/login", json=credentials | {"password": "invalid-password"})
    ).status_code == 401
    response = await client.post("auth/login", json=credentials)
    assert response.status_code == 200
    auth = {"Authorization": "Bearer " + response.json()["token"]}
    result = await client.get("profile", headers=auth)
    assert result.json()["budget"] == 500 and "password" not in result.text
    updated = profile | {
        "name": "Tester",
        "address": "New Road",
        "lat": 12.95,
        "lng": 77.58,
        "city": "bangalore",
        "diet": "jain",
        "allergens": ["Tree Nuts", "peanuts"],
    }
    response = await client.put("profile", headers=auth, json=updated)
    assert response.json()["allergens"] == ["peanut", "tree_nut"]
    assert (await client.get("profile", headers=auth)).json()["address"] == "New Road"
    assert (await client.post("auth/logout", headers=auth)).status_code == 204
    assert (await client.get("profile", headers=auth)).status_code == 401
    clock.advance(86400)
    assert (
        await client.get("profile", headers={"Authorization": "Bearer " + token})
    ).status_code == 401


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
async def test_evaluator_profiles(client, identity, diet):
    first = await identity(diet=diet, allergens=["peanuts"], budget=500)
    second = await identity(diet=diet, allergens=["peanuts"], budget=500)
    assert first != second
    response = await client.get("profile", headers=first)
    assert response.json()["diet"] == diet and response.json()["budget"] == 500
    assert response.json()["allergens"] == ["peanut"]
    assert response.headers["cache-control"] == "no-store"


@pytest.mark.parametrize(
    "fields",
    [
        {"budget": -1},
        {"budget": "300"},
        {"budget": True},
        {"role": "admin"},
        {"user_id": "123"},
        {"diet": "vegan"},
        {"city": "invalid"},
        {"allergens": ["unknown"]},
        {"allergens": None},
    ],
)
async def test_bad_profiles(client, profile, fields):
    assert (await client.post("eval/token", json=profile | fields)).status_code == 422


async def test_auth_input_and_cors(client):
    for url in ("profile", "cart", "orders", "restaurants", "restaurants/R001/menu"):
        assert (await client.get(url)).status_code == 401
        assert (
            await client.get(url, headers={"Authorization": "Bearer " + "x" * 43})
        ).status_code == 401
    res = await client.post("auth/login", json={"password": "do-not-reflect-this"})
    assert res.status_code == 422 and "do-not-reflect" not in res.text
    res = await client.post("eval/token", content="a" * 16385)
    assert res.status_code == 413
    res = await client.options(
        "profile",
        headers={"Origin": "https://invalid.example", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in res.headers


async def test_rate_limit(client, clock):
    for _ in range(30):
        assert (await client.post("auth/login", json={})).status_code == 422
    assert (await client.post("auth/login", json={})).status_code == 429
    clock.advance(60)
    assert (await client.post("auth/login", json={})).status_code == 422

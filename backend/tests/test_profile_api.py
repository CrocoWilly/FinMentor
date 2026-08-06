"""Profile endpoints over HTTP: auth required, onboarding 404, enum validation, PUT flow."""

import uuid

from tests.factories import auth_header


async def test_get_profile_requires_auth(client):
    resp = await client.get("/api/learning/profile")
    assert resp.status_code == 401
    assert resp.json()["code"] == "UNAUTHORIZED"


async def test_get_profile_404_before_onboarding(client):
    resp = await client.get("/api/learning/profile", headers=auth_header(user_id=uuid.uuid4()))
    assert resp.status_code == 404  # frontend reads this as "needs onboarding"


async def test_put_then_get_roundtrip(client):
    headers = auth_header(user_id=uuid.uuid4())
    body = {
        "experience_level": "beginner",
        "learning_goal": "personal_finance",
        "preferred_style": "real_life_examples",
    }
    put = await client.put("/api/learning/profile", json=body, headers=headers)
    assert put.status_code == 200
    assert put.json()["experience_level"] == "beginner"

    got = await client.get("/api/learning/profile", headers=headers)
    assert got.status_code == 200
    assert got.json()["learning_goal"] == "personal_finance"


async def test_put_rejects_invalid_enum(client):
    body = {
        "experience_level": "wizard",  # not an allowed value
        "learning_goal": "personal_finance",
        "preferred_style": "real_life_examples",
    }
    resp = await client.put(
        "/api/learning/profile", json=body, headers=auth_header(user_id=uuid.uuid4())
    )
    assert resp.status_code == 422
    assert resp.json()["code"] == "VALIDATION_ERROR"

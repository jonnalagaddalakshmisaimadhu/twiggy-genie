import pytest


@pytest.fixture
def chat(http, remote_user):
    async def factory(headers=None, **profile):
        auth = headers or await remote_user(**profile)
        thread_id = None

        async def turn(message=None, **values):
            nonlocal thread_id
            payload = {"thread_id": thread_id, **values}
            if message is not None:
                payload["message"] = message
            response = await http.post("/api/chat", headers=auth, json=payload)
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["thread_id"] and (not thread_id or thread_id == result["thread_id"])
            thread_id = result["thread_id"]
            assert "confirmation_id" not in response.text and "challenge" not in response.text
            assert auth["Authorization"].split()[1] not in response.text
            return result

        return turn

    return factory

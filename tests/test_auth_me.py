"""GET /auth/me tells the caller who their token belongs to."""

from conftest import sign_in


class TestMe:
    def test_returns_the_signed_in_student(self, client):
        sign_in(client, "samuel@example.com")

        response = client.get("/auth/me")

        assert response.status_code == 200
        body = response.json()
        assert body["email"] == "samuel@example.com"
        assert body["id"] > 0
        assert "created_at" in body

    def test_never_leaks_the_password_hash(self, client):
        sign_in(client)

        assert "hashed_password" not in client.get("/auth/me").json()

    def test_two_students_get_their_own_row(self, client):
        sign_in(client, "first@example.com")
        first = client.get("/auth/me").json()

        sign_in(client, "second@example.com")
        second = client.get("/auth/me").json()

        assert first["email"] == "first@example.com"
        assert second["email"] == "second@example.com"
        assert first["id"] != second["id"]

    def test_no_token_is_401(self, client):
        sign_in(client)
        client.headers.pop("Authorization", None)

        assert client.get("/auth/me").status_code == 401

    def test_bad_token_is_401(self, client):
        client.headers["Authorization"] = "Bearer not-a-real-token"

        assert client.get("/auth/me").status_code == 401

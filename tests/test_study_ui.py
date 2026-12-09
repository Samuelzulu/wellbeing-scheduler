"""The one-page study UI, served at /."""


def test_page_is_served_at_root(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")


def test_page_uses_the_deck_routes(client):
    html = client.get("/").text

    for path in ("/auth/login", "/auth/me", "/study/decks", "/study/due",
                 "/study/review"):
        assert path in html

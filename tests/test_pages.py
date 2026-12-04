from html.parser import HTMLParser

import pytest


class PageAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and "src" in attrs:
            self.assets.append((attrs["src"], "text/javascript"))
        elif tag == "link" and attrs.get("rel") == "stylesheet":
            self.assets.append((attrs["href"], "text/css"))


@pytest.mark.parametrize(("path", "marker", "script"), [
    ("/", 'id="landing-view"', "/static/app.js"),
    ("/connections", 'id="connection-form"', "/static/connections.js"),
    ("/movie-finder", 'id="finder-form"', "/static/movie-finder.js"),
    ("/help-me-pick", 'id="quiz-form"', "/static/movie-quiz.js"),
    ("/plan", 'id="planner"', "/static/cut-room/plan.js"),
    ("/plan/test-room", 'id="planner"', "/static/cut-room/plan.js"),
    ("/g/test-room/plan", 'id="planner"', "/static/cut-room/plan.js"),
    ("/g/test-room", 'id="taste-view"', "/static/cut-room/room.js"),
])
def test_browser_page_and_local_assets(client, path, marker, script):
    response = client.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert marker in response.text

    page = PageAssets()
    page.feed(response.text)
    assert (script, "text/javascript") in page.assets
    assert any(kind == "text/css" for _, kind in page.assets)
    for asset, kind in page.assets:
        assert asset.startswith("/static/")
        response = client.get(asset)
        assert response.status_code == 200, asset
        assert response.headers["content-type"].startswith(kind), asset
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.content, asset


def test_api_documentation_points_to_the_live_schema(client):
    docs = client.get("/api/docs")
    assert docs.status_code == 200
    assert "/api/openapi.json" in docs.text
    schema = client.get("/api/openapi.json")
    assert schema.status_code == 200
    assert schema.json()["info"]["title"] == "WatchTogether"
    assert "/api/movie-quiz" in schema.json()["paths"]


def test_the_same_verified_poster_reaches_the_collection_finder_and_connections(client):
    film_id = "film:the-grand-budapest-hotel-2014"
    title = "The Grand Budapest Hotel"
    collection = client.get("/api/collection").json()["films"]
    collection_film = next(film for film in collection if film["title"] == title)
    finder = client.post("/api/movie-finder", json={"query": title}).json()["films"]
    connection = client.get("/api/connections", params={"start": film_id, "end": film_id}).json()["path"]
    assert collection_film["image"].startswith("https://image.tmdb.org/")
    assert finder[0]["image"] == connection["films"][0]["image"] == collection_film["image"]

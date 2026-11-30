from types import SimpleNamespace

from watchtogether.connections import MovieConnections


def test_shortest_path_uses_credits_across_roles_and_ignores_disconnected_films():
    films = {
        "a": {"cast": ["p"], "directors": []},
        "b": {"cast": ["q"], "directors": ["p"]},
        "c": {"cast": ["q", "r"], "directors": []},
        "d": {"cast": ["p", "s"], "directors": []},
        "e": {"cast": ["s", "r"], "directors": []},
        "f": {"cast": ["t"], "directors": []},
    }
    graph = SimpleNamespace(
        movies=films,
        entities={key: {"id": key, "label": key.upper()} for key in "abcdefpqrst"},
        people=lambda film_id, field: films[film_id][field],
    )
    connections = MovieConnections(graph)
    path = connections.shortest_path("a", "c")
    assert [film["id"] for film in path["films"]] == ["a", "b", "c"]
    assert path["links"] == [
        {"person": "P", "from_roles": ["Actor"], "to_roles": ["Director"]},
        {"person": "Q", "from_roles": ["Actor"], "to_roles": ["Actor"]},
    ]
    assert connections.shortest_path("a", "f") is None


def test_connections_page_and_api(client):
    assert 'href="/connections"' in client.get("/").text
    page = client.get("/connections")
    assert page.status_code == 200
    assert 'id="connection-form"' in page.text
    assert client.get("/static/connections.js").status_code == 200
    films = client.get("/api/catalog", params={"kind": "film", "limit": 1}).json()["items"]
    film_id = films[0]["id"]
    response = client.get("/api/connections", params={"start": film_id, "end": film_id})
    assert response.status_code == 200
    assert response.json() == {"path": {"films": films, "links": []}}
    assert client.get("/api/connections", params={"start": film_id, "end": "unknown"}).status_code == 404

    pair = {"start": "film:inception-2010", "end": "film:interstellar-2014"}
    path = client.get("/api/connections", params=pair).json()["path"]
    assert [film["label"] for film in path["films"]] == ["Inception", "Interstellar"]
    assert len(path["links"]) == 1

from datetime import date
import json

from fastapi.testclient import TestClient
import httpx
import pytest

from watchtogether.api import create_app
from watchtogether.graph import TMDB_CATALOGUE_NAME
from watchtogether.import_tmdb import import_catalogue


def test_import_only_adds_missing_recent_movies(tmp_path, monkeypatch):
    base = tmp_path / "base.json"
    output = tmp_path / TMDB_CATALOGUE_NAME
    original_films = [
        {"id": "film:Q1", "tmdb_id": "1", "title": "Linked Movie", "year": 2015,
         "genres": ["comedy"], "directors": ["A Director"], "cast": ["An Actor"]},
        {"id": "film:offline", "title": "Offline Pick!", "year": 2015,
         "genres": ["comedy"], "directors": ["A Director"], "cast": ["An Actor"]},
    ]
    base.write_text(json.dumps({"source": "Existing catalogue", "films": original_films}), encoding="utf-8")
    original_bytes = base.read_bytes()
    through = date(2026, 12, 2)
    candidates = [
        {"id": 1, "title": "Other Title", "release_date": "2015-01-01"},
        {"id": 2, "title": "Offline Pick", "release_date": "2015-01-01"},
        {"id": 3, "title": "Old Movie", "release_date": "2009-12-31"},
        {"id": 4, "title": "Upcoming Movie", "release_date": "2026-12-03"},
        {"id": 5, "title": "New Space Movie", "release_date": "2010-01-01"},
    ]
    requested_details = []

    def respond(request):
        assert request.headers["Authorization"] == "Bearer fixture-token"
        assert "fixture-token" not in str(request.url)
        if request.url.path == "/3/configuration/languages":
            return httpx.Response(200, json=[{"iso_639_1": "en", "english_name": "English"}])
        if request.url.path == "/3/discover/movie":
            assert request.url.params["primary_release_date.gte"] == "2010-01-01"
            assert request.url.params["primary_release_date.lte"] == "2026-12-02"
            page = int(request.url.params["page"])
            return httpx.Response(200, json={"total_pages": 2, "results": candidates[:4] if page == 1 else candidates[4:]})
        assert request.url.path == "/3/movie/5"
        requested_details.append(request.url.params["append_to_response"])
        return httpx.Response(200, json={
            **candidates[-1],
            "genres": [{"name": "Science Fiction"}],
            "runtime": 117, "original_language": "en", "poster_path": "/poster.jpg",
            "credits": {"crew": [{"id": 11, "name": "New Director", "job": "Director"}],
                        "cast": [{"id": 12, "name": "New Actor"}, {"id": 12, "name": "New Actor"}]},
        })

    transport = httpx.MockTransport(respond)
    assert import_catalogue(base, output, "fixture-token", through=through, transport=transport) == (1, 3)
    assert base.read_bytes() == original_bytes
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["films"][:2] == original_films
    added = result["films"][2]
    assert added["id"] == "film:tmdb-5" and added["year"] == 2010
    assert added["genres"] == ["science-fiction"] and added["cast_ids"] == ["person:tmdb-12"]
    assert added["runtime_minutes"] == 117 and added["languages"] == ["English"]
    assert added["image"] == "https://image.tmdb.org/t/p/w342/poster.jpg"
    assert import_catalogue(base, output, "fixture-token", through=through, transport=transport) == (0, 3)
    assert requested_details == ["credits"]

    monkeypatch.delenv("WATCHTOGETHER_CATALOG", raising=False)
    with TestClient(create_app(tmp_path)) as app:
        assert app.get("/api/health").json()["films"] == 3
        assert app.get("/api/catalog", params={"q": "New Space Movie", "kind": "film"}).json()["items"][0]["id"] == added["id"]


def test_tmdb_auth_failure_does_not_write_catalogue(tmp_path):
    base = tmp_path / "base.json"
    base.write_text('{"source": "Existing catalogue", "films": []}', encoding="utf-8")
    output = tmp_path / TMDB_CATALOGUE_NAME
    transport = httpx.MockTransport(lambda request: httpx.Response(401))
    with pytest.raises(ValueError, match="read-access token"):
        import_catalogue(base, output, "invalid-fixture-token", transport=transport)
    assert not output.exists()

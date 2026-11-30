def find(client, query):
    response = client.post("/api/movie-finder", json={"query": query})
    assert response.status_code == 200, response.text
    return response.json()


def test_finder_interprets_and_explains_catalogue_filters(client):
    assert 'href="/movie-finder"' in client.get("/").text
    assert 'id="finder-form"' in client.get("/movie-finder").text
    result = find(client, "Science-fiction after 2000 under 180 minutes with no horror")
    assert result["total"] > 0
    assert result["notes"] == []
    assert {(item["kind"], item["value"]) for item in result["filters"]} == {
        ("genre", "science-fiction"), ("exclude_genre", "horror"),
        ("min_year", "2001"), ("max_runtime", "179"),
    }
    assert all(film["year"] >= 2001 and film["runtime"] < 180 for film in result["films"])
    assert all("No Horror" in film["reasons"] for film in result["films"])


def test_finder_suggests_a_runtime_that_keeps_exclusions(client):
    result = find(client, "A film directed by Wes Anderson, under 1 minute, no horror or thriller")
    assert result["total"] == 0
    assert result["notes"] == []
    suggestion = next(item for item in result["suggestions"] if item["label"].startswith("Change to "))
    assert {item["value"] for item in suggestion["filters"] if item["kind"] == "exclude_genre"} == {
        "horror", "thriller",
    }
    response = client.post("/api/movie-finder", json={"filters": suggestion["filters"]})
    assert response.status_code == 200
    assert response.json()["total"] == suggestion["count"]
    assert all("Wes Anderson" in film["directors"] for film in response.json()["films"])


def test_finder_reports_unknown_language_exclusion_and_rejects_invalid_edits(client):
    result = find(client, "A comedy with no French")
    assert result["notes"]
    assert not any(item["kind"] == "language" for item in result["filters"])
    response = client.post("/api/movie-finder", json={"filters": [{"kind": "genre", "value": "unknown"}]})
    assert response.status_code == 422


def test_finder_ranks_war_dogs_from_a_plot_and_preserves_clues_when_editing(client):
    result = find(client, "american movie 2 friends starts dealing guns")
    best = result["films"][0]
    assert (best["title"], best["year"]) == ("War Dogs", 2016)
    assert {"arms dealing", "two friends"} <= set(best["story_clues"])
    assert {"kind": "origin", "value": "American", "label": "Origin: American"} in result["filters"]
    response = client.post("/api/movie-finder", json={"filters": [], "story": result["story"]})
    assert response.status_code == 200
    assert response.json()["films"][0]["title"] == "War Dogs"
    direct = find(client, "wardogs")
    assert direct["films"][0]["story_clues"] == ["Film title"]
    assert direct["total"] == 1


def test_plot_queries_can_combine_story_clues_with_year_and_exclusion(client):
    result = find(client, "A film after 2000 about two friends selling weapons, no horror")
    assert result["films"][0]["title"] == "War Dogs"
    assert {item["kind"] for item in result["filters"]} == {"min_year", "exclude_genre"}
    assert result["notes"] == []

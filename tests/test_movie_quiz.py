from types import SimpleNamespace

import pytest

from watchtogether.movie_quiz import MovieQuiz, QuizRequest, quiz_catalogue


def test_quiz_page_and_fresh_picks_keep_answers(client):
    assert 'href="/help-me-pick"' in client.get("/").text
    assert 'id="quiz-form"' in client.get("/help-me-pick").text
    preferences = {"mood": "adventure", "max_runtime": 150, "era": "2010s", "discovery": "any"}
    response = client.post("/api/movie-quiz", json=preferences)
    assert response.status_code == 200, response.text
    first = response.json()
    assert len(first["films"]) == 3
    assert first["previous_offset"] is None
    second = client.post("/api/movie-quiz", json={**preferences, "offset": first["next_offset"]}).json()
    assert second["previous_offset"] == 0
    assert second["total"] == first["total"]
    assert second["films"]
    assert {film["id"] for film in first["films"]}.isdisjoint(film["id"] for film in second["films"])
    for film in first["films"] + second["films"]:
        assert 2010 <= film["year"] <= 2019
        assert film["runtime"] <= 150
        assert any("Mood match" in reason for reason in film["reasons"])
    assert client.post("/api/movie-quiz", json={**preferences, "mood": "invalid"}).status_code == 422


def test_quiz_adjustment_keeps_other_answers():
    films = {
        "a": {"id": "a", "title": "Older film", "year": 1995, "runtime_minutes": 94,
              "genres": ["adventure"], "directors": []},
        "b": {"id": "b", "title": "Long film", "year": 2005, "runtime_minutes": 120,
              "genres": ["adventure"], "directors": []},
        "c": {"id": "c", "title": "Unknown runtime", "year": 2005,
              "genres": ["adventure"], "directors": []},
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {"adventure"} for key in films}))
    answers = QuizRequest(mood="adventure", max_runtime=95, era="2000s", discovery="any")
    result = quiz.recommend(answers)
    assert result["total"] == 0
    assert result["next_offset"] is None
    suggestions = {suggestion["label"]: suggestion for suggestion in result["suggestions"]}
    for label, expected in [("Try any era", ["a"]), ("Allow up to 120 min", ["b"])]:
        suggestion = suggestions[label]
        changed = answers.model_copy(update={suggestion["field"]: suggestion["value"]})
        adjusted = quiz.recommend(changed)
        assert suggestion["count"] == adjusted["total"] == 1
        assert [film["id"] for film in adjusted["films"]] == expected


def test_quiz_discovery_uses_known_coverage():
    films = {
        str(coverage): {
            "id": str(coverage), "title": str(coverage), "year": 2000, "directors": [],
            "genres": ["drama"], "sitelinks": coverage,
        }
        for coverage in (0, 12, 60)
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {"drama"} for key in films}))
    for choice, expected in [("popular", ["60", "12", "0"]), ("hidden", ["12", "60", "0"])]:
        result = quiz.recommend(QuizRequest(mood="any", max_runtime=None, era="any", discovery=choice))
        assert [film["id"] for film in result["films"]] == expected
        assert result["has_coverage"]
        assert any("Wikimedia links" in reason for reason in result["films"][0]["reasons"])
        assert all("Wikimedia" not in reason for reason in result["films"][-1]["reasons"])


@pytest.mark.parametrize("discovery", ["any", "popular", "hidden"])
def test_mood_fit_outranks_fame_and_extra_genre_tags(discovery):
    tags = {
        "adventure": {"adventure"},
        "sci-fi": {"science-fiction", "fantasy", "romance", "drama"},
        "monster": {"science-fiction", "horror"},
    }
    films = {
        film_id: {"id": film_id, "title": film_id, "year": 2014, "directors": [],
                  "genres": sorted(genres), "sitelinks": 4 if film_id == "adventure" else 75}
        for film_id, genres in tags.items()
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres=tags))
    result = quiz.recommend(QuizRequest(mood="adventure", max_runtime=None, era="2010s", discovery=discovery))
    assert [film["id"] for film in result["films"]] == ["adventure", "sci-fi"]
    assert "Mood match: Adventure." in result["films"][0]["reasons"]


def test_hidden_gems_favor_some_coverage_over_one_link():
    films = {
        str(count): {"id": str(count), "title": str(count), "year": 2021, "directors": [],
                     "genres": ["comedy"], "sitelinks": count}
        for count in (1, 12, 80)
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {"comedy"} for key in films}))
    result = quiz.recommend(QuizRequest(mood="light", max_runtime=None, era="2020s", discovery="hidden"))
    assert result["films"][0]["id"] == "12"


def test_ambient_romance_and_animation_do_not_override_main_mood():
    genres = {
        "action-adventure": {"action", "adventure", "science-fiction"},
        "family-musical": {"family", "adventure", "comedy", "romance", "romantic-comedy", "musical"},
        "romantic-comedy": {"romance", "romantic-comedy"},
    }
    films = {
        film_id: {"id": film_id, "title": film_id, "year": 2024, "directors": [],
                  "genres": sorted(tags), "sitelinks": 95 if film_id == "family-musical" else 45}
        for film_id, tags in genres.items()
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres=genres))
    for mood, expected in [("adventure", "action-adventure"), ("romantic", "romantic-comedy")]:
        answer = QuizRequest(mood=mood, max_runtime=None, era="2020s", discovery="popular")
        assert quiz.recommend(answer)["films"][0]["id"] == expected


def test_quiz_supplement_fills_missing_runtimes_and_keeps_saved_ids():
    starter = {"id": "starter", "title": "Déjà Vu", "year": 2006, "directors": ["Tony Scott"],
               "genres": ["action"], "runtime_minutes": 126}
    imported = {"id": "film:Q1", "title": "Unknown runtime", "year": 2000, "directors": ["Someone"],
                "genres": ["drama"]}
    finder = SimpleNamespace(films={"starter": starter, "film:Q1": imported},
                             movie_genres={"starter": {"action"}, "film:Q1": {"drama"}})
    graph = SimpleNamespace(ancestors=lambda genre: {genre, "romance"})
    supplemental = [
        {"id": "film:Q1", "runtime_minutes": 98},
        {**starter, "id": "film:Q2", "title": "Deja Vu", "runtime_minutes": 120, "sitelinks": 52},
        {"id": "film:Q3", "title": "Recent romance", "year": 2024, "directors": ["Someone"],
         "genres": ["romantic-comedy"], "runtime_minutes": 93, "sitelinks": 41},
    ]
    films, genres = quiz_catalogue(finder, graph, supplemental)
    assert set(films) == {"starter", "film:Q1", "film:Q3"}
    assert films["starter"]["sitelinks"] == 52
    assert films["starter"]["runtime_minutes"] == 126
    assert films["film:Q1"]["runtime_minutes"] == 98
    assert "runtime_minutes" not in imported
    assert genres["film:Q3"] == {"romantic-comedy", "romance"}

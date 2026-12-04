import gzip
import json
from types import SimpleNamespace

import pytest

from watchtogether.movie_quiz import MovieQuiz, QuizRequest, quiz_catalogue, rated_mood_match
from watchtogether.quiz_ratings import build_index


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


def test_quiz_excludes_inherited_genres_from_every_page(client):
    preferences = {"mood": "any", "max_runtime": None, "era": "any", "discovery": "any",
                   "excluded_genres": ["animation", "horror"]}
    result = client.post("/api/movie-quiz", json=preferences).json()
    graph = client.app.state.graph
    expected = {
        film_id for film_id in graph.movies
        if set(preferences["excluded_genres"]).isdisjoint(graph.film_genres(film_id))
    }
    seen = set()
    while True:
        seen.update(film["id"] for film in result["films"])
        if result["next_offset"] is None:
            break
        result = client.post("/api/movie-quiz", json={**preferences, "offset": result["next_offset"]}).json()
    # Movie Finder also supplements the starter catalogue with War Dogs.
    assert seen - {"finder:war-dogs-2016"} == expected
    assert client.post("/api/movie-quiz", json={**preferences, "excluded_genres": ["invalid"]}).status_code == 422


def test_quiz_adjustment_preserves_must_avoid():
    films = {
        "horror": {"id": "horror", "title": "Scary", "year": 2021, "genres": ["horror"], "directors": []},
        "family": {"id": "family", "title": "Family", "year": 2021, "genres": ["family"], "directors": []},
    }
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {key} for key in films}))
    answers = QuizRequest(mood="suspense", max_runtime=None, era="2020s", discovery="any",
                          excluded_genres=["horror"])
    result = quiz.recommend(answers)
    assert result["films"] == []
    assert result["suggestions"] == [{"field": "mood", "value": "any", "label": "Try any mood", "count": 1}]
    assert [film["id"] for film in quiz.recommend(answers.model_copy(update={"mood": "any"}))["films"]] == ["family"]


def test_imdb_matching_uses_ids_and_skips_ambiguous_titles(tmp_path):
    basics = tmp_path / "basics.tsv.gz"
    ratings = tmp_path / "ratings.tsv.gz"
    with gzip.open(basics, "wt", encoding="utf-8") as file:
        file.write("tconst\ttitleType\tprimaryTitle\toriginalTitle\tstartYear\tgenres\n"
                   "tt1\tmovie\tSame Name\tSame Name\t2015\tDrama\n"
                   "tt2\tmovie\tSame Name\tSame Name\t2015\tAction\n"
                   "tt3\tmovie\tDifferent Name\tOriginal Name\t2015\tAdventure,Sci-Fi\n"
                   "tt4\ttvSeries\tOriginal Name\tOriginal Name\t2015\tDrama\n")
    with gzip.open(ratings, "wt", encoding="utf-8") as file:
        file.write("tconst\taverageRating\tnumVotes\ntt2\t8.1\t7000\ntt3\t7.8\t3000\n")
    films = {
        "ambiguous": {"title": "Same Name", "year": 2015},
        "exact_id": {"title": "Same Name", "year": 2015, "imdb_id": "tt2"},
        "original": {"title": "Original Name", "year": 2015},
    }
    result = build_index(films, ratings, basics)
    assert set(result) == {"exact_id", "original"}
    assert result["exact_id"]["score"] == 8.1
    assert result["original"]["id"] == "tt3"
    assert result["original"]["genres"] == ["adventure", "sci-fi"]


def test_highest_rated_keeps_quiz_filters_and_vote_minimum():
    items = [
        ("a", 7.5, 1200, "adventure", 105),
        ("b", 8.2, 4500, "action", 108),
        ("c", 9.1, 10, "adventure", 100),
        ("d", 8.5, 4000, "horror", 100),
        ("e", 8.6, 45000, "adventure", 145),
    ]
    films = {key: {"id": key, "title": key, "year": 2016, "directors": [], "genres": [genre],
                   "runtime_minutes": runtime} for key, _, _, genre, runtime in items}
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {genre} for key, _, _, genre, _ in items}))
    quiz.ratings = {key: {"id": "tt1", "score": score, "votes": votes} for key, score, votes, _, _ in items}
    answers = QuizRequest(mood="any", max_runtime=120, era="2010s", discovery="any",
                          excluded_genres=["horror"], highest_rated=True, min_imdb_rating=7.5)
    assert [film["id"] for film in quiz.recommend(answers)["films"]] == ["b", "a"]
    assert [film["id"] for film in quiz.recommend(answers.model_copy(update={"min_imdb_rating": 8}))["films"]] == ["b"]


def test_imdb_ranking_uses_verified_genres_and_retains_mood_priority(tmp_path):
    catalogues = {
        "a": (8.2, ["action", "adventure", "sci-fi"]),
        "b": (8.5, ["adventure", "fantasy"]),
        "c": (9.0, ["drama", "fantasy"]),
        "d": (9.1, ["drama"]),
        "e": (9.2, ["adventure", "animation"]),
        "f": (8.8, ["action"]),
    }
    films = {key: {"id": key, "title": key, "year": 2016, "directors": [], "genres": ["adventure"],
                   "runtime_minutes": 100} for key in catalogues}
    cache = tmp_path / "imdb" / "quiz-ratings.json"
    cache.parent.mkdir()
    cache.write_text(json.dumps({
        key: {"id": "tt1", "score": score, "votes": 10000, "title_key": f"2016:{key}", "genres": genres}
        for key, (score, genres) in catalogues.items()
    }), encoding="utf-8")
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {"adventure"} for key in films}),
                     data_dir=tmp_path)
    answers = QuizRequest(mood="adventure", max_runtime=120, era="2010s", discovery="any",
                          excluded_genres=["animation"], highest_rated=True, min_imdb_rating=8)
    picks = quiz.recommend(answers)["films"]
    assert [film["id"] for film in picks] == ["b", "a", "f"]
    assert picks[1]["genres"] == ["Action", "Adventure", "Science fiction"]
    assert "Mood match: Adventure, Action." in picks[1]["reasons"]


@pytest.mark.parametrize(("mood", "imdb", "catalogue"), [
    ("adventure", {"adventure", "animation", "comedy"}, {"animation", "comedy", "drama"}),
    ("light", {"action", "adventure", "comedy"}, {"action", "black-comedy", "superhero"}),
    ("romantic", {"comedy", "drama", "romance"}, {"comedy-drama", "drama", "romance"}),
])
def test_rated_moods_use_specific_catalogue_genres_to_check_tone(mood, imdb, catalogue):
    assert rated_mood_match(mood, imdb, catalogue) == (0, ())


def test_quiz_posters_fill_missing_art_without_replacing_catalogue_posters(tmp_path, monkeypatch):
    artwork = tmp_path / "artwork.json"
    supplemental = "https://image.tmdb.org/t/p/w342/supplemental.jpg"
    existing = "https://image.tmdb.org/t/p/w342/existing.jpg"
    credit = {"text": "Poster by Test Artist (CC BY 3.0)", "url": "https://commons.wikimedia.org/wiki/File:Test.png"}
    artwork.write_text(json.dumps({"films": {
        "missing": {"title_key": "2018:missing", "image": supplemental, "credit": credit["text"], "source": credit["url"]},
        "existing": {"title_key": "2018:existing", "image": supplemental},
        "remake": {"title_key": "1992:remake", "image": supplemental},
    }}), encoding="utf-8")
    monkeypatch.setattr("watchtogether.artwork.ARTWORK_PATH", artwork)
    films = {title: {"id": title, "title": title, "year": 2018, "directors": [], "genres": ["drama"]}
             for title in ("missing", "existing", "remake")}
    films["existing"]["image"] = existing
    quiz = MovieQuiz(SimpleNamespace(films=films, movie_genres={key: {"drama"} for key in films}))
    answer = QuizRequest(mood="any", max_runtime=None, era="any", discovery="any")
    assert {film["id"]: film["image"] for film in quiz.recommend(answer)["films"]} == {
        "missing": supplemental, "existing": existing, "remake": None,
    }
    assert {film["id"]: film["artwork_credit"] for film in quiz.recommend(answer)["films"]} == {
        "missing": credit, "existing": None, "remake": None,
    }

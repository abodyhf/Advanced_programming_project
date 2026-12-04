"""Run the real app on an isolated database and deterministic starter catalogue."""
import json
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from watchtogether.api import create_app


def main():
    with TemporaryDirectory(prefix="watchtogether-browser-") as directory:
        data_dir = Path(directory)
        # Synthetic ratings exercise the controls without relying on a live data provider.
        imdb = data_dir / "imdb"
        imdb.mkdir()
        (imdb / "quiz-ratings.json").write_text(json.dumps({
            "film:mad-max-fury-road-2015": {
                "id": "tt1", "title_key": "2015:madmaxfuryroad", "score": 8.6,
                "votes": 2500, "genres": ["action", "adventure", "sci-fi"],
            },
        }), encoding="utf-8")
        app = create_app(data_dir, ROOT / "data/catalog.json")
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ["WATCHTOGETHER_TEST_PORT"]), access_log=False)


if __name__ == "__main__":
    main()

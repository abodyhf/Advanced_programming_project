# Movie Finder plot index

`movie-story-index.json.gz` contains search terms and concept counts derived from
[Wikipedia Movie Plots by JustinR](https://www.kaggle.com/datasets/jrobischon/wikipedia-movie-plots).
The original plots are by Wikipedia contributors. Each record links to its
article and includes the corpus's origin label. The derived index is available
under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).

The index matches plot records to the bundled catalogues by normalized title and
release year. It also includes *War Dogs* (2016), with a short original premise
based on the [Warner Bros. trailer description](https://www.youtube.com/watch?v=Rwh9c_E3dJk)
and runtime verified against the [ICAA Film Database](https://sede.mcu.gob.es/CatalogoICAA/en-us/Peliculas/Detalle?Pelicula=60716).
Movie Finder can return these supplemental titles without adding them to group
recommendations or Movie Connections.

To rebuild the index, download the original CSV or ZIP and run:

```sh
python -m watchtogether.build_story_index path/to/wiki_movie_plots_deduped.csv
```

Plot search runs locally. Coverage depends on the source corpus, which does not
contain a plot for every film in the catalogue. Metadata filters and exact title
search still work for films without an indexed plot.

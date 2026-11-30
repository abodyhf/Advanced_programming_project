# Movie Finder credits

The compressed credits index contains [Wikidata](https://www.wikidata.org/wiki/Help:Data_access)
statements for the bundled films. The data is CC0. Credits include producers,
executive producers, screenwriters, composers, cinematographers, editors, and
production companies. Movie Finder combines these with the local cast and
director data. Records are incomplete where Wikidata lacks a credit.

The small supplemental file records credits missing from Wikidata and cites
the studio source for each film. To refresh the Wikidata snapshot, run
`python -m watchtogether.build_film_credits --contact https://your-contact.example`,
using a public contact URL or email. Movie Finder uses the snapshot offline.

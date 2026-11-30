"""Find short paths through the catalogue's film and person graph."""
from collections import defaultdict, deque


class MovieConnections:
    def __init__(self, graph):
        self.graph = graph
        self.credits = {}
        self.films_by_person = defaultdict(list)
        for film_id in sorted(graph.movies):
            credits = defaultdict(list)
            for field, role in (("cast", "Actor"), ("directors", "Director")):
                for person_id in dict.fromkeys(graph.people(film_id, field)):
                    credits[person_id].append(role)
            self.credits[film_id] = credits
            for person_id in sorted(credits):
                self.films_by_person[person_id].append(film_id)

    def shortest_path(self, start, end):
        queue = deque([start])
        previous = {start: None}
        seen_people = set()
        while queue:
            film_id = queue.popleft()
            if film_id == end:
                return self._path(previous, end)
            # Expanding a person's filmography once avoids comparing every pair of films.
            for person_id in sorted(self.credits[film_id]):
                if person_id in seen_people:
                    continue
                seen_people.add(person_id)
                for neighbor in self.films_by_person[person_id]:
                    if neighbor not in previous:
                        previous[neighbor] = (film_id, person_id)
                        queue.append(neighbor)
        return None

    def _path(self, previous, film_id):
        films = [self.graph.entities[film_id]]
        links = []
        while previous[film_id] is not None:
            parent, person_id = previous[film_id]
            links.append({
                "person": self.graph.entities[person_id]["label"],
                "from_roles": self.credits[parent][person_id],
                "to_roles": self.credits[film_id][person_id],
            })
            films.append(self.graph.entities[parent])
            film_id = parent
        return {"films": list(reversed(films)), "links": list(reversed(links))}

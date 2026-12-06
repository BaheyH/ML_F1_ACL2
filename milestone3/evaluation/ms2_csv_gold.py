"""Independent MS2 CSV oracle for Member 2 evaluation. No Neo4j dependency."""

from collections import Counter, defaultdict
import csv
from functools import cache
from pathlib import Path
from statistics import mean


MILESTONE2_DIR = Path(__file__).resolve().parents[2] / "milestone2"
_INTEGER = {
    "year", "round", "raceId", "driverId", "constructorId", "circuitId",
    "resultId", "qualifyId", "statusId", "alt", "position", "positionOrder",
    "grid", "stop", "lap", "milliseconds",
}


@cache
def _read(table):
    with (MILESTONE2_DIR / f"{table}.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = [{key: value.strip() for key, value in row.items()} for row in csv.DictReader(stream)]
    return [
        {key: (None if value in {"", r"\N"} or value.lower() == "nan" else
               int(value) if key in _INTEGER else float(value) if key == "points" else value)
         for key, value in row.items()}
        for row in rows
    ]


def _by_id(table, key):
    return {row[key]: row for row in _read(table)}


def _canonical(rows):
    chosen = {}
    for row in sorted(rows, key=lambda r: ((r["grid"] or 0) <= 0,
                                            r["positionOrder"] or float("inf"), r["resultId"])):
        chosen.setdefault((row["raceId"], row["driverId"]), row)
    return list(chosen.values())


def _order(value):
    return value if value is not None else float("inf")


def calculate_gold(template, parameters):
    """Return all expected rows, in display order, under the documented policies."""
    p = parameters
    races = _by_id("races", "raceId")
    drivers = _by_id("drivers", "driverId")
    constructors = _by_id("constructors", "constructorId")
    circuits = _by_id("circuits", "circuitId")
    statuses = _by_id("status", "statusId")
    race_id, driver_id, circuit_id, constructor_id, year = (
        p.get(key) for key in ("race_id", "driver_id", "circuit_id", "constructor_id", "year")
    )
    start, end = p.get("start_year"), p.get("end_year")

    def season_matches(y):
        return (year is None or y == year) and (start is None or y >= start) and (end is None or y <= end)

    def driver_name(d):
        return f"{drivers[d]['forename']} {drivers[d]['surname']}"

    def status(r):
        return statuses[r["statusId"]]["status"]

    def classified(r):
        return status(r) == "Finished" or status(r).startswith("+")

    def driver_fields(d):
        return {"driver_id": d, "driver_name": driver_name(d)}

    def circuit_fields(c):
        return {"circuit_id": c, "circuit_name": circuits[c]["name"]}

    def race_fields(r):
        return {"race_id": r, "race_name": races[r]["name"]}

    def in_scope(r):
        race = races[r["raceId"]]
        return season_matches(race["year"]) and (race_id is None or r["raceId"] == race_id)

    results = _read("results")
    if template.startswith(("driver_season_", "driver_circuit_")):
        rows = [r for r in results if r["driverId"] == driver_id and in_scope(r)
                and (circuit_id is None or races[r["raceId"]]["circuitId"] == circuit_id)]
        if template != "driver_season_points":
            rows = _canonical(rows)
        base = driver_fields(driver_id) | ({"season_year": year} if circuit_id is None else circuit_fields(circuit_id))
        if template.endswith("points"):
            fields = {"total_points": sum(r["points"] or 0 for r in rows), "race_entries": len(rows)}
        elif template.endswith("average_finish"):
            rows = [r for r in rows if classified(r)]
            values = [r["positionOrder"] for r in rows if r["positionOrder"] is not None]
            fields = {"average_finish": mean(values) if values else None, "eligible_starts": len(rows)}
        elif template.endswith("starts"):
            rows = [r for r in rows if (r["grid"] or 0) > 0]
            fields = {"starts": len(rows)}
        else:
            wins = template.endswith("wins")
            fields = {"wins" if wins else "podiums": sum(
                r["position"] == 1 if wins else _order(r["positionOrder"]) <= 3 for r in rows
            ), "race_entries": len(rows)}
        return [base | fields] if rows else []

    if template.startswith("constructor_"):
        rows = _canonical(r for r in results if r["constructorId"] == constructor_id and in_scope(r))
        if not rows:
            return []
        count = len(rows)
        fields = {
            "constructor_id": constructor_id, "constructor_name": constructors[constructor_id]["name"], "entries": count,
        }
        if template.endswith("points"):
            fields["total_points"] = sum(r["points"] or 0 for r in rows)
        elif template.endswith("reliability"):
            finishes = sum(classified(r) for r in rows)
            fields.update(classified=finishes, reliability=finishes / count)
        elif template.endswith("wins"):
            fields["wins"] = sum(r["position"] == 1 for r in rows)
        else:
            fields["podiums"] = sum(_order(r["positionOrder"]) <= 3 for r in rows)
        return [fields]

    if template.startswith("head_to_head"):
        qualifying = template == "head_to_head_qualifying"
        a, b = p["driver_a_id"], p["driver_b_id"]
        rows = [r for r in (_read("qualifying") if qualifying else results)
                if r["driverId"] in {a, b} and in_scope(r)
                and (constructor_id is None or r["constructorId"] == constructor_id)]
        rows = (sorted(rows, key=lambda r: (_order(r["position"]), r["qualifyId"]))
                if qualifying else _canonical(rows))
        by_driver = defaultdict(dict)
        for r in rows:
            by_driver[r["driverId"]].setdefault(r["raceId"], r["position" if qualifying else "positionOrder"])
        shared = by_driver[a].keys() & by_driver[b].keys()
        positions = [(by_driver[a][race], by_driver[b][race]) for race in shared]
        comparable = [(x, y) for x, y in positions if x is not None and y is not None]
        return [{
            "driver_a_id": a, "driver_a_name": driver_name(a),
            "driver_b_id": b, "driver_b_name": driver_name(b),
            "shared_qualifying_sessions" if qualifying else "shared_races": len(shared),
            "driver_a_ahead": sum(x < y for x, y in comparable),
            "driver_b_ahead": sum(y < x for x, y in comparable),
            "ties": sum(x == y for x, y in comparable),
        }] if shared else []

    if template.startswith(("race_", "grid_")):
        rows = _canonical(r for r in results if r["raceId"] == race_id)
        if template.startswith("grid_"):
            rows = [r for r in rows if (r["grid"] or 0) > 0 and classified(r)
                    and (driver_id is None or r["driverId"] == driver_id)]
            loss = template.endswith("loss")
            rows.sort(key=lambda r: (
                (1 if loss else -1) * (r["grid"] - r["positionOrder"]),
                (-1 if loss else 1) * r["positionOrder"], r["driverId"],
            ))
            return [{
                "race_id": race_id, **driver_fields(r["driverId"]), "grid": r["grid"],
                "position_order": r["positionOrder"], "positions_change": r["grid"] - r["positionOrder"],
                **({"status": status(r)} if template == "grid_driver_gain" else {}),
            } for r in rows[:1]]
        rows.sort(key=lambda r: (_order(r["positionOrder"]), r["driverId"]))
        if template == "race_winner":
            rows = sorted((r for r in rows if r["position"] == 1), key=lambda r: r["driverId"])[:1]
        elif template != "race_classification":
            limit = 3 if template == "race_podium" else 10
            rows = [r for r in rows if _order(r["positionOrder"]) <= limit][:limit]
        return [{
            **race_fields(race_id), **driver_fields(r["driverId"]), "race_date": races[race_id]["date"],
            "position_order": r["positionOrder"], "constructor_name": constructors[r["constructorId"]]["name"],
            "points": r["points"], "status": status(r),
            **({"position": r["position"], "grid": r["grid"]} if template == "race_classification" else {}),
        } for r in rows[:40]]

    if template.startswith("circuit_"):
        if circuit_id not in circuits:
            return []
        c = circuits[circuit_id]
        if template == "circuit_race_count":
            count = sum(r["circuitId"] == circuit_id and season_matches(r["year"]) for r in races.values())
            return [circuit_fields(circuit_id) | {"race_count": count}] if count else []
        fields = {
            "circuit_location": {"location": c["location"], "country": c["country"]},
            "circuit_country": {"country": c["country"]},
            "circuit_altitude": {"altitude_metres": c["alt"]},
        }
        return [circuit_fields(circuit_id) | fields[template]]

    if template.startswith("qualifying_"):
        rows = [r for r in _read("qualifying") if in_scope(r)
                and (driver_id is None or r["driverId"] == driver_id)]
        if template.endswith("appearances"):
            return [driver_fields(driver_id) | {
                "season_year": year, "q3_appearances": sum(r["q3"] is not None for r in rows),
            }] if rows else []
        rows.sort(key=lambda r: (_order(r["position"]), r["driverId"], r["qualifyId"]))
        if template.endswith("pole"):
            rows = [r for r in rows if r["position"] == 1][:1]
        return [{
            **race_fields(race_id), **driver_fields(r["driverId"]), "qualifying_position": r["position"],
            "constructor_name": constructors[r["constructorId"]]["name"],
            **({key: r[key] for key in ("q1", "q2", "q3")} if template != "qualifying_positions" else {}),
        } for r in rows[:40]]

    if template.startswith("pit_"):
        stops = {(r["driverId"], r["stop"]): r for r in _read("pit_stops") if r["raceId"] == race_id}
        if not stops:
            return []
        counts = Counter(d for d, _ in stops)
        entries = {r["driverId"] for r in results if r["raceId"] == race_id
                   and (template != "pit_average_count" or (r["grid"] or 0) > 0)}
        if template == "pit_average_count":
            values = [counts[d] for d in entries]
            return [race_fields(race_id) | {
                "eligible_drivers": len(values), "drivers_with_stops": sum(v > 0 for v in values),
                "average_pit_stop_count": mean(values),
            }] if values else []
        if template == "pit_driver_count":
            return [race_fields(race_id) | driver_fields(driver_id) | {
                "pit_stop_count": counts[driver_id],
            }] if driver_id in entries else []
        if template == "pit_fastest":
            best = min((r["milliseconds"] for r in stops.values() if (r["milliseconds"] or 0) > 0), default=None)
            keys = sorted(key for key, r in stops.items() if best is not None and r["milliseconds"] == best)[:10]
        else:
            keys = sorted(key for key in stops if key[0] == driver_id)[:20]
        return [{
            **race_fields(race_id), **driver_fields(d), "event_id": f"{race_id}:{d}:{stop}",
            "stop_number": stop, "lap": stops[d, stop]["lap"],
            "duration": stops[d, stop]["duration"], "milliseconds": stops[d, stop]["milliseconds"],
        } for d, stop in keys]

    if template == "season_team_changes":
        counts = defaultdict(Counter)
        for r in results:
            y = races[r["raceId"]]["year"]
            if y in (year, end):
                counts[r["driverId"], y][r["constructorId"]] += 1
        primary = {key: min(cs, key=lambda c: (-cs[c], c)) for key, cs in counts.items()}
        changes = []
        for d in sorted(drivers, key=lambda d: (driver_name(d), d)):
            first, last = primary.get((d, year)), primary.get((d, end))
            if first is not None and last is not None and first != last:
                changes.append(driver_fields(d) | {
                    "start_year": year, "end_year": end, "start_constructor_name": constructors[first]["name"],
                    "end_constructor_name": constructors[last]["name"],
                })
        return changes[:100]

    rows = [r for r in results if in_scope(r)]
    if not rows:
        return []
    if template in {"season_driver_count", "season_team_count"}:
        driver_count = template == "season_driver_count"
        column = "driverId" if driver_count else "constructorId"
        return [{"season_year": year, "driver_count" if driver_count else "team_count": len({r[column] for r in rows})}]
    if template == "season_points_leader":
        totals = Counter()
        for row in rows:
            totals[row["driverId"]] += row["points"] or 0
        highest = max(totals.values())
        return [driver_fields(d) | {"season_year": year, "total_points": highest}
                for d in sorted(totals) if totals[d] == highest][:100]
    raise ValueError(f"Missing CSV oracle for {template}")

import os
import csv
from neo4j import GraphDatabase


def load_config(config_path="config.txt"):
    if not os.path.exists(config_path):
        fallback = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.txt")
        if os.path.exists(fallback):
            config_path = fallback

    config = {}
    with open(config_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                config[k.strip()] = v.strip()
    return config


def clean_val(v):
    if v is None:
        return None
    s = str(v).strip()
    if s == r"\N" or s == "" or s.lower() == "nan":
        return None
    return s


def to_int(v):
    cv = clean_val(v)
    return int(cv) if cv is not None else None


def to_float(v):
    cv = clean_val(v)
    return float(cv) if cv is not None else None


def to_str(v):
    return clean_val(v)


def get_csv_path(filename, search_dirs):
    for d in search_dirs:
        candidate = os.path.join(d, filename)
        if os.path.exists(candidate):
            return candidate
    raise FileNotFoundError(f"Could not find {filename} in {search_dirs}")


def create_constraints(session):
    constraints = [
        "CREATE CONSTRAINT driver_id_unique IF NOT EXISTS FOR (d:Driver) REQUIRE d.driverId IS UNIQUE",
        "CREATE CONSTRAINT constructor_id_unique IF NOT EXISTS FOR (c:Constructor) REQUIRE c.constructorId IS UNIQUE",
        "CREATE CONSTRAINT circuit_id_unique IF NOT EXISTS FOR (c:Circuit) REQUIRE c.circuitId IS UNIQUE",
        "CREATE CONSTRAINT season_year_unique IF NOT EXISTS FOR (s:Season) REQUIRE s.year IS UNIQUE",
        "CREATE CONSTRAINT status_id_unique IF NOT EXISTS FOR (s:Status) REQUIRE s.statusId IS UNIQUE",
        "CREATE CONSTRAINT race_id_unique IF NOT EXISTS FOR (r:Race) REQUIRE r.raceId IS UNIQUE",
        "CREATE CONSTRAINT result_id_unique IF NOT EXISTS FOR (r:Result) REQUIRE r.resultId IS UNIQUE",
        "CREATE CONSTRAINT qualifying_id_unique IF NOT EXISTS FOR (q:Qualifying) REQUIRE q.qualifyId IS UNIQUE",
        "CREATE CONSTRAINT pitstop_event_unique IF NOT EXISTS FOR (p:PitStop) REQUIRE p.eventId IS UNIQUE",
    ]
    for c in constraints:
        session.run(c)


def build_kg():
    config = load_config()
    uri = config.get("URI", "neo4j://localhost:7687")
    username = config.get("USERNAME", "neo4j")
    password = config.get("PASSWORD", "your_password")
    database = config.get("DATABASE")

    script_dir = os.path.dirname(os.path.abspath(__file__))
    search_dirs = [script_dir, os.getcwd()]

    driver_auth = (username, password)
    driver = GraphDatabase.driver(uri, auth=driver_auth)

    session_kwargs = {}
    if database:
        session_kwargs["database"] = database

    with driver.session(**session_kwargs) as session:
        print("Connected to Neo4j successfully.")
        print("Creating uniqueness constraints...")
        create_constraints(session)

        # 1. Seasons
        seasons_path = get_csv_path("seasons.csv", search_dirs)
        with open(seasons_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = [{"year": to_int(row["year"])} for row in reader if to_int(row["year"]) is not None]
        session.run(
            """
            UNWIND $batch AS row
            MERGE (s:Season {year: row.year})
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Season nodes.")

        # 2. Status
        status_path = get_csv_path("status.csv", search_dirs)
        with open(status_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = [
                {"statusId": to_int(row["statusId"]), "status": to_str(row["status"])}
                for row in reader if to_int(row["statusId"]) is not None
            ]
        session.run(
            """
            UNWIND $batch AS row
            MERGE (s:Status {statusId: row.statusId})
            SET s.status = row.status
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Status nodes.")

        # 3. Circuits
        circuits_path = get_csv_path("circuits.csv", search_dirs)
        with open(circuits_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                cid = to_int(row["circuitId"])
                if cid is None:
                    continue
                props = {
                    "circuitId": cid,
                    "circuitRef": to_str(row.get("circuitRef")),
                    "circuit_name": to_str(row.get("name")),
                    "circuit_loc": to_str(row.get("location")),
                    "circuit_country": to_str(row.get("country")),
                    "lat": to_float(row.get("lat")),
                    "lng": to_float(row.get("lng")),
                }
                alt = to_int(row.get("alt"))
                if alt is not None:
                    props["alt"] = alt
                props = {k: v for k, v in props.items() if v is not None}
                batch.append({"circuitId": cid, "props": props})
        session.run(
            """
            UNWIND $batch AS row
            MERGE (c:Circuit {circuitId: row.circuitId})
            SET c += row.props
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Circuit nodes.")

        # 4. Constructors
        constructors_path = get_csv_path("constructors.csv", search_dirs)
        with open(constructors_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                cid = to_int(row["constructorId"])
                if cid is None:
                    continue
                props = {
                    "constructorId": cid,
                    "constructorRef": to_str(row.get("constructorRef")),
                    "constructor_name": to_str(row.get("name")),
                    "constructor_nationality": to_str(row.get("nationality")),
                }
                props = {k: v for k, v in props.items() if v is not None}
                batch.append({"constructorId": cid, "props": props})
        session.run(
            """
            UNWIND $batch AS row
            MERGE (c:Constructor {constructorId: row.constructorId})
            SET c += row.props
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Constructor nodes.")

        # 5. Drivers
        drivers_path = get_csv_path("drivers.csv", search_dirs)
        with open(drivers_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                did = to_int(row["driverId"])
                if did is None:
                    continue
                props = {
                    "driverId": did,
                    "driverRef": to_str(row.get("driverRef")),
                    "forename": to_str(row.get("forename")),
                    "surname": to_str(row.get("surname")),
                    "nationality": to_str(row.get("nationality")),
                }
                num = to_int(row.get("number"))
                if num is not None:
                    props["number"] = num
                code = to_str(row.get("code"))
                if code is not None:
                    props["code"] = code
                props = {k: v for k, v in props.items() if v is not None}
                dob = to_str(row.get("dob"))
                batch.append({"driverId": did, "props": props, "dob": dob})
        session.run(
            """
            UNWIND $batch AS row
            MERGE (d:Driver {driverId: row.driverId})
            SET d += row.props
            SET d.dob = CASE WHEN row.dob IS NOT NULL THEN date(row.dob) ELSE null END
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Driver nodes.")

        # 6. Races + Relationships (:AT_CIRCUIT, :IN_SEASON)
        races_path = get_csv_path("races.csv", search_dirs)
        with open(races_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            for row in reader:
                rid = to_int(row["raceId"])
                if rid is None:
                    continue
                props = {
                    "raceId": rid,
                    "year": to_int(row.get("year")),
                    "round": to_int(row.get("round")),
                    "name": to_str(row.get("name")),
                }
                tm = to_str(row.get("time"))
                if tm is not None:
                    props["time"] = tm
                props = {k: v for k, v in props.items() if v is not None}
                dt = to_str(row.get("date"))
                circuit_id = to_int(row.get("circuitId"))
                year = to_int(row.get("year"))
                batch.append({"raceId": rid, "props": props, "date": dt, "circuitId": circuit_id, "year": year})
        session.run(
            """
            UNWIND $batch AS row
            MERGE (r:Race {raceId: row.raceId})
            SET r += row.props
            SET r.date = CASE WHEN row.date IS NOT NULL THEN date(row.date) ELSE null END
            WITH r, row
            MATCH (c:Circuit {circuitId: row.circuitId})
            MATCH (s:Season {year: row.year})
            MERGE (r)-[:AT_CIRCUIT]->(c)
            MERGE (r)-[:IN_SEASON]->(s)
            """,
            batch=batch
        )
        print(f"Loaded {len(batch)} Race nodes and their relationships.")

        # 7. Results + Relationships (:FOR_RACE, :BY_DRIVER, :FOR_CONSTRUCTOR, :HAS_STATUS)
        results_path = get_csv_path("results.csv", search_dirs)
        with open(results_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            count = 0
            for row in reader:
                resid = to_int(row["resultId"])
                if resid is None:
                    continue
                props = {
                    "resultId": resid,
                    "grid": to_int(row.get("grid")),
                    "positionOrder": to_int(row.get("positionOrder")),
                    "points": to_float(row.get("points")),
                    "laps": to_int(row.get("laps")),
                }
                for int_field in ["number", "position", "milliseconds", "fastestLap", "rank"]:
                    val = to_int(row.get(int_field))
                    if val is not None:
                        props[int_field] = val
                for str_field in ["positionText", "time", "fastestLapTime"]:
                    val = to_str(row.get(str_field))
                    if val is not None:
                        props[str_field] = val
                speed = to_float(row.get("fastestLapSpeed"))
                if speed is not None:
                    props["fastestLapSpeed"] = speed

                props = {k: v for k, v in props.items() if v is not None}
                batch.append({
                    "resultId": resid,
                    "props": props,
                    "raceId": to_int(row.get("raceId")),
                    "driverId": to_int(row.get("driverId")),
                    "constructorId": to_int(row.get("constructorId")),
                    "statusId": to_int(row.get("statusId")),
                })

                if len(batch) >= 5000:
                    session.run(
                        """
                        UNWIND $batch AS row
                        MERGE (res:Result {resultId: row.resultId})
                        SET res += row.props
                        WITH res, row
                        MATCH (ra:Race {raceId: row.raceId})
                        MATCH (d:Driver {driverId: row.driverId})
                        MATCH (c:Constructor {constructorId: row.constructorId})
                        MATCH (st:Status {statusId: row.statusId})
                        MERGE (res)-[:FOR_RACE]->(ra)
                        MERGE (res)-[:BY_DRIVER]->(d)
                        MERGE (res)-[:FOR_CONSTRUCTOR]->(c)
                        MERGE (res)-[:HAS_STATUS]->(st)
                        """,
                        batch=batch
                    )
                    count += len(batch)
                    batch = []

            if batch:
                session.run(
                    """
                    UNWIND $batch AS row
                    MERGE (res:Result {resultId: row.resultId})
                    SET res += row.props
                    WITH res, row
                    MATCH (ra:Race {raceId: row.raceId})
                    MATCH (d:Driver {driverId: row.driverId})
                    MATCH (c:Constructor {constructorId: row.constructorId})
                    MATCH (st:Status {statusId: row.statusId})
                    MERGE (res)-[:FOR_RACE]->(ra)
                    MERGE (res)-[:BY_DRIVER]->(d)
                    MERGE (res)-[:FOR_CONSTRUCTOR]->(c)
                    MERGE (res)-[:HAS_STATUS]->(st)
                    """,
                    batch=batch
                )
                count += len(batch)
        print(f"Loaded {count} Result nodes and their relationships.")

        # 8. Qualifying + Relationships (:FOR_RACE, :BY_DRIVER, :FOR_CONSTRUCTOR)
        qual_path = get_csv_path("qualifying.csv", search_dirs)
        with open(qual_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            count = 0
            for row in reader:
                qid = to_int(row["qualifyId"])
                if qid is None:
                    continue
                props = {"qualifyId": qid}
                num = to_int(row.get("number"))
                if num is not None:
                    props["number"] = num
                pos = to_int(row.get("position"))
                if pos is not None:
                    props["position"] = pos
                for qf in ["q1", "q2", "q3"]:
                    qv = to_str(row.get(qf))
                    if qv is not None:
                        props[qf] = qv

                props = {k: v for k, v in props.items() if v is not None}
                batch.append({
                    "qualifyId": qid,
                    "props": props,
                    "raceId": to_int(row.get("raceId")),
                    "driverId": to_int(row.get("driverId")),
                    "constructorId": to_int(row.get("constructorId")),
                })

                if len(batch) >= 5000:
                    session.run(
                        """
                        UNWIND $batch AS row
                        MERGE (q:Qualifying {qualifyId: row.qualifyId})
                        SET q += row.props
                        WITH q, row
                        MATCH (ra:Race {raceId: row.raceId})
                        MATCH (d:Driver {driverId: row.driverId})
                        MATCH (c:Constructor {constructorId: row.constructorId})
                        MERGE (q)-[:FOR_RACE]->(ra)
                        MERGE (q)-[:BY_DRIVER]->(d)
                        MERGE (q)-[:FOR_CONSTRUCTOR]->(c)
                        """,
                        batch=batch
                    )
                    count += len(batch)
                    batch = []

            if batch:
                session.run(
                    """
                    UNWIND $batch AS row
                    MERGE (q:Qualifying {qualifyId: row.qualifyId})
                    SET q += row.props
                    WITH q, row
                    MATCH (ra:Race {raceId: row.raceId})
                    MATCH (d:Driver {driverId: row.driverId})
                    MATCH (c:Constructor {constructorId: row.constructorId})
                    MERGE (q)-[:FOR_RACE]->(ra)
                    MERGE (q)-[:BY_DRIVER]->(d)
                    MERGE (q)-[:FOR_CONSTRUCTOR]->(c)
                    """,
                    batch=batch
                )
                count += len(batch)
        print(f"Loaded {count} Qualifying nodes and their relationships.")

        # 9. PitStop + Relationships (:FOR_RACE, :BY_DRIVER)
        pit_path = get_csv_path("pit_stops.csv", search_dirs)
        with open(pit_path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            batch = []
            count = 0
            for row in reader:
                race_id = to_int(row.get("raceId"))
                driver_id = to_int(row.get("driverId"))
                stop = to_int(row.get("stop"))
                if race_id is None or driver_id is None or stop is None:
                    continue
                event_id = f"{race_id}:{driver_id}:{stop}"
                props = {
                    "eventId": event_id,
                    "stop": stop,
                    "lap": to_int(row.get("lap")),
                    "time": to_str(row.get("time")),
                    "duration": to_str(row.get("duration")),
                }
                ms = to_int(row.get("milliseconds"))
                if ms is not None:
                    props["milliseconds"] = ms
                props = {k: v for k, v in props.items() if v is not None}

                batch.append({
                    "eventId": event_id,
                    "props": props,
                    "raceId": race_id,
                    "driverId": driver_id,
                })

                if len(batch) >= 5000:
                    session.run(
                        """
                        UNWIND $batch AS row
                        MERGE (p:PitStop {eventId: row.eventId})
                        SET p += row.props
                        WITH p, row
                        MATCH (ra:Race {raceId: row.raceId})
                        MATCH (d:Driver {driverId: row.driverId})
                        MERGE (p)-[:FOR_RACE]->(ra)
                        MERGE (p)-[:BY_DRIVER]->(d)
                        """,
                        batch=batch
                    )
                    count += len(batch)
                    batch = []

            if batch:
                session.run(
                    """
                    UNWIND $batch AS row
                    MERGE (p:PitStop {eventId: row.eventId})
                    SET p += row.props
                    WITH p, row
                    MATCH (ra:Race {raceId: row.raceId})
                    MATCH (d:Driver {driverId: row.driverId})
                    MERGE (p)-[:FOR_RACE]->(ra)
                    MERGE (p)-[:BY_DRIVER]->(d)
                    """,
                    batch=batch
                )
                count += len(batch)
        print(f"Loaded {count} PitStop nodes and their relationships.")

        # Verification of graph totals
        node_count = session.run("MATCH (n) RETURN count(n) AS total").single()["total"]
        rel_count = session.run("MATCH ()-[r]->() RETURN count(r) AS total").single()["total"]
        print("=" * 60)
        print(f"Graph Construction Complete!")
        print(f"Total Nodes: {node_count:,} (Expected: 51,113)")
        print(f"Total Relationships: {rel_count:,} (Expected: 163,510)")
        print("=" * 60)

    driver.close()


if __name__ == "__main__":
    build_kg()

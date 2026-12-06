"""Lazy, read-only execution of approved Member 2 Cypher templates."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Callable, Mapping

from neo4j import GraphDatabase, READ_ACCESS
from neo4j.exceptions import AuthError, Neo4jError, ServiceUnavailable

from .cypher_templates import REGISTRY, TemplateRegistry


class Neo4jClientError(RuntimeError):
    """Base client error; messages never contain a URI or password."""


class Neo4jConfigurationError(Neo4jClientError):
    pass


class Neo4jConnectionError(Neo4jClientError):
    pass


class Neo4jAuthenticationError(Neo4jClientError):
    pass


class Neo4jQueryExecutionError(Neo4jClientError):
    pass


_ENV_KEYS = {
    "uri": ("URI", "NEO4J_URI"),
    "username": ("USERNAME", "NEO4J_USERNAME"),
    "password": ("PASSWORD", "NEO4J_PASSWORD"),
    "database": ("DATABASE", "NEO4J_DATABASE"),
}

# Only the explicit Neo4j names are safe to treat as intentional process-level
# overrides.  In particular, Windows always provides USERNAME for the logged-in
# account, which must never be mistaken for the Aura account name.
_EXPLICIT_PROCESS_KEYS = {
    "uri": "NEO4J_URI",
    "username": "NEO4J_USERNAME",
    "password": "NEO4J_PASSWORD",
    "database": "NEO4J_DATABASE",
}
_GENERIC_PROCESS_KEYS = {
    "uri": "URI",
    "username": None,
    "password": "PASSWORD",
    "database": "DATABASE",
}


def _read_env_file(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        source = line.strip()
        if not source or source.startswith("#"):
            continue
        key, separator, value = source.partition("=")
        if separator:
            values[key.strip()] = value.strip().strip('"').strip("'")
    return values


@dataclass(frozen=True)
class Neo4jConfig:
    """M3 configuration, with password redacted from representation."""

    uri: str
    username: str
    password: str = field(repr=False)
    database: str

    @classmethod
    def load(
        cls,
        *,
        env_path: Path | None = None,
        environ: Mapping[str, str] | None = None,
    ) -> "Neo4jConfig":
        """Load config with explicit Neo4j overrides ahead of the shared file.

        Generic process names are only a fallback when the .env has no value;
        ``USERNAME`` is deliberately never used because Windows defines it for
        the local account.
        """

        environment = os.environ if environ is None else environ
        file_values = _read_env_file(
            env_path if env_path is not None else Path(__file__).resolve().parents[1] / ".env"
        )
        values: dict[str, str] = {}
        missing: list[str] = []
        for field_name, aliases in _ENV_KEYS.items():
            explicit_key = _EXPLICIT_PROCESS_KEYS[field_name]
            value = environment.get(explicit_key, "").strip()
            if not value:
                value = next(
                    (file_values.get(key, "").strip() for key in aliases if file_values.get(key, "").strip()),
                    "",
                )
            if not value:
                generic_key = _GENERIC_PROCESS_KEYS[field_name]
                if generic_key is not None:
                    value = environment.get(generic_key, "").strip()
            if value:
                values[field_name] = value
            else:
                missing.append(aliases[0])
        if missing:
            raise Neo4jConfigurationError(
                "Neo4j configuration is missing required keys: " + ", ".join(missing)
            )
        return cls(**values)


def _serialise(value: Any) -> Any:
    """Convert Neo4j record values to JSON-compatible values."""

    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(key): _serialise(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_serialise(item) for item in value]
    if hasattr(value, "items"):
        return {str(key): _serialise(item) for key, item in value.items()}
    if hasattr(value, "iso_format"):
        return value.iso_format()
    return str(value)


# Each evidence query matches a specific returned row. IDs and facts are bound
# values and the only query strings available are the fixed projections below.
_EVIDENCE_PREFIX = """
UNWIND range(0, size($facts)-1) AS row_index
WITH row_index, $facts[row_index] AS fact
CALL (fact) {
"""
_EVIDENCE_SUFFIX = """
}
RETURN row_index,
       [n IN matched_nodes | {id:elementId(n), labels:labels(n), properties:properties(n)}] AS nodes,
       [e IN matched_edges | {id:elementId(e), type:type(e),
                              source:elementId(startNode(e)), target:elementId(endNode(e))}] AS edges
ORDER BY row_index LIMIT 40
"""
_EVIDENCE_QUERIES = {
    "circuit": """
MATCH (ci:Circuit {circuitId:fact.circuit_id})
WHERE ci.circuit_name=fact.circuit_name
  AND (NOT 'location' IN keys(fact) OR ci.circuit_loc=fact.location OR (ci.circuit_loc IS NULL AND fact.location IS NULL))
  AND (NOT 'country' IN keys(fact) OR ci.circuit_country=fact.country OR (ci.circuit_country IS NULL AND fact.country IS NULL))
  AND (NOT 'altitude_metres' IN keys(fact) OR ci.alt=fact.altitude_metres OR (ci.alt IS NULL AND fact.altitude_metres IS NULL))
RETURN [ci] AS matched_nodes, [] AS matched_edges LIMIT 1
""",
    "result": """
MATCH p=(d:Driver {driverId:fact.driver_id})<-[:BY_DRIVER]-(r:Result)
        -[:FOR_RACE]->(ra:Race {raceId:fact.race_id})
MATCH (r)-[rc:FOR_CONSTRUCTOR]->(c:Constructor)
MATCH (r)-[rs:HAS_STATUS]->(s:Status)
WITH fact,p,r,ra,d,rc,c,rs,s
ORDER BY CASE WHEN r.grid>0 THEN 0 ELSE 1 END, r.positionOrder, r.resultId
LIMIT 1
WITH fact,p,r,ra,d,rc,c,rs,s
WHERE r.positionOrder=fact.position_order AND d.forename+' '+d.surname=fact.driver_name
  AND (NOT 'race_name' IN keys(fact) OR ra.name=fact.race_name)
  AND (NOT 'race_date' IN keys(fact) OR ra.date=date(fact.race_date))
  AND (NOT 'constructor_name' IN keys(fact) OR c.constructor_name=fact.constructor_name)
  AND (NOT 'status' IN keys(fact) OR s.status=fact.status)
  AND (NOT 'points' IN keys(fact) OR r.points=fact.points OR (r.points IS NULL AND fact.points IS NULL))
  AND (NOT 'position' IN keys(fact) OR r.position=fact.position OR (r.position IS NULL AND fact.position IS NULL))
  AND (NOT 'grid' IN keys(fact) OR r.grid=fact.grid OR (r.grid IS NULL AND fact.grid IS NULL))
  AND (NOT 'positions_change' IN keys(fact)
       OR (r.grid>0 AND (s.status='Finished' OR s.status STARTS WITH '+')
           AND r.grid-r.positionOrder=fact.positions_change))
RETURN nodes(p)+[c,s] AS matched_nodes, relationships(p)+[rc,rs] AS matched_edges LIMIT 1
""",
    "qualifying": """
MATCH p=(d:Driver {driverId:fact.driver_id})<-[:BY_DRIVER]-(q:Qualifying)
        -[:FOR_RACE]->(ra:Race {raceId:fact.race_id})
MATCH (q)-[qc:FOR_CONSTRUCTOR]->(c:Constructor)
WHERE q.position=fact.qualifying_position AND ra.name=fact.race_name
  AND d.forename+' '+d.surname=fact.driver_name AND c.constructor_name=fact.constructor_name
  AND (NOT 'q1' IN keys(fact) OR q.q1=fact.q1 OR (q.q1 IS NULL AND fact.q1 IS NULL))
  AND (NOT 'q2' IN keys(fact) OR q.q2=fact.q2 OR (q.q2 IS NULL AND fact.q2 IS NULL))
  AND (NOT 'q3' IN keys(fact) OR q.q3=fact.q3 OR (q.q3 IS NULL AND fact.q3 IS NULL))
RETURN nodes(p)+[c] AS matched_nodes, relationships(p)+[qc] AS matched_edges
ORDER BY q.qualifyId LIMIT 1
""",
    "pit": """
MATCH p=(d:Driver {driverId:fact.driver_id})<-[:BY_DRIVER]-(ps:PitStop {eventId:fact.event_id})
        -[:FOR_RACE]->(ra:Race {raceId:fact.race_id})
WHERE ra.name=fact.race_name AND d.forename+' '+d.surname=fact.driver_name
  AND ps.stop=fact.stop_number AND ps.lap=fact.lap
  AND (ps.duration=fact.duration OR (ps.duration IS NULL AND fact.duration IS NULL))
  AND (ps.milliseconds=fact.milliseconds OR (ps.milliseconds IS NULL AND fact.milliseconds IS NULL))
RETURN nodes(p) AS matched_nodes, relationships(p) AS matched_edges LIMIT 1
""",
}


class Neo4jReadOnlyClient:
    """Own a lazy driver and execute only approved registry templates."""

    def __init__(
        self,
        config: Neo4jConfig | None = None,
        *,
        registry: TemplateRegistry = REGISTRY,
        driver_factory: Callable[..., Any] = GraphDatabase.driver,
        allow_development: bool = False,
    ) -> None:
        self._config = config
        self._registry = registry
        self._driver_factory = driver_factory
        self._allow_development = allow_development
        self._driver: Any | None = None

    @property
    def config(self) -> Neo4jConfig:
        if self._config is None:
            self._config = Neo4jConfig.load()
        return self._config

    def _get_driver(self) -> Any:
        if self._driver is None:
            try:
                self._driver = self._driver_factory(
                    self.config.uri, auth=(self.config.username, self.config.password)
                )
            except AuthError as error:
                raise Neo4jAuthenticationError("Neo4j authentication failed") from error
            except (ServiceUnavailable, OSError) as error:
                raise Neo4jConnectionError("Neo4j connection could not be established") from error
            except Exception as error:
                raise Neo4jConnectionError("Neo4j driver could not be initialized") from error
        return self._driver

    def verify_connectivity(self) -> bool:
        """Perform driver connectivity verification without executing Cypher."""

        try:
            self._get_driver().verify_connectivity()
        except AuthError as error:
            raise Neo4jAuthenticationError("Neo4j authentication failed") from error
        except (ServiceUnavailable, OSError) as error:
            raise Neo4jConnectionError("Neo4j connectivity verification failed") from error
        except Exception as error:
            raise Neo4jConnectionError("Neo4j connectivity verification failed") from error
        return True

    @staticmethod
    def _read_rows(transaction: Any, query: str, parameters: Mapping[str, Any]) -> list[dict[str, Any]]:
        result = transaction.run(query, parameters=dict(parameters))
        return [_serialise(record.data()) for record in result]

    @staticmethod
    def _read_table(transaction: Any, query: str, parameters: Mapping[str, Any]) -> tuple[list[str], list[dict[str, Any]]]:
        result = transaction.run(query, parameters=dict(parameters))
        return list(result.keys()), [_serialise(record.data()) for record in result]

    def execute(self, intent: str, metric: str, parameters: Mapping[str, Any]) -> dict[str, Any]:
        """Execute one approved template through a managed read transaction."""

        # Reject invalid, unknown, and pending requests before creating a driver.
        template, prepared = self._registry.prepare(
            intent, metric, parameters, allow_development=self._allow_development
        )
        try:
            with self._get_driver().session(
                database=self.config.database, default_access_mode=READ_ACCESS
            ) as session:
                actual_columns, rows = session.execute_read(self._read_table, template.query, prepared)
        except AuthError as error:
            raise Neo4jAuthenticationError("Neo4j authentication failed") from error
        except (ServiceUnavailable, OSError) as error:
            raise Neo4jConnectionError("Neo4j connection failed during read execution") from error
        except Neo4jError as error:
            raise Neo4jQueryExecutionError("Approved Neo4j read query failed") from error
        except Neo4jClientError:
            raise
        except Exception as error:
            raise Neo4jQueryExecutionError("Approved Neo4j read query failed") from error
        return {
            "intent": intent,
            "metric": metric,
            "template_name": template.name,
            "columns": list(template.result_columns),
            "actual_columns": actual_columns,
            "rows": rows,
            "row_count": len(rows),
            "execution_status": "success",
            "policy_status": template.approval_status.value,
        }

    def fetch_supporting_graph(self, parameters: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Return bounded, real one/two-hop evidence for already-resolved IDs only."""

        allowed = {"driver_id", "driver_a_id", "driver_b_id", "constructor_id", "circuit_id", "race_id"}
        if set(parameters) - allowed:
            raise ValueError("Trace parameters must be canonical graph identifiers")
        trace_parameters = {key: parameters.get(key) for key in allowed}
        query = """
        MATCH (seed)
        WHERE ($driver_id IS NOT NULL AND seed:Driver AND seed.driverId=$driver_id)
           OR ($driver_a_id IS NOT NULL AND seed:Driver AND seed.driverId=$driver_a_id)
           OR ($driver_b_id IS NOT NULL AND seed:Driver AND seed.driverId=$driver_b_id)
           OR ($constructor_id IS NOT NULL AND seed:Constructor AND seed.constructorId=$constructor_id)
           OR ($circuit_id IS NOT NULL AND seed:Circuit AND seed.circuitId=$circuit_id)
           OR ($race_id IS NOT NULL AND seed:Race AND seed.raceId=$race_id)
        OPTIONAL MATCH (seed)-[first_rel]-(middle)
        OPTIONAL MATCH (middle)-[second_rel]-(target)
        RETURN labels(seed) AS seed_labels, properties(seed) AS seed_properties,
               type(first_rel) AS first_type, labels(middle) AS middle_labels, properties(middle) AS middle_properties,
               type(second_rel) AS second_type, labels(target) AS target_labels, properties(target) AS target_properties
        LIMIT 100
        """
        try:
            with self._get_driver().session(
                database=self.config.database, default_access_mode=READ_ACCESS
            ) as session:
                return session.execute_read(self._read_rows, query, trace_parameters)
        except AuthError as error:
            raise Neo4jAuthenticationError("Neo4j authentication failed") from error
        except (ServiceUnavailable, OSError) as error:
            raise Neo4jConnectionError("Neo4j connection failed during trace retrieval") from error
        except Neo4jError as error:
            raise Neo4jQueryExecutionError("Neo4j graph trace retrieval failed") from error

    def fetch_prediction_context(
        self,
        *,
        driver_id: int,
        constructor_id: int,
        circuit_id: int,
        before_date: str,
    ) -> dict[str, Any]:
        """Fetch bounded, pre-race-only graph evidence for a prediction.

        This fixed query is deliberately separate from template execution and
        model inputs. It accepts canonical IDs and a validated ISO date only;
        callers cannot provide Cypher or arbitrary property names.
        """

        for name, value in {
            "driver_id": driver_id,
            "constructor_id": constructor_id,
            "circuit_id": circuit_id,
        }.items():
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} must be a positive canonical identifier")
        try:
            date.fromisoformat(before_date)
        except (TypeError, ValueError) as error:
            raise ValueError("before_date must be an ISO calendar date") from error
        parameters = {
            "driver_id": driver_id,
            "constructor_id": constructor_id,
            "circuit_id": circuit_id,
            "before_date": before_date,
        }
        query = """
        MATCH (driver:Driver {driverId: $driver_id})
        OPTIONAL MATCH (constructor:Constructor {constructorId: $constructor_id})
        OPTIONAL MATCH (circuit:Circuit {circuitId: $circuit_id})
        CALL (driver) {
            OPTIONAL MATCH (driver_result:Result)-[:BY_DRIVER]->(driver)
            OPTIONAL MATCH (driver_result)-[:FOR_RACE]->(driver_race:Race)
            WHERE driver_race.date < date($before_date)
            WITH driver_result, driver_race
            ORDER BY driver_race.date DESC, driver_race.round DESC, driver_race.raceId DESC
            RETURN collect(CASE WHEN driver_race IS NULL THEN NULL ELSE {
                race_id: driver_race.raceId, race_name: driver_race.name, race_date: driver_race.date,
                result_id: driver_result.resultId, position_order: driver_result.positionOrder,
                points: driver_result.points, grid: driver_result.grid
            } END)[0..5] AS driver_history
        }
        CALL (constructor) {
            OPTIONAL MATCH (constructor_result:Result)-[:FOR_CONSTRUCTOR]->(constructor)
            OPTIONAL MATCH (constructor_result)-[:FOR_RACE]->(constructor_race:Race)
            WHERE constructor_race.date < date($before_date)
            WITH constructor_result, constructor_race
            ORDER BY constructor_race.date DESC, constructor_race.round DESC, constructor_race.raceId DESC
            RETURN collect(CASE WHEN constructor_race IS NULL THEN NULL ELSE {
                race_id: constructor_race.raceId, race_name: constructor_race.name, race_date: constructor_race.date,
                result_id: constructor_result.resultId, position_order: constructor_result.positionOrder,
                points: constructor_result.points
            } END)[0..10] AS constructor_history
        }
        CALL (driver, circuit) {
            OPTIONAL MATCH (circuit_result:Result)-[:BY_DRIVER]->(driver)
            OPTIONAL MATCH (circuit_result)-[:FOR_RACE]->(circuit_race:Race)-[:AT_CIRCUIT]->(circuit)
            WHERE circuit_race.date < date($before_date)
            WITH circuit_result, circuit_race
            ORDER BY circuit_race.date DESC, circuit_race.round DESC, circuit_race.raceId DESC
            RETURN collect(CASE WHEN circuit_race IS NULL THEN NULL ELSE {
                race_id: circuit_race.raceId, race_name: circuit_race.name, race_date: circuit_race.date,
                result_id: circuit_result.resultId, position_order: circuit_result.positionOrder,
                points: circuit_result.points
            } END)[0..5] AS driver_circuit_history
        }
        RETURN properties(driver) AS driver, properties(constructor) AS constructor,
               properties(circuit) AS circuit, driver_history, constructor_history, driver_circuit_history
        """
        try:
            with self._get_driver().session(
                database=self.config.database, default_access_mode=READ_ACCESS
            ) as session:
                rows = session.execute_read(self._read_rows, query, parameters)
        except AuthError as error:
            raise Neo4jAuthenticationError("Neo4j authentication failed") from error
        except (ServiceUnavailable, OSError) as error:
            raise Neo4jConnectionError("Neo4j connection failed during prediction context retrieval") from error
        except Neo4jError as error:
            raise Neo4jQueryExecutionError("Neo4j prediction context query failed") from error
        return {
            "execution_status": "success",
            "query_name": "prediction_historical_context",
            "parameters": parameters,
            "rows": rows,
            "row_count": len(rows),
            "trace": {"cypher": query, "parameters": parameters},
        }

    def fetch_fact_evidence(self, kind: str, facts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Read real nodes and directed edges for up to 40 specific result rows."""
        if not facts or len(facts) > 40 or kind not in _EVIDENCE_QUERIES:
            raise ValueError("Expected a known evidence kind and 1 to 40 facts")
        query = _EVIDENCE_PREFIX + _EVIDENCE_QUERIES[kind] + _EVIDENCE_SUFFIX
        try:
            with self._get_driver().session(
                database=self.config.database, default_access_mode=READ_ACCESS
            ) as session:
                return session.execute_read(self._read_rows, query, {"facts": facts})
        except (AuthError, ServiceUnavailable, OSError) as error:
            raise Neo4jConnectionError("Prediction or retrieval graph evidence is unavailable") from error
        except Neo4jError as error:
            raise Neo4jQueryExecutionError("Graph evidence query failed") from error

    def close(self) -> None:
        if self._driver is not None:
            try:
                self._driver.close()
            finally:
                self._driver = None

    def __enter__(self) -> "Neo4jReadOnlyClient":
        return self

    def __exit__(self, exc_type: object, exc: object, traceback: object) -> None:
        self.close()

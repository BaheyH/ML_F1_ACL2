"""Static, read-only Cypher template registry for the Milestone 2 graph.

Only this module maps Member 1's ``(intent, metric)`` pair to Cypher.  A
template has no driver dependency and never receives user text while being
constructed.  Pending templates document unresolved team decisions and are
blocked when a caller requests an execution-ready template.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Iterable, Mapping


class ApprovalStatus(str, Enum):
    APPROVED = "approved"
    PENDING_TEAM_APPROVAL = "pending_team_approval"


class UnknownIntentError(LookupError):
    pass


class UnknownMetricError(LookupError):
    pass


class MissingRequiredParametersError(ValueError):
    def __init__(self, template_name: str, missing: tuple[str, ...]) -> None:
        self.template_name, self.missing = template_name, missing
        super().__init__(f"{template_name} is missing: {', '.join(missing)}")


class UnexpectedParametersError(ValueError):
    """Raised when a caller passes slots a template does not declare."""

    def __init__(self, template_name: str, unexpected: tuple[str, ...]) -> None:
        self.template_name, self.unexpected = template_name, unexpected
        super().__init__(f"{template_name} has unexpected parameters: {', '.join(unexpected)}")


class InvalidParameterTypeError(TypeError):
    """Raised rather than coercing a non-integer graph identifier or year."""


class InvalidParameterValueError(ValueError):
    """Raised for invalid integer identifiers, years, or inverted year ranges."""


class PendingApprovalError(RuntimeError):
    pass


@dataclass(frozen=True)
class CypherTemplate:
    name: str
    intent: str
    metric: str
    query: str
    required_parameters: tuple[str, ...]
    optional_parameters: tuple[str, ...]
    result_columns: tuple[str, ...]
    description: str
    aggregation: str
    approval_status: ApprovalStatus
    approval_note: str = ""
    parameter_types: tuple[tuple[str, type], ...] = ()
    development_enabled: bool = False

    @property
    def is_executable(self) -> bool:
        """Approved templates and explicitly policy-labelled dev templates may run."""

        return self.approval_status is ApprovalStatus.APPROVED or self.development_enabled

    def missing_parameters(self, values: Mapping[str, Any]) -> tuple[str, ...]:
        return tuple(
            key for key in self.required_parameters
            if key not in values or values[key] is None
            or (isinstance(values[key], str) and not values[key].strip())
        )

    def prepare_parameters(self, values: Mapping[str, Any]) -> dict[str, Any]:
        allowed = set(self.required_parameters + self.optional_parameters)
        unexpected = tuple(sorted(set(values) - allowed))
        if unexpected:
            raise UnexpectedParametersError(self.name, unexpected)
        missing = self.missing_parameters(values)
        if missing:
            raise MissingRequiredParametersError(self.name, missing)
        prepared = dict(values)
        for key in self.optional_parameters:
            prepared.setdefault(key, None)
        expected_types = dict(self.parameter_types)
        for key, value in prepared.items():
            if value is None:
                continue
            expected = expected_types[key]
            if type(value) is not expected:
                raise InvalidParameterTypeError(
                    f"{self.name} parameter {key!r} must be {expected.__name__}, "
                    f"not {type(value).__name__}"
                )
            if key.endswith("_id") and value <= 0:
                raise InvalidParameterValueError(
                    f"{self.name} parameter {key!r} must be a positive integer"
                )
            if key in {"year", "start_year", "end_year"} and not 1900 <= value <= 2100:
                raise InvalidParameterValueError(
                    f"{self.name} parameter {key!r} must be a four-digit year"
                )
        if (
            prepared.get("start_year") is not None
            and prepared.get("end_year") is not None
            and prepared["start_year"] > prepared["end_year"]
        ):
            raise InvalidParameterValueError(
                f"{self.name} start_year must not be after end_year"
            )
        return prepared


class TemplateRegistry:
    def __init__(self, templates: Iterable[CypherTemplate]) -> None:
        self._templates = tuple(templates)
        names = [item.name for item in self._templates]
        pairs = [(item.intent, item.metric) for item in self._templates]
        if len(names) != len(set(names)) or len(pairs) != len(set(pairs)):
            raise ValueError("Template names and intent/metric pairs must be unique")
        self._by_pair = {(item.intent, item.metric): item for item in self._templates}
        self._intents = {item.intent for item in self._templates}

    def list_templates(self, status: ApprovalStatus | None = None) -> tuple[CypherTemplate, ...]:
        return self._templates if status is None else tuple(
            item for item in self._templates if item.approval_status is status
        )

    def get(self, intent: str, metric: str, *, require_approved: bool = False, allow_development: bool = False) -> CypherTemplate:
        if intent not in self._intents:
            raise UnknownIntentError(f"Unknown graph-retrieval intent: {intent!r}")
        if (intent, metric) not in self._by_pair:
            raise UnknownMetricError(f"Unknown metric {metric!r} for {intent!r}")
        item = self._by_pair[(intent, metric)]
        if require_approved and item.approval_status is not ApprovalStatus.APPROVED and not (
            allow_development and item.development_enabled
        ):
            raise PendingApprovalError(f"{item.name} awaits team approval: {item.approval_note}")
        return item

    def prepare(self, intent: str, metric: str, values: Mapping[str, Any], *, require_approved: bool = True, allow_development: bool = False) -> tuple[CypherTemplate, dict[str, Any]]:
        item = self.get(intent, metric, require_approved=require_approved, allow_development=allow_development)
        return item, item.prepare_parameters(values)


def _t(name: str, intent: str, metric: str, query: str, required: tuple[str, ...], optional: tuple[str, ...], columns: tuple[str, ...], description: str, aggregation: str, status: ApprovalStatus, note: str = "") -> CypherTemplate:
    parameter_types = tuple((key, int) for key in required + optional)
    return CypherTemplate(name, intent, metric, query.strip(), required, optional, columns, description, aggregation, status, note, parameter_types, status is ApprovalStatus.PENDING_TEAM_APPROVAL)


PENDING_CANONICAL = "Development policy: deterministic MS1-style canonical driver-race selection; requires team confirmation."
PENDING_AVERAGE = "Average-finish eligibility and duplicate-result selection require team approval."
PENDING_RELIABILITY = "M2 classified-finish rule is known; user-facing entry threshold requires team approval."
PENDING_CONSTRUCTOR = "Development uses one canonical Result per race/driver/constructor. Shared-car credits require team confirmation."
PENDING_H2H = "Development compares shared events; an explicit constructor restricts both drivers. Team confirmation required."
PENDING_GRID = "Grid-zero and duplicate Result handling require team approval."
PENDING_PIT = "Average-stop denominator requires team approval."
PENDING_CHANGES = "M2 primary-constructor tie-break requires team approval."

# The following bases are static code, not user-provided Cypher.  They encode
# the Step 4 candidate (the M1 ordering) and are therefore always pending.
DRIVER_SEASON = """
MATCH (r:Result)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id})
MATCH (r)-[:FOR_RACE]->(ra:Race)-[:IN_SEASON]->(:Season {year: $year})
WITH r,d,ra,CASE WHEN r.grid > 0 THEN 1 ELSE 0 END AS started
ORDER BY ra.raceId,d.driverId,started DESC,r.positionOrder ASC,r.resultId ASC
WITH d,ra,collect(r)[0] AS result
"""
DRIVER_CIRCUIT = """
MATCH (r:Result)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id})
MATCH (r)-[:FOR_RACE]->(ra:Race)-[:AT_CIRCUIT]->(ci:Circuit {circuitId: $circuit_id})
MATCH (ra)-[:IN_SEASON]->(s:Season)
WHERE ($year IS NULL OR s.year=$year) AND ($start_year IS NULL OR s.year >= $start_year)
  AND ($end_year IS NULL OR s.year <= $end_year)
WITH r,d,ra,ci,CASE WHEN r.grid > 0 THEN 1 ELSE 0 END AS started
ORDER BY ra.raceId,d.driverId,started DESC,r.positionOrder ASC,r.resultId ASC
WITH d,ci,ra,collect(r)[0] AS result
"""
RACE_RESULTS = """
MATCH (r:Result)-[:FOR_RACE]->(ra:Race {raceId: $race_id})
MATCH (r)-[:BY_DRIVER]->(d:Driver)
MATCH (r)-[:FOR_CONSTRUCTOR]->(c:Constructor)
MATCH (r)-[:HAS_STATUS]->(st:Status)
WITH r,ra,d,c,st,CASE WHEN r.grid > 0 THEN 1 ELSE 0 END AS started
ORDER BY d.driverId,started DESC,r.positionOrder ASC,r.resultId ASC
WITH ra,d,collect({r:r,c:c,st:st})[0] AS picked
"""
CONSTRUCTOR = """
MATCH (r:Result)-[:FOR_CONSTRUCTOR]->(c:Constructor {constructorId: $constructor_id})
MATCH (r)-[:FOR_RACE]->(ra:Race)-[:IN_SEASON]->(s:Season)
MATCH (r)-[:BY_DRIVER]->(d:Driver)
WHERE ($year IS NULL OR s.year=$year) AND ($start_year IS NULL OR s.year >= $start_year)
  AND ($end_year IS NULL OR s.year <= $end_year)
WITH c,ra,d,r,CASE WHEN r.grid > 0 THEN 1 ELSE 0 END AS started
ORDER BY ra.raceId,d.driverId,started DESC,r.positionOrder ASC,r.resultId ASC
WITH c,ra,d,collect(r)[0] AS result
"""
GRID_RESULTS = """
MATCH (r:Result)-[:FOR_RACE]->(ra:Race {raceId: $race_id})
MATCH (r)-[:BY_DRIVER]->(d:Driver)
WITH r,ra,d,CASE WHEN r.grid > 0 THEN 1 ELSE 0 END AS started
ORDER BY d.driverId,started DESC,r.positionOrder ASC,r.resultId ASC
WITH ra,d,collect(r)[0] AS r
MATCH (r)-[:HAS_STATUS]->(st:Status)
"""

TEMPLATES = (
    # Driver season performance (4): all await canonical shared-drive approval.
    _t("driver_season_points", "driver_season_performance", "points", """
MATCH (r:Result)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id})
MATCH (r)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(:Season {year: $year})
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,$year AS season_year,
       sum(r.points) AS total_points,count(r) AS race_entries
""", ("driver_id", "year"), (), ("driver_id", "driver_name", "season_year", "total_points", "race_entries"), "Driver points in one season.", "Sum stored Result points without relationship multiplication, preserving shared-drive Result rows.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("driver_season_wins", "driver_season_performance", "wins", DRIVER_SEASON + """
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,$year AS season_year,
       count(CASE WHEN result.position=1 THEN 1 END) AS wins,count(result) AS race_entries
""", ("driver_id", "year"), (), ("driver_id", "driver_name", "season_year", "wins", "race_entries"), "Driver wins in one season.", "Canonical rows then count position one.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("driver_season_podiums", "driver_season_performance", "podiums", DRIVER_SEASON + """
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,$year AS season_year,
       count(CASE WHEN result.positionOrder<=3 THEN 1 END) AS podiums,count(result) AS race_entries
""", ("driver_id", "year"), (), ("driver_id", "driver_name", "season_year", "podiums", "race_entries"), "Driver podiums in one season.", "Canonical rows then count top-three order.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("driver_season_average_finish", "driver_season_performance", "average_finish", DRIVER_SEASON + """
MATCH (result)-[:HAS_STATUS]->(st:Status)
WHERE st.status='Finished' OR st.status STARTS WITH '+'
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,$year AS season_year,
       avg(toFloat(result.positionOrder)) AS average_finish,count(result) AS eligible_starts
""", ("driver_id", "year"), (), ("driver_id", "driver_name", "season_year", "average_finish", "eligible_starts"), "Average driver finish in one season.", "Candidate M2 status filter and canonical rows.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_AVERAGE),

    # Driver circuit performance (4): all await canonical shared-drive approval.
    _t("driver_circuit_wins", "driver_circuit_performance", "wins", DRIVER_CIRCUIT + """
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,ci.circuitId AS circuit_id,
       ci.circuit_name AS circuit_name,count(CASE WHEN result.position=1 THEN 1 END) AS wins,
       count(result) AS race_entries
""", ("driver_id", "circuit_id"), ("year", "start_year", "end_year"), ("driver_id", "driver_name", "circuit_id", "circuit_name", "wins", "race_entries"), "Driver circuit wins.", "Canonical rows then count position one.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("driver_circuit_podiums", "driver_circuit_performance", "podiums", DRIVER_CIRCUIT + """
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,ci.circuitId AS circuit_id,
       ci.circuit_name AS circuit_name,count(CASE WHEN result.positionOrder<=3 THEN 1 END) AS podiums,
       count(result) AS race_entries
""", ("driver_id", "circuit_id"), ("year", "start_year", "end_year"), ("driver_id", "driver_name", "circuit_id", "circuit_name", "podiums", "race_entries"), "Driver circuit podiums.", "Canonical rows then count top-three order.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("driver_circuit_average_finish", "driver_circuit_performance", "average_finish", DRIVER_CIRCUIT + """
MATCH (result)-[:HAS_STATUS]->(st:Status)
WHERE st.status='Finished' OR st.status STARTS WITH '+'
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,ci.circuitId AS circuit_id,
       ci.circuit_name AS circuit_name,avg(toFloat(result.positionOrder)) AS average_finish,
       count(result) AS eligible_starts
""", ("driver_id", "circuit_id"), ("year", "start_year", "end_year"), ("driver_id", "driver_name", "circuit_id", "circuit_name", "average_finish", "eligible_starts"), "Driver circuit average finish.", "Candidate M2 status filter and canonical rows.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_AVERAGE),
    _t("driver_circuit_starts", "driver_circuit_performance", "starts", DRIVER_CIRCUIT + """
WHERE result.grid>0
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,ci.circuitId AS circuit_id,
       ci.circuit_name AS circuit_name,count(result) AS starts
""", ("driver_id", "circuit_id"), ("year", "start_year", "end_year"), ("driver_id", "driver_name", "circuit_id", "circuit_name", "starts"), "Driver circuit starts.", "Canonical positive-grid entries, including retirees.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),

    # Constructor performance (4): all Result rows are preserved by the loader.
    _t("constructor_points", "constructor_performance", "points", CONSTRUCTOR + """
RETURN c.constructorId AS constructor_id,c.constructor_name AS constructor_name,sum(result.points) AS total_points,
       count(result) AS entries
""", ("constructor_id",), ("year", "start_year", "end_year"), ("constructor_id", "constructor_name", "total_points", "entries"), "Constructor Grand Prix points candidate.", "Candidate sum of constructor Result points.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CONSTRUCTOR),
    _t("constructor_wins", "constructor_performance", "wins", CONSTRUCTOR + """
RETURN c.constructorId AS constructor_id,c.constructor_name AS constructor_name,
       count(CASE WHEN result.position=1 THEN 1 END) AS wins,count(result) AS entries
""", ("constructor_id",), ("year", "start_year", "end_year"), ("constructor_id", "constructor_name", "wins", "entries"), "Constructor wins candidate.", "Candidate conditional count over constructor Result entries.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CONSTRUCTOR),
    _t("constructor_podiums", "constructor_performance", "podiums", CONSTRUCTOR + """
RETURN c.constructorId AS constructor_id,c.constructor_name AS constructor_name,
       count(CASE WHEN result.positionOrder<=3 THEN 1 END) AS podiums,count(result) AS entries
""", ("constructor_id",), ("year", "start_year", "end_year"), ("constructor_id", "constructor_name", "podiums", "entries"), "Constructor podiums candidate.", "Candidate conditional count over constructor Result entries.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CONSTRUCTOR),
    _t("constructor_reliability", "constructor_performance", "reliability", CONSTRUCTOR + """
MATCH (result)-[:HAS_STATUS]->(st:Status)
WITH c,count(result) AS entries,count(CASE WHEN st.status='Finished' OR st.status STARTS WITH '+' THEN 1 END) AS classified
RETURN c.constructorId AS constructor_id,c.constructor_name AS constructor_name,entries,classified,
       CASE WHEN entries=0 THEN null ELSE toFloat(classified)/entries END AS reliability
LIMIT 1
""", ("constructor_id",), ("year", "start_year", "end_year"), ("constructor_id", "constructor_name", "entries", "classified", "reliability"), "M2 classified-finish reliability.", "Classified entries divided by Result entries.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_RELIABILITY),

    # Head-to-head (2): scope deliberately remains pending.
    _t("head_to_head_race_finishes", "head_to_head", "race_finishes", """
MATCH (a_result:Result)-[:BY_DRIVER]->(a:Driver {driverId: $driver_a_id})
MATCH (b_result:Result)-[:BY_DRIVER]->(b:Driver {driverId: $driver_b_id})
MATCH (a_result)-[:FOR_RACE]->(ra:Race)<-[:FOR_RACE]-(b_result)
MATCH (ra)-[:IN_SEASON]->(s:Season)
WHERE ($year IS NULL OR s.year=$year) AND ($start_year IS NULL OR s.year >= $start_year)
  AND ($end_year IS NULL OR s.year <= $end_year)
  AND ($constructor_id IS NULL OR EXISTS {
      MATCH (a_result)-[:FOR_CONSTRUCTOR]->(:Constructor {constructorId: $constructor_id})
      MATCH (b_result)-[:FOR_CONSTRUCTOR]->(:Constructor {constructorId: $constructor_id})
  })
WITH a,b,ra,a_result,b_result
ORDER BY (CASE WHEN a_result.grid>0 THEN 0 ELSE 1 END),a_result.positionOrder,a_result.resultId,
         (CASE WHEN b_result.grid>0 THEN 0 ELSE 1 END),b_result.positionOrder,b_result.resultId
WITH a,b,ra,collect([a_result,b_result])[0] AS pair
WITH a,b,ra,pair[0] AS a_result,pair[1] AS b_result
RETURN a.driverId AS driver_a_id,a.forename+' '+a.surname AS driver_a_name,
       b.driverId AS driver_b_id,b.forename+' '+b.surname AS driver_b_name,count(ra) AS shared_races,
       count(CASE WHEN a_result.positionOrder<b_result.positionOrder THEN 1 END) AS driver_a_ahead,
       count(CASE WHEN b_result.positionOrder<a_result.positionOrder THEN 1 END) AS driver_b_ahead,
       count(CASE WHEN a_result.positionOrder=b_result.positionOrder THEN 1 END) AS ties
""", ("driver_a_id", "driver_b_id"), ("constructor_id", "year", "start_year", "end_year"), ("driver_a_id", "driver_a_name", "driver_b_id", "driver_b_name", "shared_races", "driver_a_ahead", "driver_b_ahead", "ties"), "Shared-race finish comparison candidate.", "Pair Result rows and conditionally count positions.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_H2H),
    _t("head_to_head_qualifying", "head_to_head", "qualifying", """
MATCH (a_q:Qualifying)-[:BY_DRIVER]->(a:Driver {driverId: $driver_a_id})
MATCH (b_q:Qualifying)-[:BY_DRIVER]->(b:Driver {driverId: $driver_b_id})
MATCH (a_q)-[:FOR_RACE]->(ra:Race)<-[:FOR_RACE]-(b_q)
MATCH (ra)-[:IN_SEASON]->(s:Season)
WHERE ($year IS NULL OR s.year=$year) AND ($start_year IS NULL OR s.year >= $start_year)
  AND ($end_year IS NULL OR s.year <= $end_year)
  AND ($constructor_id IS NULL OR EXISTS {
      MATCH (a_q)-[:FOR_CONSTRUCTOR]->(:Constructor {constructorId: $constructor_id})
      MATCH (b_q)-[:FOR_CONSTRUCTOR]->(:Constructor {constructorId: $constructor_id})
  })
WITH a,b,ra,a_q,b_q ORDER BY a_q.position,a_q.qualifyId,b_q.position,b_q.qualifyId
WITH a,b,ra,collect([a_q,b_q])[0] AS pair
WITH a,b,ra,pair[0] AS a_q,pair[1] AS b_q
RETURN a.driverId AS driver_a_id,a.forename+' '+a.surname AS driver_a_name,
       b.driverId AS driver_b_id,b.forename+' '+b.surname AS driver_b_name,count(ra) AS shared_qualifying_sessions,
       count(CASE WHEN a_q.position<b_q.position THEN 1 END) AS driver_a_ahead,
       count(CASE WHEN b_q.position<a_q.position THEN 1 END) AS driver_b_ahead,
       count(CASE WHEN a_q.position=b_q.position THEN 1 END) AS ties
""", ("driver_a_id", "driver_b_id"), ("constructor_id", "year", "start_year", "end_year"), ("driver_a_id", "driver_a_name", "driver_b_id", "driver_b_name", "shared_qualifying_sessions", "driver_a_ahead", "driver_b_ahead", "ties"), "Shared-session qualifying comparison candidate.", "Pair Qualifying rows and conditionally count positions.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_H2H),

    # Race result templates (4) share pending canonical candidate.
    _t("race_winner", "race_results", "winner", RACE_RESULTS + """
WHERE picked.r.position=1
RETURN ra.raceId AS race_id,ra.name AS race_name,ra.date AS race_date,picked.r.positionOrder AS position_order,
       d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,picked.c.constructor_name AS constructor_name,
       picked.r.points AS points,picked.st.status AS status
ORDER BY driver_id ASC LIMIT 1
""", ("race_id",), (), ("race_id", "race_name", "race_date", "position_order", "driver_id", "driver_name", "constructor_name", "points", "status"), "Race winner candidate.", "Canonical rows, first place, deterministic limit.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("race_podium", "race_results", "podium", RACE_RESULTS + """
WHERE picked.r.positionOrder<=3
RETURN ra.raceId AS race_id,ra.name AS race_name,ra.date AS race_date,picked.r.positionOrder AS position_order,
       d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,picked.c.constructor_name AS constructor_name,
       picked.r.points AS points,picked.st.status AS status
ORDER BY position_order ASC,driver_id ASC LIMIT 3
""", ("race_id",), (), ("race_id", "race_name", "race_date", "position_order", "driver_id", "driver_name", "constructor_name", "points", "status"), "Race podium candidate.", "Canonical rows, top three, deterministic limit.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("race_top_10", "race_results", "top_10", RACE_RESULTS + """
WHERE picked.r.positionOrder<=10
RETURN ra.raceId AS race_id,ra.name AS race_name,ra.date AS race_date,picked.r.positionOrder AS position_order,
       d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,picked.c.constructor_name AS constructor_name,
       picked.r.points AS points,picked.st.status AS status
ORDER BY position_order ASC,driver_id ASC LIMIT 10
""", ("race_id",), (), ("race_id", "race_name", "race_date", "position_order", "driver_id", "driver_name", "constructor_name", "points", "status"), "Race top ten candidate.", "Canonical rows, top ten, deterministic limit.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("race_classification", "race_results", "classification", RACE_RESULTS + """
RETURN ra.raceId AS race_id,ra.name AS race_name,ra.date AS race_date,picked.r.position AS position,
       picked.r.positionOrder AS position_order,picked.r.grid AS grid,d.driverId AS driver_id,
       d.forename+' '+d.surname AS driver_name,picked.c.constructor_name AS constructor_name,
       picked.r.points AS points,picked.st.status AS status
ORDER BY position_order ASC,driver_id ASC LIMIT 40
""", ("race_id",), (), ("race_id", "race_name", "race_date", "position", "position_order", "grid", "driver_id", "driver_name", "constructor_name", "points", "status"), "Bounded race classification candidate.", "Canonical rows ordered by finishing order; limit 40.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),

    # Circuit facts (4), all direct or DISTINCT Race calculations.
    _t("circuit_location", "circuit_facts", "location", """
MATCH (ci:Circuit {circuitId: $circuit_id})
RETURN ci.circuitId AS circuit_id,ci.circuit_name AS circuit_name,ci.circuit_loc AS location,ci.circuit_country AS country
LIMIT 1
""", ("circuit_id",), (), ("circuit_id", "circuit_name", "location", "country"), "Stored circuit location.", "Direct property projection.", ApprovalStatus.APPROVED),
    _t("circuit_altitude", "circuit_facts", "altitude", """
MATCH (ci:Circuit {circuitId: $circuit_id})
RETURN ci.circuitId AS circuit_id,ci.circuit_name AS circuit_name,ci.alt AS altitude_metres
LIMIT 1
""", ("circuit_id",), (), ("circuit_id", "circuit_name", "altitude_metres"), "Stored circuit altitude.", "Direct property projection.", ApprovalStatus.APPROVED),
    _t("circuit_race_count", "circuit_facts", "race_count", """
MATCH (ra:Race)-[:AT_CIRCUIT]->(ci:Circuit {circuitId: $circuit_id})
MATCH (ra)-[:IN_SEASON]->(s:Season)
WHERE ($year IS NULL OR s.year=$year) AND ($start_year IS NULL OR s.year >= $start_year)
  AND ($end_year IS NULL OR s.year <= $end_year)
RETURN ci.circuitId AS circuit_id,ci.circuit_name AS circuit_name,count(DISTINCT ra) AS race_count
""", ("circuit_id",), ("year", "start_year", "end_year"), ("circuit_id", "circuit_name", "race_count"), "Races hosted at a circuit.", "Distinct Race count.", ApprovalStatus.APPROVED),
    _t("circuit_country", "circuit_facts", "country", """
MATCH (ci:Circuit {circuitId: $circuit_id})
RETURN ci.circuitId AS circuit_id,ci.circuit_name AS circuit_name,ci.circuit_country AS country
LIMIT 1
""", ("circuit_id",), (), ("circuit_id", "circuit_name", "country"), "Stored circuit country.", "Direct property projection.", ApprovalStatus.APPROVED),

    # Qualifying (4), Qualifying is unique by qualifyId.
    _t("qualifying_pole", "qualifying_performance", "pole", """
MATCH (q:Qualifying)-[:FOR_RACE]->(ra:Race {raceId: $race_id})
MATCH (q)-[:BY_DRIVER]->(d:Driver) MATCH (q)-[:FOR_CONSTRUCTOR]->(c:Constructor)
WHERE q.position=1
RETURN ra.raceId AS race_id,ra.name AS race_name,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,
       c.constructor_name AS constructor_name,q.position AS qualifying_position,q.q1 AS q1,q.q2 AS q2,q.q3 AS q3
ORDER BY driver_id ASC LIMIT 1
""", ("race_id",), (), ("race_id", "race_name", "driver_id", "driver_name", "constructor_name", "qualifying_position", "q1", "q2", "q3"), "Pole sitter.", "Position-one filter; limit one.", ApprovalStatus.APPROVED),
    _t("qualifying_positions", "qualifying_performance", "positions", """
MATCH (q:Qualifying)-[:FOR_RACE]->(ra:Race {raceId: $race_id})
MATCH (q)-[:BY_DRIVER]->(d:Driver) MATCH (q)-[:FOR_CONSTRUCTOR]->(c:Constructor)
RETURN ra.raceId AS race_id,ra.name AS race_name,q.position AS qualifying_position,d.driverId AS driver_id,
       d.forename+' '+d.surname AS driver_name,c.constructor_name AS constructor_name
ORDER BY qualifying_position ASC,driver_id ASC LIMIT 40
""", ("race_id",), (), ("race_id", "race_name", "qualifying_position", "driver_id", "driver_name", "constructor_name"), "Qualifying classification.", "Ordered rows; limit 40.", ApprovalStatus.APPROVED),
    _t("qualifying_q3_appearances", "qualifying_performance", "q3_appearances", """
MATCH (q:Qualifying)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id})
MATCH (q)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(s:Season {year: $year})
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,s.year AS season_year,
       count(CASE WHEN q.q3 IS NOT NULL THEN 1 END) AS q3_appearances
""", ("driver_id", "year"), (), ("driver_id", "driver_name", "season_year", "q3_appearances"), "Q3 appearances.", "Existing driver-season qualifying rows produce zero when none reached Q3; no qualifying coverage returns no row.", ApprovalStatus.APPROVED),
    _t("qualifying_q_times", "qualifying_performance", "q_times", """
MATCH (q:Qualifying)-[:FOR_RACE]->(ra:Race {raceId: $race_id})
MATCH (q)-[:BY_DRIVER]->(d:Driver) MATCH (q)-[:FOR_CONSTRUCTOR]->(c:Constructor)
RETURN ra.raceId AS race_id,ra.name AS race_name,q.position AS qualifying_position,d.driverId AS driver_id,
       d.forename+' '+d.surname AS driver_name,c.constructor_name AS constructor_name,q.q1 AS q1,q.q2 AS q2,q.q3 AS q3
ORDER BY qualifying_position ASC,driver_id ASC LIMIT 40
""", ("race_id",), (), ("race_id", "race_name", "qualifying_position", "driver_id", "driver_name", "constructor_name", "q1", "q2", "q3"), "Stored qualifying times.", "Ordered rows; limit 40.", ApprovalStatus.APPROVED),

    # Grid (3), all pending.
    _t("grid_largest_gain", "grid_position_gains", "largest_gain", GRID_RESULTS + """
WHERE r.grid>0 AND (st.status='Finished' OR st.status STARTS WITH '+')
RETURN ra.raceId AS race_id,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,r.grid AS grid,r.positionOrder AS position_order,r.grid-r.positionOrder AS positions_change
ORDER BY positions_change DESC,position_order ASC,driver_id ASC LIMIT 1
""", ("race_id",), (), ("race_id", "driver_id", "driver_name", "grid", "position_order", "positions_change"), "Largest grid gain candidate.", "Candidate positive-grid calculation; limit one.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_GRID),
    _t("grid_driver_gain", "grid_position_gains", "driver_gain", GRID_RESULTS + """
WHERE d.driverId=$driver_id AND r.grid>0 AND (st.status='Finished' OR st.status STARTS WITH '+')
RETURN ra.raceId AS race_id,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,r.grid AS grid,r.positionOrder AS position_order,r.grid-r.positionOrder AS positions_change,st.status AS status
ORDER BY r.resultId ASC LIMIT 1
""", ("race_id", "driver_id"), (), ("race_id", "driver_id", "driver_name", "grid", "position_order", "positions_change", "status"), "Driver grid gain candidate.", "Candidate positive-grid calculation; limit one.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_GRID),
    _t("grid_largest_loss", "grid_position_gains", "largest_loss", GRID_RESULTS + """
WHERE r.grid>0 AND (st.status='Finished' OR st.status STARTS WITH '+')
RETURN ra.raceId AS race_id,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,r.grid AS grid,r.positionOrder AS position_order,r.grid-r.positionOrder AS positions_change
ORDER BY positions_change ASC,position_order DESC,driver_id ASC LIMIT 1
""", ("race_id",), (), ("race_id", "driver_id", "driver_name", "grid", "position_order", "positions_change"), "Largest grid loss candidate.", "Candidate positive-grid calculation; limit one.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_GRID),

    # Pit stops (4).
    _t("pit_fastest", "pit_stops_strategy", "fastest", """
MATCH (p:PitStop)-[:FOR_RACE]->(ra:Race {raceId: $race_id}) MATCH (p)-[:BY_DRIVER]->(d:Driver)
WHERE p.milliseconds IS NOT NULL AND p.milliseconds>0
WITH min(p.milliseconds) AS fastest,ra
MATCH (p:PitStop)-[:FOR_RACE]->(ra) MATCH (p)-[:BY_DRIVER]->(d:Driver)
WHERE p.milliseconds=fastest
RETURN ra.raceId AS race_id,ra.name AS race_name,p.eventId AS event_id,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,p.stop AS stop_number,p.lap AS lap,p.duration AS duration,p.milliseconds AS milliseconds
ORDER BY driver_id ASC,stop_number ASC,event_id ASC LIMIT 10
""", ("race_id",), (), ("race_id", "race_name", "event_id", "driver_id", "driver_name", "stop_number", "lap", "duration", "milliseconds"), "Fastest pit-stop events.", "Minimum positive milliseconds; tied rows ordered and limited.", ApprovalStatus.APPROVED),
    _t("pit_driver_count", "pit_stops_strategy", "driver_count", """
MATCH (ra:Race {raceId: $race_id}) MATCH (d:Driver {driverId: $driver_id})
MATCH (r:Result)-[:FOR_RACE]->(ra) MATCH (r)-[:BY_DRIVER]->(d)
WHERE EXISTS { MATCH (:PitStop)-[:FOR_RACE]->(ra) }
WITH DISTINCT ra,d
OPTIONAL MATCH (p:PitStop)-[:FOR_RACE]->(ra)
WHERE EXISTS { MATCH (p)-[:BY_DRIVER]->(d) }
RETURN ra.raceId AS race_id,ra.name AS race_name,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,count(DISTINCT p) AS pit_stop_count
""", ("race_id", "driver_id"), (), ("race_id", "race_name", "driver_id", "driver_name", "pit_stop_count"), "Driver pit-stop count.", "Result-backed driver race row with optional PitStop count; zero is explicit.", ApprovalStatus.APPROVED),
    _t("pit_average_count", "pit_stops_strategy", "average_count", """
MATCH (r:Result)-[:FOR_RACE]->(ra:Race {raceId: $race_id}) MATCH (r)-[:BY_DRIVER]->(d:Driver)
WHERE r.grid>0 AND EXISTS { MATCH (:PitStop)-[:FOR_RACE]->(ra) }
WITH DISTINCT ra,d
OPTIONAL MATCH (p:PitStop)-[:FOR_RACE]->(ra)
WHERE EXISTS { MATCH (p)-[:BY_DRIVER]->(d) }
WITH ra,d,count(DISTINCT p) AS stop_count
WITH ra,collect(stop_count) AS per_driver_stop_counts
UNWIND per_driver_stop_counts AS stop_count
RETURN ra.raceId AS race_id,ra.name AS race_name,count(*) AS eligible_drivers,
       count(CASE WHEN stop_count>0 THEN 1 END) AS drivers_with_stops,
       avg(toFloat(stop_count)) AS average_pit_stop_count
""", ("race_id",), (), ("race_id", "race_name", "eligible_drivers", "drivers_with_stops", "average_pit_stop_count"), "Average pit-stop count candidate, explicitly including zero-stop drivers.", "Distinct eligible race-driver pairs; distinct PitStop nodes per driver; average the per-driver counts.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_PIT),
    _t("pit_driver_stops", "pit_stops_strategy", "driver_stops", """
MATCH (p:PitStop)-[:FOR_RACE]->(ra:Race {raceId: $race_id}) MATCH (p)-[:BY_DRIVER]->(d:Driver {driverId: $driver_id})
RETURN ra.raceId AS race_id,ra.name AS race_name,d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,p.eventId AS event_id,p.stop AS stop_number,p.lap AS lap,p.duration AS duration,p.milliseconds AS milliseconds
ORDER BY stop_number ASC,event_id ASC LIMIT 20
""", ("race_id", "driver_id"), (), ("race_id", "race_name", "driver_id", "driver_name", "event_id", "stop_number", "lap", "duration", "milliseconds"), "Driver pit-stop detail.", "Ordered PitStop rows; limit 20.", ApprovalStatus.APPROVED),

    # Season/history (4).
    _t("season_driver_count", "season_and_history", "driver_count", """
MATCH (r:Result)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(s:Season {year: $year}) MATCH (r)-[:BY_DRIVER]->(d:Driver)
RETURN s.year AS season_year,count(DISTINCT d) AS driver_count
""", ("year",), (), ("season_year", "driver_count"), "Season driver count.", "Distinct Driver count.", ApprovalStatus.APPROVED),
    _t("season_team_count", "season_and_history", "team_count", """
MATCH (r:Result)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(s:Season {year: $year}) MATCH (r)-[:FOR_CONSTRUCTOR]->(c:Constructor)
RETURN s.year AS season_year,count(DISTINCT c) AS team_count
""", ("year",), (), ("season_year", "team_count"), "Season constructor count.", "Distinct Constructor count.", ApprovalStatus.APPROVED),
    _t("season_points_leader", "season_and_history", "points_leader", """
MATCH (r:Result)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(s:Season {year: $year}) MATCH (r)-[:BY_DRIVER]->(d:Driver)
WITH s,d,sum(r.points) AS total_points ORDER BY total_points DESC,d.driverId ASC
WITH s,collect({driver:d,points:total_points}) AS ranked
WITH s,ranked[0].points AS leading_points,ranked UNWIND ranked AS candidate
WITH s,leading_points,candidate WHERE candidate.points=leading_points
RETURN s.year AS season_year,candidate.driver.driverId AS driver_id,candidate.driver.forename+' '+candidate.driver.surname AS driver_name,leading_points AS total_points
ORDER BY driver_id ASC LIMIT 100
""", ("year",), (), ("season_year", "driver_id", "driver_name", "total_points"), "Season points leader candidate.", "Sum points and return up to 100 tied leaders.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CANONICAL),
    _t("season_team_changes", "season_and_history", "team_changes", """
MATCH (r:Result)-[:FOR_RACE]->(:Race)-[:IN_SEASON]->(s:Season) MATCH (r)-[:BY_DRIVER]->(d:Driver) MATCH (r)-[:FOR_CONSTRUCTOR]->(c:Constructor)
WHERE s.year IN [$year,$end_year]
WITH d,s.year AS season_year,c.constructorId AS constructor_id,count(r) AS entries ORDER BY entries DESC,constructor_id ASC
WITH d,season_year,collect(constructor_id)[0] AS primary_constructor_id
WITH d,collect({year:season_year,constructor_id:primary_constructor_id}) AS seasons WHERE size(seasons)=2
WITH d,[item IN seasons WHERE item.year=$year][0].constructor_id AS start_constructor_id,[item IN seasons WHERE item.year=$end_year][0].constructor_id AS end_constructor_id
WHERE start_constructor_id<>end_constructor_id
MATCH (start:Constructor {constructorId:start_constructor_id}) MATCH (finish:Constructor {constructorId:end_constructor_id})
RETURN d.driverId AS driver_id,d.forename+' '+d.surname AS driver_name,$year AS start_year,start.constructor_name AS start_constructor_name,$end_year AS end_year,finish.constructor_name AS end_constructor_name
ORDER BY driver_name ASC,driver_id ASC LIMIT 100
""", ("year", "end_year"), (), ("driver_id", "driver_name", "start_year", "start_constructor_name", "end_year", "end_constructor_name"), "M2-style team-change candidate.", "Most entries per driver-season; lowest ID tie-break.", ApprovalStatus.PENDING_TEAM_APPROVAL, PENDING_CHANGES),
)

REGISTRY = TemplateRegistry(TEMPLATES)


def get_template(intent: str, metric: str, *, require_approved: bool = False) -> CypherTemplate:
    """Return the named template for a Member 1 intent/metric pair."""
    return REGISTRY.get(intent, metric, require_approved=require_approved)

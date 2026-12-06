"""Mocked tests for the Member 2 read-only Neo4j client."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, patch

from neo4j.exceptions import AuthError, ServiceUnavailable

from milestone3.src.cypher_templates import (
    ApprovalStatus,
    InvalidParameterTypeError,
    PendingApprovalError,
    REGISTRY,
    TemplateRegistry,
    UnknownIntentError,
    UnknownMetricError,
)
from milestone3.src.neo4j_client import (
    Neo4jConfig,
    Neo4jAuthenticationError,
    Neo4jConfigurationError,
    Neo4jConnectionError,
    Neo4jQueryExecutionError,
    Neo4jReadOnlyClient,
)
from milestone3.src import neo4j_client


class _FakePath:
    def __init__(self, text: str = "", exists: bool = True) -> None:
        self.text, self.exists = text, exists

    def is_file(self) -> bool:
        return self.exists

    def read_text(self, **_: object) -> str:
        return self.text


class _Record:
    def __init__(self, value: dict[str, object]) -> None:
        self.value = value

    def data(self) -> dict[str, object]:
        return self.value


class _Result(list):
    def keys(self):
        return list(self[0].data()) if self else []


class Neo4jReadOnlyClientTests(TestCase):
    def test_default_configuration_reads_repository_root_env(self) -> None:
        fake = {"URI": "bolt://example", "USERNAME": "db-user", "PASSWORD": "test-only", "DATABASE": "neo4j"}
        with patch("milestone3.src.neo4j_client._read_env_file", return_value=fake) as read_env:
            config = Neo4jConfig.load(environ={})
        self.assertEqual(config.database, "neo4j")
        self.assertEqual(
            read_env.call_args.args[0],
            Path(neo4j_client.__file__).resolve().parents[2] / ".env",
        )

    def setUp(self) -> None:
        self.config = Neo4jConfig("neo4j+s://example", "neo4j", "secret", "neo4j")

    def _driver_with_rows(self, rows: list[dict[str, object]]) -> tuple[MagicMock, MagicMock]:
        driver, session, transaction = MagicMock(), MagicMock(), MagicMock()
        driver.session.return_value.__enter__.return_value = session
        session.execute_read.side_effect = lambda callback, query, parameters: callback(
            transaction, query, parameters
        )
        transaction.run.return_value = _Result(_Record(row) for row in rows)
        return driver, transaction

    def test_configuration_loads_m3_names_and_aliases_without_password_repr(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("URI=bolt+s://local\nUSERNAME=user\nPASSWORD=secret\nDATABASE=f1\n"),
            environ={},
        )
        self.assertEqual((config.uri, config.username, config.database), ("bolt+s://local", "user", "f1"))
        self.assertNotIn("secret", repr(config))
        alias_config = Neo4jConfig.load(
            env_path=_FakePath(),
            environ={"NEO4J_URI": "bolt://x", "NEO4J_USERNAME": "u", "NEO4J_PASSWORD": "p", "NEO4J_DATABASE": "d"},
        )
        self.assertEqual(alias_config.database, "d")

    def test_explicit_neo4j_uri_overrides_matching_env_file_uri(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("URI=bolt://old\nUSERNAME=file-user\nPASSWORD=file-password\nDATABASE=file-db\n"),
            environ={"NEO4J_URI": "bolt://process"},
        )
        self.assertEqual(config.uri, "bolt://process")
        self.assertEqual(config.username, "file-user")

    def test_windows_username_cannot_override_dotenv_database_username(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("URI=file-uri\nUSERNAME=database-user\nPASSWORD=file-password\nDATABASE=file-db\n"),
            environ={"USERNAME": "windows-login"},
        )
        self.assertEqual(config.username, "database-user")

    def test_explicit_neo4j_username_overrides_dotenv_username(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("URI=file-uri\nUSERNAME=file-user\nPASSWORD=file-password\nDATABASE=file-db\n"),
            environ={
                "NEO4J_USERNAME": "process-user",
            },
        )
        self.assertEqual((config.uri, config.username, config.database), ("file-uri", "process-user", "file-db"))

    def test_generic_process_values_do_not_override_existing_dotenv_configuration(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("URI=file-uri\nUSERNAME=file-user\nPASSWORD=file-password\nDATABASE=file-db\n"),
            environ={
                "URI": "process-uri",
                "USERNAME": "windows-login",
                "PASSWORD": "process-password",
                "DATABASE": "process-db",
            },
        )
        self.assertEqual((config.uri, config.username, config.database), ("file-uri", "file-user", "file-db"))
        self.assertNotIn("file-password", repr(config))

    def test_env_file_fallback_is_used_when_process_values_are_absent(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("NEO4J_URI=file-uri\nNEO4J_USERNAME=file-user\nNEO4J_PASSWORD=file-password\nNEO4J_DATABASE=file-db\n"),
            environ={},
        )
        self.assertEqual((config.uri, config.username, config.database), ("file-uri", "file-user", "file-db"))

    def test_safe_generic_process_fallback_never_uses_username(self) -> None:
        config = Neo4jConfig.load(
            env_path=_FakePath("USERNAME=file-user\n"),
            environ={"URI": "process-uri", "USERNAME": "windows-login", "PASSWORD": "process-password", "DATABASE": "process-db"},
        )
        self.assertEqual((config.uri, config.username, config.database), ("process-uri", "file-user", "process-db"))
        self.assertNotIn("process-password", repr(config))

    def test_missing_configuration_fails_clearly(self) -> None:
        with self.assertRaises(Neo4jConfigurationError) as caught:
            Neo4jConfig.load(env_path=_FakePath(exists=False), environ={})
        self.assertIn("missing required keys", str(caught.exception))
        self.assertNotIn("secret", str(caught.exception))

    def test_connectivity_is_lazy_and_uses_mocked_driver(self) -> None:
        driver, factory = MagicMock(), MagicMock()
        factory.return_value = driver
        client = Neo4jReadOnlyClient(self.config, driver_factory=factory)
        self.assertTrue(client.verify_connectivity())
        factory.assert_called_once_with("neo4j+s://example", auth=("neo4j", "secret"))
        driver.verify_connectivity.assert_called_once_with()
        client.close()
        driver.close.assert_called_once_with()

    def test_connection_failure_is_sanitised(self) -> None:
        client = Neo4jReadOnlyClient(
            self.config, driver_factory=MagicMock(side_effect=ServiceUnavailable("unavailable"))
        )
        with self.assertRaises(Neo4jConnectionError) as caught:
            client.verify_connectivity()
        self.assertNotIn("example", str(caught.exception))

    def test_authentication_failure_is_distinguished(self) -> None:
        driver = MagicMock()
        driver.verify_connectivity.side_effect = AuthError("denied")
        client = Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver))
        with self.assertRaises(Neo4jAuthenticationError):
            client.verify_connectivity()

    def test_approved_execution_is_parameterized_and_serializable(self) -> None:
        driver, transaction = self._driver_with_rows(
            [{"circuit_id": 1, "country": "Australia", "when": date(2024, 3, 2)}]
        )
        client = Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver))
        response = client.execute("circuit_facts", "country", {"circuit_id": 1})
        self.assertEqual(response["template_name"], "circuit_country")
        self.assertEqual(response["columns"], ["circuit_id", "circuit_name", "country"])
        self.assertEqual(response["actual_columns"], ["circuit_id", "country", "when"])
        self.assertEqual(response["rows"][0]["when"], "2024-03-02")
        self.assertEqual(response["row_count"], 1)
        self.assertEqual(response["execution_status"], "success")
        query, = transaction.run.call_args.args
        self.assertIn("$circuit_id", query)
        self.assertEqual(transaction.run.call_args.kwargs["parameters"], {"circuit_id": 1})
        client.close()

    def test_empty_result_is_successful(self) -> None:
        driver, _ = self._driver_with_rows([])
        client = Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver))
        response = client.execute("circuit_facts", "country", {"circuit_id": 1})
        self.assertEqual(response["rows"], [])
        self.assertEqual(response["row_count"], 0)

    def test_query_failure_is_not_converted_to_empty_rows(self) -> None:
        driver, _ = self._driver_with_rows([])
        session = driver.session.return_value.__enter__.return_value
        session.execute_read.side_effect = RuntimeError("bad query")
        client = Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver))
        with self.assertRaises(Neo4jQueryExecutionError):
            client.execute("circuit_facts", "country", {"circuit_id": 1})

    def test_prediction_context_is_fixed_parameterized_and_read_only(self) -> None:
        driver, transaction = self._driver_with_rows([{"driver": {"driverId": 1}, "driver_history": []}])
        client = Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver))
        response = client.fetch_prediction_context(
            driver_id=1, constructor_id=1, circuit_id=1, before_date="2020-03-15"
        )
        self.assertEqual(response["query_name"], "prediction_historical_context")
        self.assertEqual(response["parameters"]["before_date"], "2020-03-15")
        self.assertEqual(response["row_count"], 1)
        query, = transaction.run.call_args.args
        self.assertIn("$before_date", query)
        self.assertIn("date($before_date)", query)
        self.assertNotIn("CREATE", query.upper())
        self.assertEqual(transaction.run.call_args.kwargs["parameters"]["driver_id"], 1)

    def test_unknown_and_invalid_requests_open_no_driver(self) -> None:
        factory = MagicMock()
        client = Neo4jReadOnlyClient(self.config, driver_factory=factory)
        with self.assertRaises(UnknownIntentError):
            client.execute("unknown", "country", {"circuit_id": 1})
        with self.assertRaises(UnknownMetricError):
            client.execute("circuit_facts", "unknown", {"circuit_id": 1})
        with self.assertRaises(InvalidParameterTypeError):
            client.execute("circuit_facts", "country", {"circuit_id": "1"})
        pending = replace(
            REGISTRY.get("grid_position_gains", "largest_gain"),
            approval_status=ApprovalStatus.PENDING_TEAM_APPROVAL,
        )
        pending_client = Neo4jReadOnlyClient(
            self.config, registry=TemplateRegistry((pending,)), driver_factory=factory,
        )
        with self.assertRaises(PendingApprovalError):
            pending_client.execute("grid_position_gains", "largest_gain", {"race_id": 1})
        factory.assert_not_called()

    def test_context_manager_closes_created_driver(self) -> None:
        driver = MagicMock()
        with Neo4jReadOnlyClient(self.config, driver_factory=MagicMock(return_value=driver)) as client:
            client.verify_connectivity()
        driver.close.assert_called_once_with()


if __name__ == "__main__":
    import unittest

    unittest.main()

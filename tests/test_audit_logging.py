"""Check retrieval audit events, minimized fields, and fail-closed audit writes.

Synthetic HTTP requests are paired with direct assertions on PostgreSQL audit rows
to verify successful, empty, and failed operations record safe metadata without
persisting query content or exposing an audit-read route.
"""

from __future__ import annotations

import logging
from uuid import UUID

import psycopg
import pytest

from tests.helpers import login


pytestmark = pytest.mark.database


def _audit_event(connection, correlation_id):
    return connection.execute(
        """SELECT correlation_id, actor_user_id, operation_key, target_type,
                  target_id, outcome, result_count, reason_code, created_at
           FROM security_audit_events WHERE correlation_id = %s""",
        (correlation_id,),
    ).fetchone()


def test_success_event_has_minimal_fields_and_no_query_content(client, make_user, make_ticket, db):
    employee = make_user("employee")
    marker = "audit-query-canary-41d29"
    make_ticket(employee, subject=marker,)
    csrf = login(client, employee)["csrf_token"]

    response = client.post(
        "/retrieval/tickets/search",
        json={"query": marker},
        headers={"X-CSRF-Token": csrf},
    )
    correlation_id = UUID(response.headers["X-Correlation-ID"])
    event = _audit_event(db["connection"], correlation_id)

    assert response.status_code == 200
    assert event["actor_user_id"] == employee["user_id"]
    assert event["operation_key"] == "ticket.search"
    assert event["outcome"] == "success"
    assert event["result_count"] == 1
    assert event["created_at"] is not None
    assert marker not in str(event)
    assert set(event.keys()) == {
        "correlation_id", "actor_user_id", "operation_key", "target_type",
        "target_id", "outcome", "result_count", "reason_code", "created_at",
    }


def test_successful_empty_search_is_audited_with_zero_results(client, make_user, db):
    employee = make_user("employee")
    csrf = login(client, employee)["csrf_token"]
    response = client.post(
        "/retrieval/documents/search",
        json={"query": "no-synthetic-document-has-this-token"},
        headers={"X-CSRF-Token": csrf},
    )
    event = _audit_event(db["connection"], UUID(response.headers["X-Correlation-ID"]))

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert event["outcome"] == "success"
    assert event["result_count"] == 0
    assert event["reason_code"] is None


def test_database_retrieval_error_records_safe_error_event(
    client, make_user, monkeypatch, db
):
    import app.retrieval as retrieval

    employee = make_user("employee")
    csrf = login(client, employee)["csrf_token"]

    def fail_search(*_args, **_kwargs):
        raise psycopg.OperationalError("synthetic database fault")

    monkeypatch.setattr(retrieval, "_ticket_search", fail_search)
    response = client.post(
        "/retrieval/tickets/search",
        json={"query": "private query should not be logged"},
        headers={"X-CSRF-Token": csrf},
    )
    event = _audit_event(db["connection"], UUID(response.headers["X-Correlation-ID"]))

    assert response.status_code == 503
    assert "private query" not in response.text
    assert event["outcome"] == "error"
    assert event["result_count"] == 0
    assert event["reason_code"] == "retrieval_error"


def test_audit_write_failure_fails_closed_and_does_not_log_query_content(
    client, make_user, make_ticket, monkeypatch, caplog
):
    import app.retrieval as retrieval

    employee = make_user("employee")
    make_ticket(employee, subject="never-return-this-secret-content")
    csrf = login(client, employee)["csrf_token"]

    def fail_write(*_args, **_kwargs):
        raise psycopg.OperationalError("synthetic audit storage fault")

    monkeypatch.setattr(retrieval, "append_retrieval_event", fail_write)
    with caplog.at_level(logging.WARNING, logger="app.retrieval"):
        response = client.post(
            "/retrieval/tickets/search",
            json={"query": "never-return-this-secret-content"},
            headers={"X-CSRF-Token": csrf},
        )

    assert response.status_code == 503
    assert "never-return-this-secret-content" not in response.text
    assert "never-return-this-secret-content" not in caplog.text
    assert "retrieval_audit_unavailable" in caplog.text


def test_retrieval_routes_do_not_expose_an_audit_read_api(client, make_user):
    employee = make_user("employee")
    login(client, employee)
    assert client.get("/retrieval/audit").status_code == 404

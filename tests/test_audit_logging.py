# These cases query audit records after an action and compare their outcomes and identifying fields with
# what actually happened.

"""Check retrieval audit events, minimized fields, and fail-closed audit writes.

Synthetic HTTP requests are paired with direct assertions on PostgreSQL audit rows
to verify successful, empty, and failed operations record safe metadata without
persisting query content or exposing an audit-read route.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in logging for recording what the server does.
import logging
# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with audit event.
def _audit_event(connection, correlation_id):
    # Return one result row from the result of running a database read involving security audit events with correlation ID to the caller.
    return connection.execute(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT correlation_id, actor_user_id, operation_key, target_type,
                  target_id, outcome, result_count, reason_code, created_at
           FROM security_audit_events WHERE correlation_id = %s""",
        # Use correlation ID in the operation started above.
        (correlation_id,),
    ).fetchone()


# Check that success event has minimal fields and no query content.
def test_success_event_has_minimal_fields_and_no_query_content(client, make_user, make_ticket, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save “audit-query-canary-41d29” as marker.
    marker = "audit-query-canary-41d29"
    # Make ticket using employee.
    make_ticket(employee, subject=marker,)
    # Save “csrf_token” in login using client, employee as CSRF.
    csrf = login(client, employee)["csrf_token"]

    # Save post using “/retrieval/tickets/search” on client as response.
    response = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": marker},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save a standard unique ID using “X-Correlation-ID” in headers from response as correlation ID.
    correlation_id = UUID(response.headers["X-Correlation-ID"])
    # Save audit event using “connection” in db, correlation ID as event.
    event = _audit_event(db["connection"], correlation_id)

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “actor_user_id” in event equals “user_id” in employee.
    assert event["actor_user_id"] == employee["user_id"]
    # Fail this check unless “operation_key” in event equals “ticket.search”.
    assert event["operation_key"] == "ticket.search"
    # Fail this check unless “outcome” in event equals “success”.
    assert event["outcome"] == "success"
    # Fail this check unless “result_count” in event equals 1.
    assert event["result_count"] == 1
    # Fail this check unless “created_at” in event is different from no value.
    assert event["created_at"] is not None
    # Fail this check unless marker is missing from event as text.
    assert marker not in str(event)
    # Fail this check unless the unique items in keys on event equals a set of 9 items.
    assert set(event.keys()) == {
        # Use “correlation_id” in the operation started above.
        "correlation_id", "actor_user_id", "operation_key", "target_type",
        # Use “target_id” in the operation started above.
        "target_id", "outcome", "result_count", "reason_code", "created_at",
    }


# Check that successful empty search is audited with zero results.
def test_successful_empty_search_is_audited_with_zero_results(client, make_user, db):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save “csrf_token” in login using client, employee as CSRF.
    csrf = login(client, employee)["csrf_token"]
    # Save post using “/retrieval/documents/search” on client as response.
    response = client.post(
        # Use “/retrieval/documents/search” in the operation started above.
        "/retrieval/documents/search",
        # Give this call a record with “query” for JSON.
        json={"query": "no-synthetic-document-has-this-token"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save audit event using “connection” in db, a standard unique ID using “X-Correlation-ID” in headers from response as event.
    event = _audit_event(db["connection"], UUID(response.headers["X-Correlation-ID"]))

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert response.status_code == 200
    # Fail this check unless “items” in JSON on response equals an empty list.
    assert response.json()["items"] == []
    # Fail this check unless “outcome” in event equals “success”.
    assert event["outcome"] == "success"
    # Fail this check unless “result_count” in event equals 0.
    assert event["result_count"] == 0
    # Fail this check unless “reason_code” in event is no value.
    assert event["reason_code"] is None


# Check that database retrieval error records safe error event.
def test_database_retrieval_error_records_safe_error_event(
    # Accept client.
    client, make_user, monkeypatch, db
):
    # Use retrieval from the project’s retrieval file.
    import app.retrieval as retrieval

    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Save “csrf_token” in login using client, employee as CSRF.
    csrf = login(client, employee)["csrf_token"]

    # Work with fail search.
    def fail_search(*_args, **_kwargs):
        # Stop this path by raising operational error using “synthetic database fault” on psycopg.
        raise psycopg.OperationalError("synthetic database fault")

    # Run setattr using retrieval.
    monkeypatch.setattr(retrieval, "_ticket_search", fail_search)
    # Save post using “/retrieval/tickets/search” on client as response.
    response = client.post(
        # Use “/retrieval/tickets/search” in the operation started above.
        "/retrieval/tickets/search",
        # Give this call a record with “query” for JSON.
        json={"query": "private query should not be logged"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": csrf},
    )
    # Save audit event using “connection” in db, a standard unique ID using “X-Correlation-ID” in headers from response as event.
    event = _audit_event(db["connection"], UUID(response.headers["X-Correlation-ID"]))

    # Expect HTTP 503 because a dependency or this service is temporarily unavailable.
    assert response.status_code == 503
    # Fail this check unless “private query” is missing from text from response.
    assert "private query" not in response.text
    # Fail this check unless “outcome” in event equals “error”.
    assert event["outcome"] == "error"
    # Fail this check unless “result_count” in event equals 0.
    assert event["result_count"] == 0
    # Fail this check unless “reason_code” in event equals “retrieval_error”.
    assert event["reason_code"] == "retrieval_error"


# Check that audit write failure fails closed and does not log query content.
def test_audit_write_failure_fails_closed_and_does_not_log_query_content(
    # Accept client.
    client, make_user, make_ticket, monkeypatch, caplog
):
    # Use retrieval from the project’s retrieval file.
    import app.retrieval as retrieval

    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Make ticket using employee.
    make_ticket(employee, subject="never-return-this-secret-content")
    # Save “csrf_token” in login using client, employee as CSRF.
    csrf = login(client, employee)["csrf_token"]

    # Work with fail write.
    def fail_write(*_args, **_kwargs):
        # Stop this path by raising operational error using “synthetic audit storage fault” on psycopg.
        raise psycopg.OperationalError("synthetic audit storage fault")

    # Run setattr using retrieval.
    monkeypatch.setattr(retrieval, "append_retrieval_event", fail_write)
    # Open or temporarily use at level using warning from logging on caplog for the indented steps, then clean up on exit.
    with caplog.at_level(logging.WARNING, logger="app.retrieval"):
        # Save post using “/retrieval/tickets/search” on client as response.
        response = client.post(
            # Use “/retrieval/tickets/search” in the operation started above.
            "/retrieval/tickets/search",
            # Give this call a record with “query” for JSON.
            json={"query": "never-return-this-secret-content"},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": csrf},
        )

    # Expect HTTP 503 because a dependency or this service is temporarily unavailable.
    assert response.status_code == 503
    # Fail this check unless “never-return-this-secret-content” is missing from text from response.
    assert "never-return-this-secret-content" not in response.text
    # Fail this check unless “never-return-this-secret-content” is missing from text from caplog.
    assert "never-return-this-secret-content" not in caplog.text
    # Fail this check unless “retrieval_audit_unavailable” appears in text from caplog.
    assert "retrieval_audit_unavailable" in caplog.text


# Check that retrieval routes do not expose an audit read API.
def test_retrieval_routes_do_not_expose_an_audit_read_api(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Fail this check unless status code from a GET request from client to “/retrieval/audit” equals 404.
    assert client.get("/retrieval/audit").status_code == 404

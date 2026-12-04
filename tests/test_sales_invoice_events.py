"""Invoice send audit on Moneybird's events endpoint.

Moneybird removes the embedded ``events`` field from records on 2027-01-17; the
events of a record are read from ``GET /{administration_id}/events.json`` with
``entity_id``, paged by a cursor in the ``Link`` header.
"""

from __future__ import annotations

import unittest
import urllib.parse
from typing import Any
from unittest import mock

import httpx

from moneybird_mcp import client as client_module
from moneybird_mcp import rate_budget
from moneybird_mcp.client import MoneybirdError
from moneybird_mcp.invoicing import (
    build_recent_sales_invoice_send_method_audit,
    classify_sales_invoice_send,
)

ADMIN = "123"
EVENTS_URL = f"https://moneybird.com/api/v2/{ADMIN}/events.json"


class RecordingHTTPClient:
    """Answers each request with the next queued response and records the URL."""

    def __init__(self, *responses: httpx.Response) -> None:
        self.responses = list(responses)
        self.urls: list[str] = []

    def request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        self.urls.append(url)
        return self.responses.pop(0)


def _event(action: str, created_at: str) -> dict[str, Any]:
    return {"action": action, "created_at": created_at, "entity_type": "SalesInvoice"}


def _query(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


class ClassificationTests(unittest.TestCase):
    def classify(self, read: list[dict[str, Any]], **invoice: Any) -> dict[str, Any]:
        return classify_sales_invoice_send({"id": "1", **invoice}, ADMIN, events=read)

    def test_manual_send(self) -> None:
        record = self.classify(
            [_event("sales_invoice_send_manually", "2026-04-24T03:00:00Z")]
        )
        self.assertEqual(record["classification"], "manual")
        self.assertEqual(record["send_event_at"], "2026-04-24T03:00:00Z")

    def test_scheduled_email_is_automatic(self) -> None:
        record = self.classify(
            [
                _event("sales_invoice_send_email", "2026-04-24T03:00:00Z"),
                _event(
                    "sales_invoice_state_changed_to_scheduled", "2026-04-24T01:00:00Z"
                ),
            ]
        )
        self.assertEqual(record["classification"], "automatic_email")
        self.assertTrue(record["scheduled"])

    def test_recurring_origin_is_read_from_the_events(self) -> None:
        record = self.classify(
            [
                _event("sales_invoice_send_email", "2026-04-24T03:00:00Z"),
                _event(
                    "sales_invoice_created_based_on_recurring", "2026-04-24T00:00:00Z"
                ),
            ]
        )
        self.assertTrue(record["recurring"])
        self.assertEqual(record["classification"], "manual_email")

    def test_reminders_are_not_the_send_and_no_send_is_reported(self) -> None:
        record = self.classify(
            [_event("sales_invoice_send_reminder_email", "2026-05-01T00:00:00Z")]
        )
        self.assertEqual(record["classification"], "no_send_event")
        self.assertEqual(record["send_event_action"], "")

    def test_an_embedded_events_field_is_ignored(self) -> None:
        record = self.classify(
            [],
            events=[_event("sales_invoice_send_manually", "2026-04-24T03:00:00Z")],
        )
        self.assertEqual(record["classification"], "no_send_event")


class ListRecordEventsTests(unittest.TestCase):
    def setUp(self) -> None:
        rate_budget.clear()

    def client(self, transport: RecordingHTTPClient) -> client_module.MoneybirdClient:
        return client_module.MoneybirdClient(
            "token", ADMIN, http_client=transport, retry_attempts=0
        )

    def test_follows_link_next_until_the_last_page(self) -> None:
        next_url = f"{EVENTS_URL}?cursor=abc&entity_id=55&per_page=100"
        transport = RecordingHTTPClient(
            httpx.Response(
                200,
                json=[_event("sales_invoice_send_email", "2026-04-24T03:00:00Z")],
                headers={"Link": f'<{next_url}>; rel="next"'},
            ),
            httpx.Response(
                200,
                json=[_event("sales_invoice_created", "2026-04-23T03:00:00Z")],
            ),
        )
        read = self.client(transport).list_record_events("55")
        self.assertTrue(read["complete"])
        self.assertEqual(read["requests"], 2)
        self.assertEqual(
            [event["action"] for event in read["events"]],
            ["sales_invoice_send_email", "sales_invoice_created"],
        )
        first, second = transport.urls
        self.assertTrue(first.startswith(EVENTS_URL + "?"))
        self.assertEqual(_query(first), {"entity_id": "55", "per_page": "100"})
        self.assertEqual(_query(second)["cursor"], "abc")
        self.assertEqual(_query(second)["entity_id"], "55")

    def test_the_page_cap_leaves_the_read_incomplete(self) -> None:
        page = httpx.Response(
            200,
            json=[_event("sales_invoice_created", "2026-04-23T03:00:00Z")],
            headers={"Link": f'<{EVENTS_URL}?cursor=next1&entity_id=55>; rel="next"'},
        )
        transport = RecordingHTTPClient(page)
        read = self.client(transport).list_record_events("55", max_pages=1)
        self.assertFalse(read["complete"])
        self.assertEqual(len(transport.urls), 1)

    def test_a_next_link_off_the_events_route_is_refused(self) -> None:
        for bad in (
            "https://example.com/api/v2/123/events.json?cursor=x",
            "https://moneybird.com/api/v2/999/events.json?cursor=x",
            "https://moneybird.com/api/v2/123/contacts.json?cursor=x",
            f"{EVENTS_URL}?cursor=x&entity_id=66",
        ):
            with self.subTest(link=bad):
                transport = RecordingHTTPClient(
                    httpx.Response(
                        200, json=[], headers={"Link": f'<{bad}>; rel="next"'}
                    )
                )
                with self.assertRaises(MoneybirdError):
                    self.client(transport).list_record_events("55")
                self.assertEqual(len(transport.urls), 1)

    def test_a_non_numeric_id_sends_nothing(self) -> None:
        transport = RecordingHTTPClient()
        with self.assertRaises(MoneybirdError):
            self.client(transport).list_record_events("55&entity_type=Contact")
        self.assertEqual(transport.urls, [])


class FakeAuditClient:
    administration_id = ADMIN

    def __init__(
        self,
        invoices: list[dict[str, Any]],
        events: dict[str, list[dict[str, Any]]],
    ) -> None:
        self.invoices = invoices
        self.events = events
        self.event_reads: list[str] = []

    def list_sales_invoices(
        self, *, limit: int, page: int, state: str
    ) -> list[dict[str, Any]]:
        return self.invoices if page == 1 else []

    def list_record_events(self, entity_id: str, *, max_pages: int) -> dict[str, Any]:
        self.event_reads.append(entity_id)
        return {
            "events": self.events.get(entity_id, []),
            "requests": 1,
            "complete": True,
        }


class SendMethodAuditTests(unittest.TestCase):
    def setUp(self) -> None:
        rate_budget.clear()

    def test_drafts_and_scheduled_invoices_are_not_read(self) -> None:
        client = FakeAuditClient(
            [
                {"id": "1", "state": "draft", "sent_at": None},
                {"id": "2", "state": "scheduled", "sent_at": None},
                {"id": "3", "state": "open", "sent_at": "2026-04-24"},
            ],
            {"3": [_event("sales_invoice_send_manually", "2026-04-24T03:00:00Z")]},
        )
        result = build_recent_sales_invoice_send_method_audit(client)  # type: ignore[arg-type]
        self.assertEqual(client.event_reads, ["3"])
        self.assertEqual(
            [row["sales_invoice_id"] for row in result["sales_invoices"]], ["3"]
        )
        self.assertEqual(result["sales_invoices"][0]["classification"], "manual")
        self.assertIsNone(result["summary"]["stopped_by"])

    def test_invoices_without_a_send_event_are_left_out(self) -> None:
        client = FakeAuditClient(
            [{"id": "4", "state": "paid", "sent_at": None}],
            {"4": [_event("sales_invoice_created", "2026-04-24T03:00:00Z")]},
        )
        result = build_recent_sales_invoice_send_method_audit(client)  # type: ignore[arg-type]
        self.assertEqual(client.event_reads, ["4"])
        self.assertEqual(result["sales_invoices"], [])

    def test_the_scan_stops_at_the_requested_rows(self) -> None:
        invoices = [
            {"id": str(n), "state": "open", "sent_at": "x"} for n in range(10, 20)
        ]
        events = {
            item["id"]: [
                _event("sales_invoice_send_email", f"2026-04-{item['id']}T00:00:00Z")
            ]
            for item in invoices
        }
        client = FakeAuditClient(invoices, events)
        result = build_recent_sales_invoice_send_method_audit(client, limit=3)  # type: ignore[arg-type]
        self.assertEqual(client.event_reads, ["10", "11", "12"])
        self.assertEqual(result["summary"]["returned_count"], 3)

    def test_the_request_bound_cuts_the_scan_and_says_so(self) -> None:
        invoices = [
            {"id": str(n), "state": "open", "sent_at": "x"} for n in range(10, 20)
        ]
        client = FakeAuditClient(invoices, {})
        result = build_recent_sales_invoice_send_method_audit(
            client,  # type: ignore[arg-type]
            limit=5,
            max_event_requests=4,
        )
        self.assertEqual(client.event_reads, ["10", "11", "12", "13"])
        summary = result["summary"]
        self.assertEqual(summary["event_requests"], 4)
        self.assertEqual(summary["stopped_by"], "event_request_limit")
        self.assertIn("not checked", summary["note"])

    def test_a_spent_rate_budget_stops_before_reading(self) -> None:
        client = FakeAuditClient([{"id": "5", "state": "open", "sent_at": "x"}], {})
        with mock.patch.object(rate_budget, "affordable_batches", return_value=0):
            result = build_recent_sales_invoice_send_method_audit(client)  # type: ignore[arg-type]
        self.assertEqual(client.event_reads, [])
        self.assertEqual(result["summary"]["stopped_by"], "rate_budget")


if __name__ == "__main__":
    unittest.main()

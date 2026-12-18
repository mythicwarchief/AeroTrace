"""Tests for the OpenAQ client using an in-process mock transport.

No real network calls are made and no real observations are involved.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

import httpx

from ml.data_processing.openaq.client import (
    OpenAQAuthenticationError,
    OpenAQClient,
    OpenAQConfigurationError,
    OpenAQRequestError,
    OpenAQServerError,
)


def make_client(handler, **kwargs) -> OpenAQClient:
    return OpenAQClient(
        "test-key",
        base_url="https://api.openaq.org/v3",
        transport=httpx.MockTransport(handler),
        sleep=lambda _seconds: None,
        monotonic=lambda: 0.0,
        min_interval_seconds=0.0,
        **kwargs,
    )


class OpenAQClientTests(unittest.TestCase):
    def test_api_key_is_required(self) -> None:
        with self.assertRaises(OpenAQConfigurationError):
            OpenAQClient("")
        with self.assertRaises(OpenAQConfigurationError):
            OpenAQClient(None)

    def test_location_pagination_and_auth_header(self) -> None:
        calls: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(request)
            self.assertEqual(request.headers.get("x-api-key"), "test-key")
            self.assertNotIn("test-key", str(request.url))
            page = int(request.url.params.get("page", "1"))
            if page == 1:
                return httpx.Response(200, json={"results": [{"id": 1}, {"id": 2}]})
            return httpx.Response(200, json={"results": [{"id": 3}]})

        with make_client(handler) as client:
            pages = list(client.iter_locations(limit=2, max_pages=5))

        self.assertEqual(len(pages), 2)
        self.assertEqual(sum(len(page.results) for page in pages), 3)
        self.assertEqual(pages[0].query_parameters["limit"], 2)
        self.assertEqual(pages[0].query_parameters["page"], 1)
        self.assertEqual(pages[1].query_parameters["page"], 2)
        self.assertEqual(pages[0].endpoint, "https://api.openaq.org/v3/locations")

    def test_measurement_query_parameters(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            return httpx.Response(200, json={"results": []})

        start = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 2, 0, 0, tzinfo=timezone.utc)
        with make_client(handler) as client:
            pages = list(
                client.iter_measurements(
                    "11", datetime_from=start, datetime_to=end, limit=500, max_pages=3
                )
            )

        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].results, [])
        self.assertEqual(len(seen), 1)
        params = seen[0].url.params
        self.assertEqual(params["datetime_from"], "2026-12-01T00:00:00Z")
        self.assertEqual(params["datetime_to"], "2026-12-02T00:00:00Z")
        self.assertEqual(params["limit"], "500")
        self.assertEqual(params["page"], "1")
        self.assertEqual(seen[0].url.path, "/v3/sensors/11/measurements")

    def test_location_detail_and_hourly_aggregate_endpoints(self) -> None:
        seen: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append(request)
            if request.url.path == "/v3/locations/6148686":
                return httpx.Response(
                    200,
                    json={
                        "results": [
                            {"id": 6148686, "sensors": [{"id": 14769474}]},
                        ]
                    },
                )
            return httpx.Response(
                200,
                json={
                    "results": [
                        {
                            "value": 87.5,
                            "period": {
                                "datetimeFrom": {"utc": "2026-12-15T00:00:00Z"},
                                "datetimeTo": {"utc": "2026-12-15T01:00:00Z"},
                            },
                        }
                    ]
                },
            )

        start = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 15, 2, 0, tzinfo=timezone.utc)
        with make_client(handler) as client:
            location = client.get_location("6148686")
            pages = list(
                client.iter_hours(
                    "14769474",
                    datetime_from=start,
                    datetime_to=end,
                    limit=500,
                    max_pages=2,
                )
            )

        self.assertEqual(location.endpoint, "https://api.openaq.org/v3/locations/6148686")
        self.assertEqual(location.results[0]["id"], 6148686)
        self.assertEqual(seen[0].url.path, "/v3/locations/6148686")
        self.assertEqual(len(pages), 1)
        self.assertEqual(pages[0].results[0]["value"], 87.5)
        self.assertEqual(seen[1].url.path, "/v3/sensors/14769474/hours")
        params = seen[1].url.params
        self.assertEqual(params["datetime_from"], "2026-12-15T00:00:00Z")
        self.assertEqual(params["datetime_to"], "2026-12-15T02:00:00Z")
        self.assertEqual(params["limit"], "500")
        self.assertEqual(params["page"], "1")

    def test_measurements_are_limited_when_page_is_short(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"results": [{"value": 10.0}]})

        with make_client(handler) as client:
            pages = list(
                client.iter_measurements(
                    "11",
                    datetime_from=datetime(2026, 12, 1, tzinfo=timezone.utc),
                    datetime_to=datetime(2026, 12, 2, tzinfo=timezone.utc),
                    limit=1000,
                    max_pages=10,
                )
            )
        self.assertEqual(len(pages), 1)
        self.assertEqual(calls, 1)

    def test_rate_limit_is_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"retry-after": "0"})
            return httpx.Response(200, json={"results": []})

        with make_client(handler) as client:
            pages = list(client.iter_locations(limit=1, max_pages=2))
        self.assertEqual(len(pages), 1)
        self.assertEqual(calls, 2)

    def test_server_error_is_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(502, text="bad gateway")
            return httpx.Response(200, json={"results": []})

        with make_client(handler) as client:
            list(client.iter_locations(limit=1, max_pages=1))
        self.assertEqual(calls, 2)

    def test_authentication_failure_is_not_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(401, json={"detail": "unauthorized"})

        with make_client(handler) as client:
            with self.assertRaises(OpenAQAuthenticationError):
                list(client.iter_locations(limit=1, max_pages=1))
        self.assertEqual(calls, 1)

    def test_timeouts_are_retried_then_raised(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            raise httpx.TimeoutException("timed out")

        with make_client(handler, max_retries=2) as client:
            with self.assertRaises(OpenAQServerError):
                list(client.iter_locations(limit=1, max_pages=1))
        self.assertEqual(calls, 2)

    def test_non_numeric_sensor_id_is_rejected(self) -> None:
        with make_client(lambda request: httpx.Response(200, json={"results": []})) as client:
            with self.assertRaises(OpenAQRequestError):
                list(
                    client.iter_measurements(
                        "abc",
                        datetime_from=datetime(2026, 12, 1, tzinfo=timezone.utc),
                        datetime_to=datetime(2026, 12, 2, tzinfo=timezone.utc),
                    )
                )

    def test_missing_results_list_is_a_response_error(self) -> None:
        from ml.data_processing.openaq.client import OpenAQResponseError

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"unexpected": []})

        with make_client(handler) as client:
            with self.assertRaises(OpenAQResponseError):
                list(client.iter_locations(limit=1, max_pages=1))


if __name__ == "__main__":
    unittest.main()

# Fork addition to google-analytics-mcp, under the same license.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tests for the read-only Search Console tools."""

import asyncio
import json
import unittest
from unittest import mock

from analytics_mcp.tools import search_console


class _FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self._payload = payload if payload is not None else {}
        self.content = json.dumps(self._payload).encode()
        self.text = self.content.decode()

    def json(self):
        return self._payload


class _FakeClient:
    calls = []
    response = _FakeResponse()

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def request(self, method, url, headers=None, json=None):
        _FakeClient.calls.append(
            {"method": method, "url": url, "headers": headers, "json": json}
        )
        return _FakeClient.response


class SearchConsoleTest(unittest.TestCase):

    def setUp(self):
        _FakeClient.calls = []
        _FakeClient.response = _FakeResponse(200, {"rows": []})
        patches = [
            mock.patch.object(
                search_console.httpx, "AsyncClient", _FakeClient
            ),
            mock.patch.object(
                search_console,
                "get_google_access_token",
                return_value="google-token",
            ),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_query_builds_request(self):
        asyncio.run(
            search_console.run_search_analytics_query(
                site_url="sc-domain:example.com",
                start_date="2026-12-13",
                end_date="2026-12-13",
                dimensions=["query", "page"],
                dimension_filters=[
                    {
                        "dimension": "country",
                        "operator": "equals",
                        "expression": "BRA",
                    }
                ],
                row_limit=10,
            )
        )
        call = _FakeClient.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertEqual(
            call["url"],
            "https://searchconsole.googleapis.com/webmasters/v3/sites/"
            "sc-domain%3Aexample.com/searchAnalytics/query",
        )
        self.assertEqual(
            call["headers"], {"Authorization": "Bearer google-token"}
        )
        body = call["json"]
        self.assertEqual(body["dimensions"], ["query", "page"])
        self.assertEqual(body["rowLimit"], 10)
        self.assertEqual(body["type"], "web")
        self.assertEqual(
            body["dimensionFilterGroups"][0]["filters"][0]["expression"],
            "BRA",
        )

    def test_url_prefix_site_is_encoded(self):
        _FakeClient.response = _FakeResponse(200, {"sitemap": [{"path": "x"}]})
        result = asyncio.run(
            search_console.list_search_console_sitemaps(
                "https://www.example.com/"
            )
        )
        self.assertEqual(result, [{"path": "x"}])
        self.assertTrue(
            _FakeClient.calls[0]["url"].endswith(
                "/sites/https%3A%2F%2Fwww.example.com%2F/sitemaps"
            )
        )

    def test_invalid_arguments_raise_before_calling(self):
        for kwargs in (
            {"start_date": "13/12/2026"},
            {"dimensions": ["keyword"]},
            {"row_limit": 0},
            {"search_type": "shopping"},
            {
                "dimension_filters": [
                    {"dimension": "date", "expression": "2026-12-13"}
                ]
            },
        ):
            args = {
                "site_url": "sc-domain:example.com",
                "start_date": "2026-12-01",
                "end_date": "2026-12-13",
            }
            args.update(kwargs)
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    asyncio.run(
                        search_console.run_search_analytics_query(**args)
                    )
        self.assertEqual(_FakeClient.calls, [])

    def test_forbidden_adds_scope_hint(self):
        _FakeClient.response = _FakeResponse(
            403, {"error": {"message": "Insufficient Permission"}}
        )
        with self.assertRaises(search_console.SearchConsoleError) as ctx:
            asyncio.run(search_console.list_search_console_sites())
        self.assertIn("Insufficient Permission", str(ctx.exception))
        self.assertIn("webmasters.readonly", str(ctx.exception))

    def test_inspect_url(self):
        _FakeClient.response = _FakeResponse(
            200, {"inspectionResult": {"indexStatusResult": {}}}
        )
        asyncio.run(
            search_console.inspect_search_console_url(
                "sc-domain:example.com", "https://www.example.com/pricing"
            )
        )
        call = _FakeClient.calls[0]
        self.assertTrue(call["url"].endswith("/v1/urlInspection/index:inspect"))
        self.assertEqual(call["json"]["languageCode"], "pt-BR")
        self.assertEqual(call["json"]["siteUrl"], "sc-domain:example.com")


if __name__ == "__main__":
    unittest.main()

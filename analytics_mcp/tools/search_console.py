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
#
# Read-only Google Search Console tools that reuse the same per-request Google
# OAuth token as the Analytics tools.

"""Read-only tools for the Google Search Console API."""

import asyncio
import datetime
from typing import Any, Dict, List
from urllib.parse import quote

import httpx

from analytics_mcp.tools.client import get_google_access_token

_API_ROOT = "https://searchconsole.googleapis.com"
_TIMEOUT_SECONDS = 60.0
_MAX_ROW_LIMIT = 25000

_VALID_DIMENSIONS = (
    "query",
    "page",
    "country",
    "device",
    "searchAppearance",
    "date",
    "hour",
)
_VALID_SEARCH_TYPES = ("web", "image", "video", "news", "discover", "googleNews")
_VALID_OPERATORS = (
    "equals",
    "notEquals",
    "contains",
    "notContains",
    "includingRegex",
    "excludingRegex",
)
_VALID_AGGREGATION = ("auto", "byPage", "byProperty", "byNewsShowcasePanel")
_VALID_DATA_STATES = ("final", "all", "hourly_all")

_SCOPE_HINT = (
    " Hint: the Search Console tools need the"
    " 'https://www.googleapis.com/auth/webmasters.readonly' scope and the"
    " signed-in Google account must have access to the property in Search"
    " Console. Reconnect the connector and keep the Search Console box checked"
    " on Google's consent screen."
)


class SearchConsoleError(RuntimeError):
    """Raised when the Search Console API returns an error."""


def _check_date(name: str, value: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{name} must be a YYYY-MM-DD string.")
    try:
        datetime.date.fromisoformat(value.strip())
    except ValueError as exc:
        raise ValueError(
            f"Invalid {name} '{value}'. Expected YYYY-MM-DD."
        ) from exc
    return value.strip()


def _check_site_url(site_url: str) -> str:
    if not isinstance(site_url, str) or not site_url.strip():
        raise ValueError(
            "site_url is required. Use the exact value returned by"
            " list_search_console_sites, e.g. 'sc-domain:example.com' or"
            " 'https://www.example.com/'."
        )
    return site_url.strip()


async def _call(
    method: str, path: str, json_body: Dict[str, Any] | None = None
) -> Dict[str, Any]:
    """Calls the Search Console REST API with the current request's token."""
    token = await asyncio.to_thread(get_google_access_token)
    async with httpx.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        response = await client.request(
            method,
            f"{_API_ROOT}{path}",
            headers={"Authorization": f"Bearer {token}"},
            json=json_body,
        )
    if response.status_code >= 400:
        message = response.text
        try:
            message = response.json().get("error", {}).get("message", message)
        except ValueError:
            pass
        error = (
            f"Search Console API error {response.status_code}: {message}"
        )
        if response.status_code in (401, 403):
            error += _SCOPE_HINT
        raise SearchConsoleError(error)
    if not response.content:
        return {}
    return response.json()


async def list_search_console_sites() -> List[Dict[str, Any]]:
    """Lists the Search Console properties the signed-in user can access.

    Returns each property's `siteUrl` (for example 'sc-domain:example.com' for
    a domain property or 'https://www.example.com/' for a URL-prefix property)
    and the user's `permissionLevel`. Use the exact `siteUrl` as `site_url` in
    the other Search Console tools.
    """
    data = await _call("GET", "/webmasters/v3/sites")
    return data.get("siteEntry", [])


async def run_search_analytics_query(
    site_url: str,
    start_date: str,
    end_date: str,
    dimensions: List[str] = None,
    search_type: str = "web",
    dimension_filters: List[Dict[str, str]] = None,
    aggregation_type: str = "auto",
    data_state: str = "final",
    row_limit: int = 100,
    start_row: int = 0,
) -> Dict[str, Any]:
    """Queries Google Search performance data (Search Console Search Analytics).

    Returns rows with `keys` (one value per requested dimension), `clicks`,
    `impressions`, `ctr` (0 to 1) and `position` (average position, 1 is the
    top). Dates are in the Pacific time zone, as in Search Console. Recent
    days can be missing or incomplete for about 2 to 3 days; use
    data_state='all' to include fresh, not yet final data.

    Args:
        site_url: Exact property from list_search_console_sites, e.g.
          'sc-domain:example.com' or 'https://www.example.com/'.
        start_date: First day, YYYY-MM-DD.
        end_date: Last day, YYYY-MM-DD (inclusive).
        dimensions: Zero or more of 'query', 'page', 'country', 'device',
          'searchAppearance', 'date', 'hour'. Empty returns one total row.
        search_type: One of 'web' (default), 'image', 'video', 'news',
          'discover', 'googleNews'.
        dimension_filters: Optional list of filters combined with AND. Each
          item is {"dimension": "query"|"page"|"country"|"device"|
          "searchAppearance", "operator": "equals"|"notEquals"|"contains"|
          "notContains"|"includingRegex"|"excludingRegex", "expression":
          "..."}. Country uses ISO 3166-1 alpha-3 codes (e.g. 'BRA'); device
          uses 'DESKTOP', 'MOBILE' or 'TABLET'.
        aggregation_type: 'auto' (default), 'byPage', 'byProperty' or
          'byNewsShowcasePanel'.
        data_state: 'final' (default), 'all' or 'hourly_all'.
        row_limit: Rows to return, 1 to 25000 (default 100).
        start_row: Zero-based offset for paging (default 0).
    """
    body: Dict[str, Any] = {
        "startDate": _check_date("start_date", start_date),
        "endDate": _check_date("end_date", end_date),
    }
    dims = list(dimensions or [])
    bad = [d for d in dims if d not in _VALID_DIMENSIONS]
    if bad:
        raise ValueError(
            f"Invalid dimensions {bad}. Valid: {list(_VALID_DIMENSIONS)}."
        )
    if dims:
        body["dimensions"] = dims
    if search_type not in _VALID_SEARCH_TYPES:
        raise ValueError(
            f"Invalid search_type '{search_type}'. Valid:"
            f" {list(_VALID_SEARCH_TYPES)}."
        )
    body["type"] = search_type
    if aggregation_type not in _VALID_AGGREGATION:
        raise ValueError(
            f"Invalid aggregation_type '{aggregation_type}'. Valid:"
            f" {list(_VALID_AGGREGATION)}."
        )
    body["aggregationType"] = aggregation_type
    if data_state not in _VALID_DATA_STATES:
        raise ValueError(
            f"Invalid data_state '{data_state}'. Valid:"
            f" {list(_VALID_DATA_STATES)}."
        )
    body["dataState"] = data_state
    if dimension_filters:
        filters = []
        for item in dimension_filters:
            if not isinstance(item, dict):
                raise ValueError("Each dimension filter must be an object.")
            dimension = item.get("dimension")
            operator = item.get("operator", "equals")
            expression = item.get("expression")
            if dimension not in _VALID_DIMENSIONS or dimension in (
                "date",
                "hour",
            ):
                raise ValueError(
                    f"Invalid filter dimension '{dimension}'."
                )
            if operator not in _VALID_OPERATORS:
                raise ValueError(
                    f"Invalid filter operator '{operator}'. Valid:"
                    f" {list(_VALID_OPERATORS)}."
                )
            if not isinstance(expression, str) or not expression:
                raise ValueError("Each filter needs a non-empty expression.")
            filters.append(
                {
                    "dimension": dimension,
                    "operator": operator,
                    "expression": expression,
                }
            )
        body["dimensionFilterGroups"] = [
            {"groupType": "and", "filters": filters}
        ]
    try:
        row_limit = int(row_limit)
        start_row = int(start_row)
    except (TypeError, ValueError) as exc:
        raise ValueError("row_limit and start_row must be integers.") from exc
    if not 1 <= row_limit <= _MAX_ROW_LIMIT:
        raise ValueError(f"row_limit must be between 1 and {_MAX_ROW_LIMIT}.")
    if start_row < 0:
        raise ValueError("start_row must be 0 or more.")
    body["rowLimit"] = row_limit
    body["startRow"] = start_row

    site = quote(_check_site_url(site_url), safe="")
    return await _call(
        "POST", f"/webmasters/v3/sites/{site}/searchAnalytics/query", body
    )


async def list_search_console_sitemaps(site_url: str) -> List[Dict[str, Any]]:
    """Lists the sitemaps submitted for a Search Console property.

    Returns each sitemap's path, last submitted and downloaded times, whether
    it is pending, and its warning and error counts.

    Args:
        site_url: Exact property from list_search_console_sites.
    """
    site = quote(_check_site_url(site_url), safe="")
    data = await _call("GET", f"/webmasters/v3/sites/{site}/sitemaps")
    return data.get("sitemap", [])


async def inspect_search_console_url(
    site_url: str, inspection_url: str, language_code: str = "pt-BR"
) -> Dict[str, Any]:
    """Inspects how Google sees one URL (URL Inspection API, read only).

    Returns the index status (whether the page is on Google, coverage state,
    robots.txt and indexing allowed or blocked, for example by noindex, the
    Google-selected canonical and the last crawl time), plus mobile usability
    and rich results when available. It does not request indexing. The API
    allows about 2000 inspections per property per day.

    Args:
        site_url: Exact property from list_search_console_sites.
        inspection_url: Full URL to inspect; it must belong to site_url.
        language_code: Language for translated messages (default 'pt-BR').
    """
    if not isinstance(inspection_url, str) or not inspection_url.startswith(
        ("http://", "https://")
    ):
        raise ValueError("inspection_url must be a full http(s) URL.")
    body = {
        "inspectionUrl": inspection_url,
        "siteUrl": _check_site_url(site_url),
        "languageCode": language_code or "pt-BR",
    }
    return await _call("POST", "/v1/urlInspection/index:inspect", body)

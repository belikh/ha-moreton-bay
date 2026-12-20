"""Tests for MoretonBayClient retry/backoff, UA header, and suffix fallback."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import ClientConnectionError, ClientResponseError, RequestInfo
from yarl import URL

from custom_components.moreton_bay.client import (
    MoretonBayApiError,
    MoretonBayClient,
)
from custom_components.moreton_bay.const import USER_AGENT


def _mock_response(
    *,
    status: int = 200,
    json_data: Any = None,
    text_data: str = "",
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.json = AsyncMock(return_value=json_data)
    resp.text = AsyncMock(return_value=text_data)
    if status >= 400 and status not in (429, 500, 502, 503, 504):
        req_info = RequestInfo(
            url=URL("https://example.test"),
            method="GET",
            headers={},  # type: ignore[arg-type]
            real_url=URL("https://example.test"),
        )
        resp.raise_for_status = MagicMock(
            side_effect=ClientResponseError(req_info, (), status=status)
        )
    else:
        resp.raise_for_status = MagicMock()
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


async def test_request_retries_503_and_sends_user_agent() -> None:
    session = MagicMock()
    session.get = MagicMock(
        side_effect=[
            _mock_response(status=503),
            _mock_response(status=200, json_data={"ok": True}),
        ]
    )
    client = MoretonBayClient(session)
    with patch("custom_components.moreton_bay.client.asyncio.sleep", AsyncMock()):
        payload = await client._get_json("https://example.test/api")
    assert payload == {"ok": True}
    assert session.get.call_count == 2
    assert session.get.call_args.kwargs["headers"] == {"User-Agent": USER_AGENT}


async def test_request_retries_429_and_connection_errors() -> None:
    session = MagicMock()
    session.get = MagicMock(
        side_effect=[
            _mock_response(status=429),
            _mock_response(status=200, text_data="hello"),
        ]
    )
    client = MoretonBayClient(session)
    with patch("custom_components.moreton_bay.client.asyncio.sleep", AsyncMock()):
        assert await client._get_text("https://example.test/rl") == "hello"

    session.get = MagicMock(side_effect=ClientConnectionError("boom"))
    with (
        patch("custom_components.moreton_bay.client.asyncio.sleep", AsyncMock()),
        pytest.raises(MoretonBayApiError),
    ):
        await client._get_json("https://example.test/down")
    assert session.get.call_count == 3


async def test_request_fails_fast_on_404() -> None:
    session = MagicMock()
    session.get = MagicMock(return_value=_mock_response(status=404))
    client = MoretonBayClient(session)
    with pytest.raises(MoretonBayApiError):
        await client._get_json("https://example.test/missing")
    assert session.get.call_count == 1


async def test_fetch_waste_property_expands_street_suffix_fallback() -> None:
    session = MagicMock()
    session.get = MagicMock(
        side_effect=[
            _mock_response(json_data={"features": []}),
            _mock_response(json_data={"features": []}),
            _mock_response(
                json_data={
                    "features": [
                        {
                            "attributes": {
                                "ADDRESS": "5 CREEK STREET REDCLIFFE",
                                "Bin_Day": "FRIDAY",
                                "Recycle_Week": "WEEK 1",
                            }
                        }
                    ]
                }
            ),
        ]
    )
    client = MoretonBayClient(session)
    prop = await client.fetch_waste_property("5 Creek St, Redcliffe")
    assert prop is not None
    assert prop.address == "5 CREEK STREET REDCLIFFE"
    assert session.get.call_count == 3
    where = session.get.call_args.kwargs["params"]["where"]
    assert "5 CREEK STREET REDCLIFFE" in where

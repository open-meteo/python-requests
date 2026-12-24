"""Test clients."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, Mock

import pytest
from niquests import AsyncSession, Response, Session
from openmeteo_sdk.Variable import Variable

from openmeteo_requests import AsyncClient, Client, OpenMeteoRequestsError
from openmeteo_requests.Client import _process_response


def _process_fetchall_basic_responses(responses: list) -> None:
    assert len(responses) == 3
    response = responses[0]
    assert response.Latitude() == pytest.approx(52.5)
    assert response.Longitude() == pytest.approx(13.4)
    response = responses[1]
    assert response.Latitude() == pytest.approx(48.1)
    assert response.Longitude() == pytest.approx(9.3)
    response = responses[0]

    hourly = response.Hourly()
    hourly_variables = list(map(lambda i: hourly.Variables(i), range(hourly.VariablesLength())))

    temperature_2m = next(
        filter(
            lambda x: x.Variable() == Variable.temperature and x.Altitude() == 2,
            hourly_variables,
        )
    )
    precipitation = next(
        filter(
            lambda x: x.Variable() == Variable.precipitation,
            hourly_variables,
        )
    )

    assert temperature_2m.ValuesLength() == 48
    assert precipitation.ValuesLength() == 48


@pytest.fixture
def client() -> Client:
    return Client()


@pytest.fixture
def async_client() -> AsyncClient:
    return AsyncClient()


@pytest.fixture
def url() -> str:
    return "https://archive-api.open-meteo.com/v1/archive"


_ParamsType = dict[str, Any]


@pytest.fixture
def params() -> _ParamsType:
    return {
        "latitude": [52.54, 48.1, 48.4],
        "longitude": [13.41, 9.31, 8.5],
        "hourly": ["temperature_2m", "precipitation"],
        "start_date": "2023-08-01",
        "end_date": "2023-08-02",
        "models": "era5_seamless",
        # 'timezone': 'auto',
        # 'current': ['temperature_2m','precipitation'],
        # 'current_weather': 1,
    }


@pytest.mark.parametrize(
    "partial",
    [
        b"\x08\x00",
        b"\x08\x00\x00\x00abcd",
    ],
)
def test_truncated_stream(partial: bytes) -> None:
    response = Response()
    response._content = b"\x04\x00\x00\x00data" + partial
    handler = Mock()
    with pytest.raises(OpenMeteoRequestsError, match="Truncated"):
        _process_response(response, handler=handler)
    handler.GetRootAs.assert_called_once_with(response.content, 4)


def test_complete_stream() -> None:
    response = Response()
    response._content = b"\x04\x00\x00\x00data\x04\x00\x00\x00more"
    handler = Mock()
    handler.GetRootAs.side_effect = ["first", "second"]
    assert _process_response(response, handler=handler) == ["first", "second"]


class TestClient:
    def test_fetch_all(self, client: Client, url: str, params: _ParamsType) -> None:
        responses = client.weather_api(url=url, params=params)
        _process_fetchall_basic_responses(responses)

    def test_empty_url_error(self, client: Client, params: _ParamsType) -> None:
        with pytest.raises(OpenMeteoRequestsError):
            client.weather_api(url="", params=params)

    def test_sequential_requests_with_common_session(self, url: str, params: _ParamsType) -> None:
        session = Session()
        client = Client(session)
        try:
            # OK
            _process_fetchall_basic_responses(client.weather_api(url=url, params=params))
            # must not fail
            _process_fetchall_basic_responses(client.weather_api(url=url, params=params))
        finally:
            session.close()

    def test_error_stream(
        self,
    ) -> None:
        response = Response()
        # ruff: noqa: SLF001
        response._content = b"Unexpected error while streaming data: timeoutReached"
        with pytest.raises(OpenMeteoRequestsError) as error:
            _process_response(response)
        assert str(error.value) == "Unexpected error while streaming data: timeoutReached"


@pytest.mark.asyncio
class TestAsyncClient:
    async def test_async_fetch_all(
        self, async_client: AsyncClient, url: str, params: _ParamsType
    ) -> None:
        responses = await async_client.weather_api(url=url, params=params)
        _process_fetchall_basic_responses(responses)

    async def test_empty_url_error(self, async_client: AsyncClient, params: _ParamsType) -> None:
        with pytest.raises(OpenMeteoRequestsError):
            await async_client.weather_api(url="", params=params)

    async def test_sequential_requests_with_common_session(
        self, url: str, params: _ParamsType
    ) -> None:
        session = AsyncSession()
        client = AsyncClient(session)
        try:
            # OK
            _process_fetchall_basic_responses(await client.weather_api(url=url, params=params))
            # must not fail
            _process_fetchall_basic_responses(await client.weather_api(url=url, params=params))
        finally:
            await session.close()


@pytest.mark.parametrize("method", ["PUT", "gett"])
def test_invalid_method_does_not_send_request(method: str) -> None:
    session = Mock(spec=Session)
    session.get.return_value = Response()
    with pytest.raises(OpenMeteoRequestsError, match="Unsupported HTTP method"):
        Client(session).weather_api("https://example.com", {}, method=method)
    session.get.assert_not_called()
    session.post.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("method", ["PUT", "gett"])
async def test_async_invalid_method_does_not_send_request(method: str) -> None:
    session = Mock(spec=AsyncSession)
    session.get = AsyncMock(return_value=Response())
    session.post = AsyncMock()
    with pytest.raises(OpenMeteoRequestsError, match="Unsupported HTTP method"):
        await AsyncClient(session).weather_api("https://example.com", {}, method=method)
    session.get.assert_not_called()
    session.post.assert_not_called()


def test_int_client():
    """This test is marked implicitly as an integration test because the name contains "_init_"
    https://docs.pytest.org/en/6.2.x/example/markers.html#automatically-adding-markers-based-on-test-names
    """

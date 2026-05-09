"""Unit tests for ``atlassiancli.infrastructure.http_client``.

All HTTP I/O is mocked via :func:`unittest.mock.patch` against
``urllib.request.urlopen`` — there are no live network calls.
"""

from __future__ import annotations

import io
import json
import unittest
import urllib.error
from typing import Any
from unittest.mock import MagicMock, patch

from atlassiancli.infrastructure.http_client import (
    HttpAuthError,
    HttpClient,
    HttpClientError,
    HttpRateLimitError,
    HttpResponse,
    HttpTransientError,
)


def _make_fake_response(
    *,
    status: int = 200,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
) -> MagicMock:
    """Build a context-manager mock that mimics :class:`http.client.HTTPResponse`."""
    headers = headers or {}
    fake = MagicMock()
    fake.status = status
    fake.read.return_value = body
    fake.headers = MagicMock()
    fake.headers.items.return_value = list(headers.items())
    fake.__enter__ = MagicMock(return_value=fake)
    fake.__exit__ = MagicMock(return_value=False)
    return fake


def _make_http_error(
    *,
    status: int,
    body: bytes = b"",
    headers: dict[str, str] | None = None,
    url: str = "https://example.test/x",
    reason: str = "Error",
) -> urllib.error.HTTPError:
    headers_obj = MagicMock()
    headers_obj.items.return_value = list((headers or {}).items())
    err = urllib.error.HTTPError(url, status, reason, headers_obj, io.BytesIO(body))  # type: ignore[arg-type]
    return err


class GetReturnsResponseTests(unittest.TestCase):
    def test_get_returns_response_with_status_and_body(self) -> None:
        body = b'{"hello":"world"}'
        fake = _make_fake_response(
            status=200,
            body=body,
            headers={"Content-Type": "application/json"},
        )
        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            return_value=fake,
        ) as mock_open:
            client = HttpClient(base_url="https://example.test")
            response = client.get("/api/x")

        mock_open.assert_called_once()
        self.assertIsInstance(response, HttpResponse)
        self.assertEqual(response.status, 200)
        self.assertEqual(response.body_bytes, body)
        self.assertEqual(response.headers.get("Content-Type"), "application/json")


class PostJsonBodyTests(unittest.TestCase):
    def test_post_encodes_json_body_and_sets_content_type(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            captured["data"] = request.data
            captured["headers"] = {k.lower(): v for k, v in request.header_items()}
            return _make_fake_response(status=201, body=b"{}")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(base_url="https://example.test")
            response = client.post("/api/x", json={"a": 1, "b": [2, 3]})

        self.assertEqual(response.status, 201)
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(json.loads(captured["data"]), {"a": 1, "b": [2, 3]})
        self.assertEqual(captured["headers"]["content-type"], "application/json")


class BasicAuthTests(unittest.TestCase):
    def test_basic_auth_sets_authorization_header(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["headers"] = {k.lower(): v for k, v in request.header_items()}
            return _make_fake_response(status=200, body=b"")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(
                base_url="https://example.test",
                auth=("user@example.com", "abc123"),
            )
            client.get("/whoami")

        # base64("user@example.com:abc123") = "dXNlckBleGFtcGxlLmNvbTphYmMxMjM="
        self.assertEqual(
            captured["headers"]["authorization"],
            "Basic dXNlckBleGFtcGxlLmNvbTphYmMxMjM=",
        )


class QueryParamTests(unittest.TestCase):
    def test_query_params_url_encoded_correctly(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["url"] = request.full_url
            return _make_fake_response(status=200, body=b"")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(base_url="https://example.test")
            client.get("/search", params={"q": "hello world", "n": 2})

        self.assertIn("/search?", captured["url"])
        # ``urlencode`` quotes the space as ``+`` (form-encoding) — accept either.
        self.assertTrue(
            "q=hello+world" in captured["url"] or "q=hello%20world" in captured["url"],
            captured["url"],
        )
        self.assertIn("n=2", captured["url"])


class StatusErrorMappingTests(unittest.TestCase):
    def _run_with_error(
        self,
        *,
        status: int,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> Any:
        err = _make_http_error(status=status, headers=headers or {}, body=body)
        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=err,
        ):
            client = HttpClient(base_url="https://example.test")
            return client.get("/api/x")

    def test_401_raises_HttpAuthError(self) -> None:
        with self.assertRaises(HttpAuthError) as ctx:
            self._run_with_error(status=401, body=b"unauthorized")
        self.assertEqual(ctx.exception.status, 401)
        self.assertIn(b"unauthorized", ctx.exception.body)

    def test_403_also_raises_HttpAuthError(self) -> None:
        with self.assertRaises(HttpAuthError):
            self._run_with_error(status=403)

    def test_429_raises_HttpRateLimitError_with_retry_after(self) -> None:
        with self.assertRaises(HttpRateLimitError) as ctx:
            self._run_with_error(status=429, headers={"Retry-After": "12"})
        self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(ctx.exception.retry_after_seconds, 12.0)

    def test_503_also_raises_HttpRateLimitError(self) -> None:
        with self.assertRaises(HttpRateLimitError) as ctx:
            self._run_with_error(status=503, headers={})
        self.assertIsNone(ctx.exception.retry_after_seconds)

    def test_500_raises_HttpTransientError(self) -> None:
        with self.assertRaises(HttpTransientError) as ctx:
            self._run_with_error(status=500)
        self.assertEqual(ctx.exception.status, 500)

    def test_404_raises_HttpClientError(self) -> None:
        with self.assertRaises(HttpClientError) as ctx:
            self._run_with_error(status=404)
        self.assertEqual(ctx.exception.status, 404)


class TimeoutMappingTests(unittest.TestCase):
    def test_timeout_raises_HttpTransientError(self) -> None:
        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=urllib.error.URLError("timed out"),
        ):
            client = HttpClient(base_url="https://example.test", timeout_seconds=0.001)
            with self.assertRaises(HttpTransientError) as ctx:
                client.get("/slow")
        self.assertIn("Network error", str(ctx.exception))


class ResponseDecodingTests(unittest.TestCase):
    def test_response_text_decodes_utf8(self) -> None:
        body = "héllo wörld".encode()
        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            return_value=_make_fake_response(status=200, body=body),
        ):
            client = HttpClient(base_url="https://example.test")
            response = client.get("/x")
        self.assertEqual(response.text, "héllo wörld")

    def test_response_json_parses(self) -> None:
        payload = {"items": [1, 2, 3], "ok": True}
        body = json.dumps(payload).encode("utf-8")
        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            return_value=_make_fake_response(status=200, body=body),
        ):
            client = HttpClient(base_url="https://example.test")
            response = client.get("/x")
        self.assertEqual(response.json(), payload)


class PutAndDeleteTests(unittest.TestCase):
    """Sanity checks for ``put`` and ``delete`` mirroring ``post`` / ``get``."""

    def test_put_sends_json_body(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["method"] = request.get_method()
            captured["data"] = request.data
            return _make_fake_response(status=204, body=b"")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(base_url="https://example.test")
            response = client.put("/api/x", json={"value": 42})

        self.assertEqual(response.status, 204)
        self.assertEqual(captured["method"], "PUT")
        self.assertEqual(json.loads(captured["data"]), {"value": 42})

    def test_delete_uses_delete_method(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["method"] = request.get_method()
            return _make_fake_response(status=204, body=b"")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(base_url="https://example.test")
            response = client.delete("/api/x")

        self.assertEqual(response.status, 204)
        self.assertEqual(captured["method"], "DELETE")


class AbsoluteUrlTests(unittest.TestCase):
    def test_absolute_url_bypasses_base(self) -> None:
        captured: dict[str, Any] = {}

        def fake_urlopen(request: Any, timeout: float = 0.0) -> Any:
            captured["url"] = request.full_url
            return _make_fake_response(status=200, body=b"")

        with patch(
            "atlassiancli.infrastructure.http_client.urllib.request.urlopen",
            side_effect=fake_urlopen,
        ):
            client = HttpClient(base_url="https://example.test")
            client.get("https://other.test/abs")

        self.assertEqual(captured["url"], "https://other.test/abs")

    def test_no_base_url_requires_absolute_path(self) -> None:
        client = HttpClient()
        with self.assertRaises(ValueError):
            client.get("/relative")


if __name__ == "__main__":
    unittest.main()

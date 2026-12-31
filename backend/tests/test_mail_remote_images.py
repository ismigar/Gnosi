"""Synthetic security and transport tests for remote mail image recovery."""

from __future__ import annotations

import asyncio
import os
import socket
import ssl
import zlib
from dataclasses import replace
from io import BytesIO
from pathlib import Path
from typing import AsyncIterator, Iterable, Iterator

import httpcore
import httpx
import pytest
from fastapi import HTTPException
from PIL import Image
from starlette.types import Message

from backend.domains.mail.routes import remote_images as remote_image_routes
from backend.domains.mail.services import remote_image_cache
from backend.domains.mail.services import remote_images


@pytest.fixture(autouse=True)
def _isolated_remote_image_cache(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> Iterable[None]:
    monkeypatch.setattr(
        remote_image_cache,
        "_cache_root",
        lambda: tmp_path / "remote-images",
    )
    remote_images._clear_remote_image_cache()
    yield
    remote_images._clear_remote_image_cache()


class _BytesStream(httpx.AsyncByteStream):
    def __init__(self, body: bytes) -> None:
        self._body = body

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield self._body


class _RecordingStream(httpcore.AsyncNetworkStream):
    def __init__(self, body: bytes) -> None:
        self._response = (
            b"HTTP/1.1 200 OK\r\nContent-Type: image/png\r\nContent-Length: "
            + str(len(body)).encode("ascii")
            + b"\r\nConnection: close\r\n\r\n"
            + body
        )
        self.sni_hostname: str | None = None
        self.writes: list[bytes] = []

    async def read(self, max_bytes: int, timeout: float | None = None) -> bytes:
        del timeout
        chunk, self._response = self._response[:max_bytes], self._response[max_bytes:]
        return chunk

    async def write(self, buffer: bytes, timeout: float | None = None) -> None:
        del timeout
        self.writes.append(buffer)

    async def aclose(self) -> None:
        return None

    async def start_tls(
        self,
        ssl_context: ssl.SSLContext,
        server_hostname: str | None = None,
        timeout: float | None = None,
    ) -> httpcore.AsyncNetworkStream:
        del ssl_context, timeout
        self.sni_hostname = server_hostname
        return self


class _RecordingBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, stream: _RecordingStream) -> None:
        self.stream = stream
        self.connected_hosts: list[str] = []

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        del port, timeout, local_address, socket_options
        self.connected_hosts.append(host)
        return self.stream

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[httpcore.SOCKET_OPTION] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        del path, timeout, socket_options
        raise AssertionError("Unix socket must not be used")

    async def sleep(self, seconds: float) -> None:
        del seconds


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color=(30, 60, 90)).save(buffer, format="PNG")
    return buffer.getvalue()


def _png_with_bad_checksum() -> bytes:
    body = bytearray(_png_bytes())
    body[body.index(b"IDAT") + 4] ^= 1
    return bytes(body)


def _target(url: str) -> remote_images.ValidatedRemoteImageUrl:
    return remote_images.ValidatedRemoteImageUrl(
        url=url,
        hostname="images.example.test",
        addresses=("8.8.8.8",),
    )


def test_url_validation_rejects_credentials_localhost_and_private_literals() -> None:
    blocked = (
        "https://user:secret@example.test/image.png",
        "https://localhost/image.png",
        "https://127.0.0.1/image.png",
        "https://[::1]/image.png",
        "https://10.1.2.3/image.png",
        "https://169.254.169.254/latest/meta-data/",
    )
    for url in blocked:
        with pytest.raises(remote_images.RemoteMailImageError) as error:
            asyncio.run(remote_images._validate_remote_image_url(url))
        assert error.value.code == "blocked_url"


def test_url_validation_rejects_dns_that_resolves_to_private_ip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 443))
        ],
    )
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images._validate_remote_image_url(
                "https://public-name.example.test/image.png"
            )
        )
    assert error.value.code == "blocked_url"


def test_fetch_accepts_only_verified_raster_and_forwards_no_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        assert "authorization" not in request.headers
        assert "cookie" not in request.headers
        assert "referer" not in request.headers
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_bytes(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    result = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/pixel.png?opaque=signed",
            transport=httpx.MockTransport(handler),
        )
    )
    assert result.content_type == "image/png"
    assert result.body == _png_bytes()


def test_fresh_verified_image_uses_durable_cache_without_origin_or_dns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validations = 0
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        nonlocal validations
        validations += 1
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png", "ETag": '"fixture-v1"'},
            content=_png_bytes(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    transport = httpx.MockTransport(handler)
    first = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/cache.png", transport=transport
        )
    )
    second = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/cache.png", transport=transport
        )
    )

    assert second == first
    assert validations == 1
    assert requests == 1


def test_durable_cache_survives_backend_process_state_reset(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_bytes(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    transport = httpx.MockTransport(handler)
    first = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/restart.png",
            transport=transport,
        )
    )
    remote_images._clear_remote_image_cache()
    second = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/restart.png",
            transport=transport,
        )
    )

    assert second == first
    assert requests == 1
    metadata = next((tmp_path / "remote-images").glob("*.json")).read_text()
    assert "images.example.test" not in metadata
    assert "restart.png" not in metadata


def test_concurrent_recovery_fetches_origin_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        await asyncio.sleep(0.02)
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_bytes(),
            request=request,
        )

    async def recover_twice() -> tuple[remote_images.RemoteMailImage, ...]:
        transport = httpx.MockTransport(handler)
        return tuple(
            await asyncio.gather(
                remote_images.fetch_remote_mail_image(
                    "https://images.example.test/concurrent.png",
                    transport=transport,
                ),
                remote_images.fetch_remote_mail_image(
                    "https://images.example.test/concurrent.png",
                    transport=transport,
                ),
            )
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    results = asyncio.run(recover_twice())

    assert results[0] == results[1]
    assert requests == 1


def test_cross_process_lease_double_check_fetches_origin_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        await asyncio.sleep(0.03)
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_bytes(),
            request=request,
        )

    async def recover_as_independent_workers() -> tuple[remote_images.RemoteMailImage, ...]:
        transport = httpx.MockTransport(handler)
        return tuple(
            await asyncio.gather(
                remote_images._fetch_remote_mail_image_uncollapsed(
                    "https://images.example.test/process.png",
                    transport=transport,
                ),
                remote_images._fetch_remote_mail_image_uncollapsed(
                    "https://images.example.test/process.png",
                    transport=transport,
                ),
            )
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    results = asyncio.run(recover_as_independent_workers())

    assert results[0] == results[1]
    assert requests == 1


def test_stale_cross_process_lease_is_recoverable() -> None:
    url = "https://images.example.test/stale-lease.png"
    first = remote_image_cache.try_acquire_cache_lease(url, now=100)

    assert first is not None
    assert remote_image_cache.try_acquire_cache_lease(url, now=105) is None
    recovered = remote_image_cache.try_acquire_cache_lease(url, now=131)
    assert recovered is not None
    recovered.release()


def test_stale_cache_does_not_wait_for_another_process_revalidation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    url = "https://images.example.test/busy-stale.png"
    stored = remote_image_cache.store_cached_image(
        url,
        body=_png_bytes(),
        content_type="image/png",
        etag="",
        last_modified="",
        final_url=url,
        now=now,
    )
    now += remote_images.CACHE_TTL_SECONDS + 1
    lease = remote_image_cache.try_acquire_cache_lease(url, now=now)
    assert lease is not None
    monkeypatch.setattr(remote_images, "_now", lambda: now)

    result = asyncio.run(remote_images._fetch_remote_mail_image_uncollapsed(url))

    assert result.body == stored.body
    lease.release()


def test_corrupt_durable_cache_is_a_miss_and_is_replaced(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_bytes(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    transport = httpx.MockTransport(handler)
    url = "https://images.example.test/corrupt.png"
    asyncio.run(remote_images.fetch_remote_mail_image(url, transport=transport))
    body_path = next((tmp_path / "remote-images").glob("*.bin"))
    body_path.write_bytes(b"corrupt")
    remote_images._clear_remote_image_cache()
    recovered = asyncio.run(
        remote_images.fetch_remote_mail_image(url, transport=transport)
    )

    assert recovered.body == _png_bytes()
    assert requests == 2


async def _read_and_refresh_stale(
    url: str, *, transport: httpx.MockTransport
) -> remote_images.RemoteMailImage:
    image = await remote_images.fetch_remote_mail_image(url, transport=transport)
    assert image.needs_revalidation
    await remote_images.revalidate_remote_mail_image(url, transport=transport)
    return image


def test_valid_body_repairs_corrupt_metadata_when_origin_is_down(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        if requests == 1:
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png"},
                content=_png_bytes(),
                request=request,
            )
        raise httpx.ReadTimeout("synthetic outage", request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    transport = httpx.MockTransport(handler)
    url = "https://images.example.test/repair.png"
    first = asyncio.run(remote_images.fetch_remote_mail_image(url, transport=transport))
    metadata_path = next((tmp_path / "remote-images").glob("*.json"))
    metadata_path.write_text("{broken", encoding="utf-8")
    remote_images._clear_remote_image_cache()

    recovered = asyncio.run(_read_and_refresh_stale(url, transport=transport))

    assert recovered == replace(first, needs_revalidation=True)
    assert requests == 2
    repaired_metadata = metadata_path.read_text(encoding="utf-8")
    assert "images.example.test" not in repaired_metadata
    assert "repair.png" not in repaired_metadata


def test_cache_prune_preserves_recoverable_body_with_corrupt_metadata(
    tmp_path: Path,
) -> None:
    body = _png_bytes()
    original_url = "https://images.example.test/orphan.png"
    remote_image_cache.store_cached_image(
        original_url,
        body=body,
        content_type="image/png",
        etag="",
        last_modified="",
        final_url=original_url,
        now=1,
    )
    root = tmp_path / "remote-images"
    metadata_path = root / f"{remote_image_cache.cache_key(original_url)}.json"
    metadata_path.write_text("{broken", encoding="utf-8")

    other_url = "https://images.example.test/other.png"
    remote_image_cache.store_cached_image(
        other_url,
        body=body,
        content_type="image/png",
        etag="",
        last_modified="",
        final_url=other_url,
        now=2,
    )
    recovered = remote_image_cache.load_cached_image(
        original_url,
        now=3,
        accepted_types=frozenset({"image/png"}),
        validate_raster=remote_images._validate_raster_image,
    )

    assert recovered is not None
    assert recovered[0].body == body
    assert recovered[1] is False


def test_cache_eviction_uses_real_read_access_order(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(remote_image_cache, "MAX_CACHE_ENTRIES", 2)
    body = _png_bytes()
    urls = [f"https://images.example.test/lru-{index}.png" for index in range(3)]
    for index, url in enumerate(urls[:2], start=1):
        remote_image_cache.store_cached_image(
            url,
            body=body,
            content_type="image/png",
            etag="",
            last_modified="",
            final_url=url,
            now=float(index),
        )
    root = tmp_path / "remote-images"
    first_path = root / f"{remote_image_cache.cache_key(urls[0])}.json"
    second_path = root / f"{remote_image_cache.cache_key(urls[1])}.json"
    os.utime(first_path, (10, 10))
    os.utime(second_path, (20, 20))
    assert remote_image_cache.load_cached_image(
        urls[0],
        now=30,
        accepted_types=frozenset({"image/png"}),
        validate_raster=remote_images._validate_raster_image,
    ) is not None

    remote_image_cache.store_cached_image(
        urls[2],
        body=body,
        content_type="image/png",
        etag="",
        last_modified="",
        final_url=urls[2],
        now=40,
    )

    assert first_path.exists()
    assert not second_path.exists()


def test_stale_cache_revalidates_with_etag_and_accepts_304(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    requests: list[httpx.Request] = []

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png", "ETag": '"fixture-v1"'},
                content=_png_bytes(),
                request=request,
            )
        assert request.headers["if-none-match"] == '"fixture-v1"'
        return httpx.Response(304, request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    monkeypatch.setattr(remote_images, "_now", lambda: now)
    transport = httpx.MockTransport(handler)
    first = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/revalidate.png", transport=transport
        )
    )
    now += remote_images.CACHE_TTL_SECONDS + 1
    second = asyncio.run(
        _read_and_refresh_stale(
            "https://images.example.test/revalidate.png", transport=transport
        )
    )

    assert second == replace(first, needs_revalidation=True)
    again = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/revalidate.png", transport=transport
        )
    )
    assert again == first
    assert len(requests) == 2


def test_durable_stale_cache_survives_revalidation_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        if requests == 1:
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png", "ETag": '"fixture-v1"'},
                content=_png_bytes(),
                request=request,
            )
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    monkeypatch.setattr(remote_images, "_now", lambda: now)
    transport = httpx.MockTransport(handler)
    first = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/stale.png", transport=transport
        )
    )
    now += 365 * 24 * 60 * 60
    second = asyncio.run(
        _read_and_refresh_stale(
            "https://images.example.test/stale.png", transport=transport
        )
    )

    assert second == replace(first, needs_revalidation=True)
    assert requests == 2


def test_stale_cache_survives_an_expired_signed_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 100.0
    requests = 0

    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal requests
        requests += 1
        if requests == 1:
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png"},
                content=_png_bytes(),
                request=request,
            )
        return httpx.Response(403, request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    monkeypatch.setattr(remote_images, "_now", lambda: now)
    transport = httpx.MockTransport(handler)
    asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/denied.png", transport=transport
        )
    )
    now += remote_images.CACHE_TTL_SECONDS + 1
    stale = asyncio.run(
        _read_and_refresh_stale(
            "https://images.example.test/denied.png", transport=transport
        )
    )

    assert stale.body == _png_bytes()
    assert requests == 2


@pytest.mark.parametrize(
    ("content_type", "content", "expected_code"),
    [
        ("text/html", b"<html></html>", "unsupported_media_type"),
        ("text/html", _png_bytes(), "unsupported_media_type"),
        ("text/plain", b"Not an image", "invalid_image"),
        ("text/plain", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "invalid_image"),
        ("text/plain", _png_bytes()[:24], "invalid_image"),
        ("text/plain", _png_with_bad_checksum(), "invalid_image"),
        ("image/png", b"<html></html>", "invalid_image"),
        ("image/png", b"<svg xmlns='http://www.w3.org/2000/svg'/>", "invalid_image"),
        ("image/jpeg", _png_bytes(), "invalid_image"),
    ],
)
def test_fetch_rejects_unsupported_or_forged_image_types(
    monkeypatch: pytest.MonkeyPatch,
    content_type: str,
    content: bytes,
    expected_code: str,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": content_type},
            content=content,
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/image",
                transport=httpx.MockTransport(handler),
            )
        )
    assert error.value.status_code == 415
    assert error.value.code == expected_code


def test_fetch_rejects_declared_oversized_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={
                "Content-Length": str(remote_images.MAX_IMAGE_BYTES + 1),
                "Content-Type": "image/png",
            },
            content=_png_bytes(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/large.png",
                transport=httpx.MockTransport(handler),
            )
        )
    assert error.value.code == "image_too_large"


def test_fetch_enforces_streamed_size_without_content_length(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            request=request,
            stream=_BytesStream(b"x" * (remote_images.MAX_IMAGE_BYTES + 1)),
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/stream.png",
                transport=httpx.MockTransport(handler),
            )
        )
    assert error.value.code == "image_too_large"


def test_fetch_revalidates_and_blocks_private_redirect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def validate_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        if "127.0.0.1" in url:
            raise remote_images.RemoteMailImageError("blocked_url", 400)
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            302,
            headers={"Location": "https://127.0.0.1/private.png"},
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", validate_fixture)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/redirect.png",
                transport=httpx.MockTransport(handler),
            )
        )
    assert error.value.code == "blocked_url"


def test_fetch_maps_network_timeout_without_retrying(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/slow.png",
                transport=httpx.MockTransport(handler),
            )
        )
    assert error.value.code == "timeout"
    assert calls == 1


def test_fetch_retries_one_prevalidated_public_address_on_network_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return remote_images.ValidatedRemoteImageUrl(
            url=url,
            hostname="images.example.test",
            addresses=("8.8.8.8", "1.1.1.1", "9.9.9.9"),
        )

    attempted: list[str] = []

    def transport_for(target: remote_images.ValidatedRemoteImageUrl) -> httpx.MockTransport:
        address = target.addresses[0]
        attempted.append(address)

        def handler(request: httpx.Request) -> httpx.Response:
            if address == "8.8.8.8":
                raise httpx.ConnectError("synthetic failure", request=request)
            return httpx.Response(
                200,
                headers={"Content-Type": "application/octet-stream"},
                content=_png_bytes(),
                request=request,
            )

        return httpx.MockTransport(handler)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    monkeypatch.setattr(remote_images, "_PinnedTransport", transport_for)
    result = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/fallback.png"
        )
    )

    assert result.content_type == "image/png"
    assert attempted == ["8.8.8.8", "1.1.1.1"]


def test_fetch_does_not_retry_other_addresses_after_origin_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return remote_images.ValidatedRemoteImageUrl(
            url=url,
            hostname="images.example.test",
            addresses=("8.8.8.8", "1.1.1.1"),
        )

    attempted: list[str] = []

    def transport_for(target: remote_images.ValidatedRemoteImageUrl) -> httpx.MockTransport:
        attempted.append(target.addresses[0])
        return httpx.MockTransport(
            lambda request: httpx.Response(403, request=request)
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    monkeypatch.setattr(remote_images, "_PinnedTransport", transport_for)
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        asyncio.run(
            remote_images.fetch_remote_mail_image(
                "https://images.example.test/forbidden.png"
            )
        )

    assert error.value.code == "origin_unavailable"
    assert attempted == ["8.8.8.8"]


def test_fetch_accepts_valid_image_without_content_length(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            request=request,
            stream=_BytesStream(_png_bytes()),
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    result = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/no-length.png",
            transport=httpx.MockTransport(handler),
        )
    )
    assert result.body == _png_bytes()
    assert result.content_type == "image/png"


@pytest.mark.parametrize(
    "declared_type",
    ["", "application/octet-stream", "image/x-png", "text/plain", "Text/Plain; charset=utf-8"],
)
def test_fetch_accepts_verified_raster_with_compatible_declarations(
    monkeypatch: pytest.MonkeyPatch,
    declared_type: str,
) -> None:
    async def accept_fixture(url: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(url)

    def handler(request: httpx.Request) -> httpx.Response:
        headers = {"Content-Type": declared_type} if declared_type else {}
        return httpx.Response(200, headers=headers, content=_png_bytes(), request=request)

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", accept_fixture)
    result = asyncio.run(
        remote_images.fetch_remote_mail_image(
            "https://images.example.test/compatible",
            transport=httpx.MockTransport(handler),
        )
    )
    assert result.content_type == "image/png"
    assert result.body == _png_bytes()


def test_pixel_bomb_dimensions_are_rejected_before_decode() -> None:
    body = bytearray(_png_bytes())
    body[16:20] = (10_000).to_bytes(4, "big")
    body[20:24] = (10_000).to_bytes(4, "big")
    body[29:33] = zlib.crc32(body[12:29]).to_bytes(4, "big")
    with pytest.raises(remote_images.RemoteMailImageError) as error:
        remote_images._validate_raster_image(bytes(body))
    assert error.value.code == "invalid_image"


def test_pinned_transport_ignores_dns_change_and_preserves_host_and_sni(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolutions = iter([
        [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))],
        [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))],
    ])
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_args, **_kwargs: next(resolutions))
    target = asyncio.run(
        remote_images._validate_remote_image_url(
            "https://images.example.test/pinned.png"
        )
    )
    stream = _RecordingStream(_png_bytes())
    delegate = _RecordingBackend(stream)

    async def make_request() -> httpx.Response:
        async with httpx.AsyncClient(
            transport=remote_images._PinnedTransport(target, delegate),
        ) as client:
            return await client.get(target.url)

    response = asyncio.run(make_request())
    assert response.status_code == 200
    assert delegate.connected_hosts == ["8.8.8.8"]
    assert stream.sni_hostname == "images.example.test"
    assert b"Host: images.example.test" in b"".join(stream.writes)
    assert socket.getaddrinfo("images.example.test", 443)[0][4][0] == "127.0.0.1"


def test_route_returns_non_persistent_nosniff_image(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fixture_fetch(_url: str) -> remote_images.RemoteMailImage:
        return remote_images.RemoteMailImage(_png_bytes(), "image/png")

    monkeypatch.setattr(remote_image_routes, "fetch_remote_mail_image", fixture_fetch)
    response = asyncio.run(
        remote_image_routes.fetch_remote_image(
            remote_image_routes.RemoteMailImageRequest(
                url="https://images.example.test/image.png"
            )
        )
    )
    assert response.media_type == "image/png"
    assert response.headers["cache-control"] == "private, no-store, max-age=0"
    assert response.headers["x-content-type-options"] == "nosniff"


def test_route_exposes_only_stable_failure_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fixture_fetch(_url: str) -> remote_images.RemoteMailImage:
        raise remote_images.RemoteMailImageError("blocked_url", 400)

    monkeypatch.setattr(remote_image_routes, "fetch_remote_mail_image", fixture_fetch)
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            remote_image_routes.fetch_remote_image(
                remote_image_routes.RemoteMailImageRequest(
                    url="https://images.example.test/image.png"
                )
            )
        )
    assert error.value.status_code == 400
    assert error.value.detail == "blocked_url"


def _expired_photo(url: str) -> None:
    remote_image_cache.store_cached_image(
        url,
        body=_png_bytes(),
        content_type="image/png",
        etag='"v1"',
        last_modified="",
        final_url=url,
        now=remote_images._now() - 3_600,
    )


def test_reader_sends_cached_bytes_before_checking_for_a_replacement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://images.example.test/photo.png"
    _expired_photo(url)
    remote_images._clear_remote_image_cache()
    payload = remote_image_routes.RemoteMailImageRequest(url=url)
    new_photo = BytesIO()
    Image.new("RGB", (4, 4), color=(0, 60, 120)).save(new_photo, format="PNG")
    sent: list[bytes] = []
    requests: list[httpx.Request] = []

    async def exercise() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def validate(source: str) -> remote_images.ValidatedRemoteImageUrl:
            # Even DNS must wait until the entire first image is sent.
            assert sent == [_png_bytes()]
            return _target(source)

        async def origin(request: httpx.Request) -> httpx.Response:
            requests.append(request)
            assert request.headers["if-none-match"] == '"v1"'
            started.set()
            await release.wait()
            return httpx.Response(
                200,
                headers={"Content-Type": "image/png", "ETag": '"v2"'},
                content=new_photo.getvalue(),
                request=request,
            )

        async def receive() -> Message:
            raise AssertionError("Unexpected request read")

        async def send(message: Message) -> None:
            if message["type"] == "http.response.body":
                assert not message.get("more_body")
                sent.append(message["body"])

        monkeypatch.setattr(remote_images, "_validate_remote_image_url", validate)
        monkeypatch.setattr(
            remote_images, "_PinnedTransport", lambda _: httpx.MockTransport(origin)
        )
        response = await remote_image_routes.fetch_remote_image(payload)
        delivery = asyncio.create_task(response({"type": "http"}, receive, send))
        try:
            await asyncio.wait_for(started.wait(), 2)
            # A second reader need not join the slow origin request.
            second = await asyncio.wait_for(remote_image_routes.fetch_remote_image(payload), 2)
            assert second.body == _png_bytes()
            assert second.background is not None
            await asyncio.wait_for(second.background(), 2)
            assert len(requests) == 1
        finally:
            release.set()
            await delivery

        remote_images._clear_remote_image_cache()
        reopened = await remote_image_routes.fetch_remote_image(payload)
        assert reopened.body == new_photo.getvalue()
        assert reopened.background is None
        assert len(requests) == 1

    asyncio.run(exercise())


@pytest.mark.parametrize("malformed", ["png", "compression", "truncated_gif"])
def test_failed_background_image_validation_preserves_the_last_good_copy(
    monkeypatch: pytest.MonkeyPatch,
    malformed: str,
) -> None:
    url = "https://images.example.test/invalid-replacement.png"
    _expired_photo(url)

    async def validate(source: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(source)

    def origin(request: httpx.Request) -> httpx.Response:
        if malformed == "compression":
            raise httpx.DecodingError("invalid compression", request=request)
        if malformed == "truncated_gif":
            # Pillow's verify() accepts a complete header with incomplete pixels.
            image = BytesIO()
            Image.new("RGB", (89, 70), color=(30, 80, 224)).save(image, format="GIF")
            return httpx.Response(
                200, headers={"Content-Type": "image/gif"}, content=image.getvalue()[:48],
                request=request,
            )
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png"},
            content=_png_with_bad_checksum(),
            request=request,
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", validate)
    transport = httpx.MockTransport(origin)
    asyncio.run(remote_images.revalidate_remote_mail_image(url, transport=transport))
    cached = asyncio.run(remote_images.fetch_remote_mail_image(url, transport=transport))
    assert cached.body == _png_bytes()
    assert cached.needs_revalidation


def test_background_refresh_limits_concurrency_and_skips_an_evicted_entry(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    urls = [f"https://images.example.test/{index}.png" for index in range(5)]
    for url in urls:
        _expired_photo(url)
    started: list[str] = []

    async def validate(source: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(source)

    async def exercise() -> None:
        busy, release = asyncio.Event(), asyncio.Event()

        async def origin(request: httpx.Request) -> httpx.Response:
            started.append(str(request.url))
            if len(started) == 3:
                busy.set()
            await release.wait()
            return httpx.Response(304, request=request)

        def refresh(url: str) -> asyncio.Task[None]:
            return asyncio.create_task(
                remote_images.revalidate_remote_mail_image(
                    url, transport=httpx.MockTransport(origin)
                )
            )

        active = [refresh(url) for url in urls[:3]]
        try:
            await asyncio.wait_for(busy.wait(), 2)
            active.extend(refresh(url) for url in urls[3:])
            await asyncio.sleep(0)
            for path in (tmp_path / "remote-images").glob(
                remote_image_cache.cache_key(urls[4]) + ".*"
            ):
                assert path.is_file()
                path.unlink()
            assert sorted(started) == urls[:3]
        finally:
            release.set()
            await asyncio.gather(*active)
        assert sorted(started) == urls[:4]

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", validate)
    asyncio.run(exercise())


def test_cancelled_follower_cannot_cancel_another_cached_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://images.example.test/shared.png"
    _expired_photo(url)
    read = remote_images._load_cached_remote_image

    async def exercise() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def hold(
            source: str, *, now: float
        ) -> tuple[remote_image_cache.CachedRemoteMailImage, bool] | None:
            started.set()
            await release.wait()
            return await read(source, now=now)

        monkeypatch.setattr(remote_images, "_load_cached_remote_image", hold)
        first = asyncio.create_task(remote_images.fetch_remote_mail_image(url))
        await asyncio.wait_for(started.wait(), 2)
        follower = asyncio.create_task(remote_images.fetch_remote_mail_image(url))
        await asyncio.sleep(0)
        follower.cancel()
        with pytest.raises(asyncio.CancelledError):
            await follower
        release.set()
        result = await asyncio.wait_for(first, 2)
        assert result.needs_revalidation and result.body == _png_bytes()

    asyncio.run(exercise())


def test_pruning_preserves_an_image_published_after_the_directory_scan(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    root = tmp_path / "remote-images"
    url = "https://images.example.test/published-during-prune.png"
    _expired_photo(url)
    original_glob = Path.glob
    published = False
    image = BytesIO()
    Image.new("RGB", (3, 3), color=(200, 190, 185)).save(image, format="PNG")

    def interleave_write(path: Path, pattern: str) -> Iterator[Path]:
        nonlocal published
        yield from original_glob(path, pattern)
        if path == root and pattern == "*.bin" and not published:
            # Writer B finishes after A has taken its snapshot of the cache.
            published = True
            remote_image_cache.store_cached_image(
                url,
                body=image.getvalue(),
                content_type="image/png",
                etag='"v2"',
                last_modified="",
                final_url=url,
                now=100,
            )

    monkeypatch.setattr(Path, "glob", interleave_write)
    _expired_photo("https://images.example.test/other.png")
    assert published
    hit = asyncio.run(remote_images._load_cached_remote_image(url, now=101))
    assert hit is not None and hit[1]
    assert hit[0].body == image.getvalue()


def test_reader_keeps_new_validators_when_a_concurrent_refresh_replaces_the_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://images.example.test/change-while-reading.png"
    _expired_photo(url)
    read_bytes = Path.read_bytes
    image = BytesIO()
    Image.new("RGB", (3, 3), color=(120, 10, 5)).save(image, format="PNG")

    def read_during_refresh(path: Path) -> bytes:
        if path.name.startswith(remote_image_cache.cache_key(url)) and path.suffix == ".bin":
            monkeypatch.setattr(Path, "read_bytes", read_bytes)
            remote_image_cache.store_cached_image(
                url,
                body=image.getvalue(),
                content_type="image/png",
                etag='"v2"',
                last_modified="",
                final_url=url,
                now=100,
            )
        return read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", read_during_refresh)
    hit = asyncio.run(remote_images._load_cached_remote_image(url, now=101))
    assert hit is not None and hit[1]
    assert hit[0].body == image.getvalue() and hit[0].etag == '"v2"'


@pytest.mark.parametrize("variant", ["complete", "truncated", "pixel_budget", "frame_budget"])
def test_animated_replacement_requires_all_frames_to_decode_within_budget(
    monkeypatch: pytest.MonkeyPatch, variant: str
) -> None:
    url = "https://images.example.test/banner.gif"
    _expired_photo(url)
    data = BytesIO()
    size = (140, 70)
    Image.new("RGBA", size, (0, 0, 0, 0)).save(
        data,
        format="GIF",
        save_all=True,
        append_images=[Image.new("RGBA", size, (0, 150, 230, 255))],
        loop=0,
        duration=[20, 20000],
        disposal=2,
    )
    body = data.getvalue()
    if variant == "truncated":
        # The first frame still decodes. Only the second frame has missing pixels.
        body = body[:262]
        with Image.open(BytesIO(body)) as decoded:
            decoded.load()
            decoded.seek(1)
            with pytest.raises(OSError):
                decoded.load()
    elif variant == "pixel_budget":
        monkeypatch.setattr(remote_images, "MAX_IMAGE_PIXELS", size[0] * size[1])
    elif variant == "frame_budget":
        monkeypatch.setattr(remote_images, "MAX_REPLACEMENT_FRAMES", 1)

    async def validate(source: str) -> remote_images.ValidatedRemoteImageUrl:
        return _target(source)

    def serve(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, headers={"Content-Type": "image/gif"}, content=body, request=request
        )

    monkeypatch.setattr(remote_images, "_validate_remote_image_url", validate)
    monkeypatch.setattr(remote_images, "_PinnedTransport", lambda _: httpx.MockTransport(serve))
    request = remote_image_routes.RemoteMailImageRequest(url=url)
    response = asyncio.run(remote_image_routes.fetch_remote_image(request))
    assert response.body == _png_bytes()
    assert response.background is not None
    asyncio.run(response.background())
    next_read = asyncio.run(remote_image_routes.fetch_remote_image(request))
    if variant == "complete":
        assert next_read.body == body
        assert next_read.background is None
    else:
        assert next_read.body == _png_bytes()
        assert next_read.background is not None

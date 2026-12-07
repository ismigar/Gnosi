"""Fetch one publicly available PDF referenced by a persisted literature result."""

from __future__ import annotations

import asyncio
import http.client
import ipaddress
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlsplit

import certifi

MAX_PDF_BYTES = 50 * 1024 * 1024
MAX_REDIRECTS = 2
_MAX_SECONDS = 32.0
_REDIRECT = {301, 302, 303, 307, 308}


class LiteraturePdfUnavailable(RuntimeError):
    """Stable failure without reflecting provider URLs, bodies or credentials."""


def result_pdf_url(work: dict[str, object]) -> str | None:
    locations = work.get("locations")
    if not isinstance(locations, list):
        return None
    for location in locations:
        if not isinstance(location, dict) or location.get("is_oa") is False:
            continue
        url = location.get("pdf_url")
        if isinstance(url, str):
            try:
                _validated_url(url)
            except LiteraturePdfUnavailable:
                continue
            return url
    return None


def _validated_url(url: str) -> tuple[str, str]:
    if len(url) > 4000 or not url.isascii() or any(ord(char) <= 32 or ord(char) == 127 for char in url):
        raise LiteraturePdfUnavailable()
    try:
        parsed = urlsplit(url)
        hostname = (parsed.hostname or "").rstrip(".")
        if (
            parsed.scheme != "https"
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port not in (443, None)
            or not re.fullmatch(r"[a-z0-9][a-z0-9.-]*\.[a-z][a-z0-9-]+", hostname)
            or hostname.endswith((".localhost", ".local", ".internal", ".lan", ".home", ".test", ".invalid"))
        ):
            raise LiteraturePdfUnavailable()
        path = parsed.path or "/"
        if not path.startswith("/") or path.startswith("//") or "\\" in path:
            raise LiteraturePdfUnavailable()
        return hostname, f"{path}?{parsed.query}" if parsed.query else path
    except ValueError as error:
        raise LiteraturePdfUnavailable() from error


def _public_addresses(hostname: str) -> tuple[str, ...]:
    addresses = tuple(dict.fromkeys(
        str(item[4][0]) for item in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)
    ))
    if not addresses:
        raise LiteraturePdfUnavailable()
    for value in addresses:
        address = ipaddress.ip_address(value)
        if not address.is_global or address.is_multicast or address.is_reserved:
            raise LiteraturePdfUnavailable()
    return addresses


def _read_pdf(response: http.client.HTTPResponse, deadline: float) -> bytes:
    mime = (response.getheader("Content-Type") or "").split(";", 1)[0].strip().lower()
    coding = (response.getheader("Content-Encoding") or "identity").strip().lower()
    if mime not in {"application/pdf", "application/octet-stream", ""} or coding != "identity":
        raise LiteraturePdfUnavailable()
    length = response.getheader("Content-Length")
    if length is not None and (not length.isdecimal() or int(length) > MAX_PDF_BYTES):
        raise LiteraturePdfUnavailable()
    result = bytearray()
    while True:
        if time.monotonic() > deadline:
            raise LiteraturePdfUnavailable()
        chunk = response.read(64 * 1024)
        if not chunk:
            break
        result.extend(chunk)
        if len(result) > MAX_PDF_BYTES:
            raise LiteraturePdfUnavailable()
        if len(result) >= 5 and not result.startswith(b"%PDF-"):
            raise LiteraturePdfUnavailable()
    if not result.startswith(b"%PDF-") or length is not None and len(result) != int(length):
        raise LiteraturePdfUnavailable()
    return bytes(result)


def _fetch_pdf_hop(hostname: str, path: str, deadline: float) -> bytes | str:
    # Validate all addresses, then connect to one of the checked numeric IPs.
    # Retain the origin hostname for certificate verification and the Host header.
    addresses = _public_addresses(hostname)
    context = ssl.create_default_context(cafile=certifi.where())
    for index, address in enumerate(addresses[:2]):
        remaining = min(8.0, deadline - time.monotonic())
        if remaining <= 0:
            raise LiteraturePdfUnavailable()
        connection = http.client.HTTPConnection(hostname, port=443, timeout=remaining)
        try:
            with socket.create_connection((address, 443), timeout=remaining) as raw:
                with context.wrap_socket(raw, server_hostname=hostname) as tls:
                    connection.sock = tls
                    connection.request("GET", path, headers={
                        "Accept": "application/pdf, application/octet-stream",
                        "Accept-Encoding": "identity",
                        "User-Agent": "Gnosi-Literature",
                        "Connection": "close",
                    })
                    with connection.getresponse() as response:
                        if response.status in _REDIRECT:
                            location = response.getheader("Location")
                            if not location:
                                raise LiteraturePdfUnavailable()
                            return location
                        if response.status != 200:
                            raise LiteraturePdfUnavailable()
                        return _read_pdf(response, deadline)
        except (OSError, http.client.HTTPException):
            if index + 1 == len(addresses[:2]):
                raise
        finally:
            connection.close()
    raise LiteraturePdfUnavailable()


def _download(url: str) -> bytes:
    deadline = time.monotonic() + _MAX_SECONDS
    for _ in range(MAX_REDIRECTS + 1):
        try:
            hostname, path = _validated_url(url)
            result = _fetch_pdf_hop(hostname, path, deadline)
        except (OSError, ValueError, http.client.HTTPException) as error:
            raise LiteraturePdfUnavailable() from error
        if isinstance(result, bytes):
            return result
        url = urljoin(url, result)
    raise LiteraturePdfUnavailable()


async def download_result_pdf(url: str) -> bytes:
    try:
        return await asyncio.wait_for(asyncio.to_thread(_download, url), timeout=_MAX_SECONDS + 2.0)
    except TimeoutError as error:
        raise LiteraturePdfUnavailable() from error

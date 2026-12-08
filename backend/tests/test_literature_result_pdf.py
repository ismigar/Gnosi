from __future__ import annotations

import asyncio
import io
import socket
import time

import pytest

from backend.api import literature_pdf_routes
from backend.domains.literature import result_pdf

PDF = b"%PDF-1.7\nminimal fixture"
URL = "https://example.org/article.pdf"


def test_uses_only_open_direct_pdf_metadata():
    assert result_pdf.result_pdf_url({"locations": [
        {"landing_page_url": URL},
        {"pdf_url": "https://localhost/article.pdf"},
        {"pdf_url": URL, "is_oa": False},
        {"pdf_url": URL, "is_oa": True},
    ]}) == URL
    assert result_pdf.result_pdf_url({"locations": [{"url": URL}]}) is None


def test_rejects_mixed_public_and_nonpublic_dns(monkeypatch):
    def addresses(*args, **kwargs):
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("8.8.8.8", 443)),
            (socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", 443)),
        ]

    monkeypatch.setattr(result_pdf.socket, "getaddrinfo", addresses)
    with pytest.raises(result_pdf.LiteraturePdfUnavailable):
        result_pdf._public_addresses("example.org")


def test_revalidates_redirect_without_fetching_a_blocked_destination(monkeypatch):
    calls = []

    def hop(host, path, deadline):
        calls.append((host, path))
        return "http://localhost/private"

    monkeypatch.setattr(result_pdf, "_fetch_pdf_hop", hop)
    with pytest.raises(result_pdf.LiteraturePdfUnavailable):
        result_pdf._download(URL)
    assert calls == [("example.org", "/article.pdf")]


class FakeResponse(io.BytesIO):
    def __init__(self, value: bytes, headers: dict[str, str]) -> None:
        super().__init__(value)
        self.headers = headers

    def getheader(self, name: str):
        return self.headers.get(name)


def test_checks_pdf_signature_length_and_content_encoding():
    deadline = time.monotonic() + 1
    assert result_pdf._read_pdf(FakeResponse(PDF, {"Content-Type": "application/pdf"}), deadline) == PDF
    for body, headers in [
        (b"<html>not a PDF", {"Content-Type": "application/pdf"}),
        (PDF, {"Content-Type": "text/html"}),
        (PDF, {"Content-Type": "application/pdf", "Content-Encoding": "gzip"}),
        (PDF, {"Content-Length": str(result_pdf.MAX_PDF_BYTES + 1)}),
        (PDF, {"Content-Length": str(len(PDF) + 1)}),
    ]:
        with pytest.raises(result_pdf.LiteraturePdfUnavailable):
            result_pdf._read_pdf(FakeResponse(body, headers), deadline)


def test_route_downloads_link_from_the_exact_saved_result(monkeypatch):
    from types import SimpleNamespace

    checked = []

    def get_search_result(vault_path, search_id, result_id):
        checked.append((vault_path, search_id, result_id))
        return {"locations": [{"pdf_url": URL, "is_oa": True}]}

    async def download(url):
        assert url == URL
        return PDF

    monkeypatch.setattr(literature_pdf_routes.literature_service, "get_search_result", get_search_result)
    monkeypatch.setattr(literature_pdf_routes, "download_result_pdf", download)
    response = asyncio.run(literature_pdf_routes.get_result_pdf("saved", "result", SimpleNamespace(vault_path="/fixture")))
    assert checked == [("/fixture", "saved", "result")]
    assert response.body == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["cache-control"] == "no-store"

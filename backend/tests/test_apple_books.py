"""Synthetic local EPUB reader fixtures."""
import io
import zipfile
from pathlib import Path

from PIL import Image

from backend.domains.vault.citations import apple_books as library


def package(path: Path) -> None:
    (path / "META-INF").mkdir(parents=True)
    (path / "mimetype").write_text("application/epub+zip")
    (path / "META-INF/container.xml").write_text('<container><rootfile full-path="package.opf"/></container>')
    (path / "package.opf").write_text(
        '<package><metadata><title>La plaça</title><creator>A Writer</creator>'
        '<identifier>urn:isbn:9780306406157</identifier></metadata>'
        '<manifest><item id="cover" href="cover.png" media-type="image/png"/></manifest></package>')
    (path / "page.html").write_text("<p>Test chapter</p>")
    (path / "iTunesMetadata.plist").write_text("private")
    Image.new("RGB", (4, 6)).save(path / "cover.png")


def test_package_copy_and_protected_content(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "ROOT", tmp_path)
    path = tmp_path / "example.epub"
    package(path)
    (tmp_path / "link.pdf").symlink_to(path / "page.html")
    [(source, member)] = library.inventory().items()
    book = library.inspect_book(source, member, copy=True, cover=True)
    assert book.cover and book.content and book.author == "A Writer"
    with zipfile.ZipFile(io.BytesIO(book.content)) as archive:
        assert archive.namelist()[0] == "mimetype"
        assert archive.read("page.html") == b"<p>Test chapter</p>"
        assert "iTunesMetadata.plist" not in archive.namelist()
    (path / "META-INF/encryption.xml").write_text('<encryption><CipherReference URI="page.html"/></encryption>')
    restricted = library.inspect_book(source, member, copy=True)
    assert restricted.status == "protected" and restricted.content is None
    (path / "alias").symlink_to(tmp_path)
    assert library.inspect_book(source, member, copy=True).status == "unavailable"

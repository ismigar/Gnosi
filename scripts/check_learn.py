"""Validate the help catalog, translation structure and local Markdown links."""

from __future__ import annotations

from html.parser import HTMLParser
import json
from pathlib import Path
import re

from markdown import Markdown
import yaml

ROOT = Path(__file__).resolve().parents[1]


class RenderedIds(HTMLParser):
    """Include actual anchors on code blocks without interpreting their text."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)


def rendered_ids(path: Path) -> set[str]:
    renderer = Markdown(extensions=["toc", "tables", "fenced_code", "attr_list", "md_in_html"])
    parser = RenderedIds()
    parser.feed(renderer.convert(path.read_text()))
    parser.close()
    return parser.ids


def guide_prose(path: Path, errors: list[str]) -> str:
    """Remove only examples recognized by the manual's Markdown renderer."""
    renderer = Markdown(extensions=["fenced_code", "attr_list"])
    lines = path.read_text().split("\n")
    for step in ("normalize_whitespace", "fenced_code_block"):
        lines = renderer.preprocessors[step].run(lines)
    if any(line.startswith(("```", "~~~")) for line in lines):
        errors.append(f"{path}: invalid or unclosed fenced example")
    return "\n".join(lines)


def validate(root: Path = ROOT) -> list[str]:
    catalog = json.loads((root / "desktop/help-links.json").read_text())
    expected = {"index", *catalog["topics"]}
    errors: list[str] = []
    required = {"before-you-begin", "steps", "expected-result", "troubleshooting", "related-guides"}
    structures: dict[str, tuple[list[str], int]] = {}
    for locale in catalog["locales"]:
        folder = root / "docs/learn" / locale
        found = {path.stem for path in folder.glob("*.md")}
        if found != expected:
            errors.append(f"{locale}: missing/extra articles {found ^ expected}")
        for path in folder.glob("*.md"):
            content = guide_prose(path, errors)
            headings = re.findall(r"^#{2,6} .+$", content, re.MULTILINE)
            anchors = [
                match[1] for heading in headings
                if (match := re.search(r"\{#([a-z0-9-]+)\}$", heading))
            ]
            aliases = re.findall(r'<span id="([^"]+)" data-learn-alias', content)
            if len(headings) != len(anchors) or len(set(anchors + aliases)) != len(anchors + aliases):
                errors.append(f"{path}: missing or duplicate section identifier")
            steps = len(re.findall(r"^\d+\. ", content, re.MULTILINE))
            structure = (anchors, steps)
            previous = structures.setdefault(path.stem, structure)
            if previous != structure:
                errors.append(f"{path}: translated sections or steps differ")
            if path.stem != "index" and (steps < 4 or not required.issubset(anchors)):
                errors.append(f"{path}: incomplete guide")
            for target in re.findall(r"\]\(([^)]+)\)", content):
                if "://" in target:
                    continue
                filename, _, fragment = target.partition("#")
                destination = path.parent / filename if filename else path
                if not destination.is_file():
                    errors.append(f"{path}: missing link {target}")
                elif fragment and fragment not in rendered_ids(destination):
                    errors.append(f"{path}: missing anchor {target}")
        config_name = "mkdocs-learn.yml" if locale == "en" else f"mkdocs-learn-{locale}.yml"
        config = yaml.safe_load((root / config_name).read_text())
        suffix = "" if locale == "en" else f"{locale}/"
        if config["site_url"] != catalog["origin"] + catalog["learnPath"] + suffix:
            errors.append(f"{locale}: public URL differs from app catalog")
        if config["docs_dir"] != f"docs/learn/{locale}":
            errors.append(f"{locale}: wrong source directory")
        if config["site_dir"] != f"site/learn/{suffix}":
            errors.append(f"{locale}: unsafe output directory")
        if {"search": {"lang": "en" if locale == "ca" else locale}} not in config["plugins"]:
            errors.append(f"{locale}: missing localized search")
    if (set(catalog["sections"].values()) | set(catalog["knowledgeSections"].values())) - set(catalog["topics"]):
        errors.append("App contextual links refer to missing topics")
    return errors


if __name__ == "__main__":
    failures = validate()
    if failures:
        raise SystemExit("\n".join(failures))
    print("Help: verified article sets, locale parity, stable sections and local links")

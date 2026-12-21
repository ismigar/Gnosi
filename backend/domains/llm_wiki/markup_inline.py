"""Preserve mathematical operators and non-text alternatives before collecting blocks."""
from __future__ import annotations

from typing import Any


def _script(value: str, high: bool) -> str:
    digits = "0123456789+-=()"
    if value and all(c in digits for c in value):
        return value.translate(str.maketrans(digits, "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾" if high else "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎"))
    return ("^" if high else "_") + "(" + value + ")"


def _math(node: Any) -> str:
    tag = node.name
    if tag in {"mn", "mi", "mo", "mtext"}:
        value = str(node.get_text(strip=True))
        if not value:
            raise ValueError("Empty mathematical token")
        return value
    children = node.find_all(recursive=False)
    if any(isinstance(c, str) and c.strip() for c in node.children):
        raise ValueError("Unexpected unwrapped MathML text")
    if tag == "semantics" and children:
        return _math(children[0])
    args = [_math(c) for c in children]
    if tag in {"math", "mrow", "mstyle"} and args:
        return " ".join(args)
    if tag == "msqrt" and args:
        return "√(" + " ".join(args) + ")"
    if tag == "mfrac" and len(args) == 2:
        left, right = (v if v.isdecimal() else f"({v})" for v in args)
        return f"{left}/{right}"
    if tag in {"msup", "msub"} and len(args) == 2:
        base = f"({args[0]})" if any(c in args[0] for c in " /") else args[0]
        return base + _script(args[1], tag == "msup")
    raise ValueError("Unsupported MathML")


def preserve_inline(soup: Any) -> None:
    for node in soup.find_all("svg"):
        if node.parent and node.get("aria-hidden") != "true":
            label = node.get_text(" ", strip=True) or node.get("aria-label") or ""
            node.replace_with(f" [SVG] {label} ")
        elif node.parent:
            node.decompose()
    for node in soup.find_all("math"):
        if not node.parent:
            continue
        try:
            expression = _math(node)
        except (ValueError, RecursionError):
            expression = node.get("alttext") or node.get("aria-label") or "[MathML]"
        following = str(node.next_sibling or "")
        suffix = "" if following and following[:1] in ".,;:!?)]}" else " "
        node.replace_with(" " + expression + suffix)
    for node in soup.find_all("br"):
        node.replace_with(" ")
    for node in reversed(soup.find_all(["sup", "sub"])):
        anchor = node.find("a", href=True) or node.find_parent("a", href=True)
        if node.name == "sup" and anchor and str(anchor["href"]).startswith("#"):
            node.replace_with(f" [note {node.get_text(strip=True)} {anchor['href']}] ")
        else:
            node.replace_with(_script(node.get_text(strip=True), node.name == "sup"))
    _images(soup)
    # Merge only adjacent strings inside cells before table text is joined.
    for cell in soup.find_all(["td", "th", "caption"]):
        cell.smooth()


def _images(soup: Any) -> None:
    for number, node in enumerate(soup.find_all("img"), 1):
        alt = " ".join(str(node.get("alt") or "").split())
        if (not alt and node.has_attr("alt")) or node.get("role") in {"none", "presentation"} or node.get("aria-hidden") == "true":
            continue
        if not alt:
            alt = node.get("aria-label") or f"[Image {number}]"
        figure = node.find_parent("figure")
        caption = figure.find("figcaption") if figure else None
        if caption and caption.get_text(" ", strip=True).casefold().rstrip(".") == alt.casefold().rstrip("."):
            continue
        if node.parent.name in {"figure", "body", "div", "section", "article", "[document]"}:
            node.name = "image-alt"
            node.attrs = {"position": number}
            node.string = alt
        else:
            node.replace_with(" " + alt + " ")

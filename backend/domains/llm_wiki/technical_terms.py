"""Case-sensitive retrieval keys for formulas and unit symbols. Never edit quotations."""
from __future__ import annotations

import re

_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")
_SHORT = {"adn", "arn", "dna", "rna", "pib", "ia", "ai", "gdp"}
_ELEMENTS = (
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr "
    "Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm "
    "Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No "
    "Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og"
)
_FORMULA = re.compile(r"(?:(?:" + "|".join(_ELEMENTS.split()) + r")\d*)+")
_UNIT = re.compile(r"(?:da|[qryzafpnµμmcdhkMGTPEZYRQ])?(?:m|g|s|A|K|mol|cd|Hz|N|Pa|J|W|C|V|F|Ω|S|Wb|T|H|Bq|Gy|Sv|L|Wh|eV|B|bit)")


def _symbol(word: str) -> bool:
    return len(word) >= 2 and (word == "pH" or bool(_UNIT.fullmatch(word) or _FORMULA.fullmatch(word)))


_MEASURE = re.compile(r"(?<!\w)([+−-]?\d+(?:[.,]\d+)*(?:[eE][+−-]?\d+)?)\s*(" + _UNIT.pattern + r")(?!\w)")


def _measurements(text: str) -> set[str]:
    return {term for value, unit in _MEASURE.findall(text) for term in (unit, value + unit)}


_AMBIGUOUS = {"He", "La", "Es", "In", "As", "At", "Si", "Se", "Al", "No", "Be", "Ne", "Ce", "Ni", "Te"}
_CHEMICAL = re.compile(
    r"\b(?:atom\w*|àtom\w*|ion\w*|element\w*|is[oòó]top\w*|gas\w*|h[eéè]li\w*|noble\w*|"
    r"molar|chemic\w*|qu[ií]mi\w*|mass\w*|símbol\w*|symbol\w*)\b", re.I
)


def _words(text: str) -> list[str]:
    """Suppress sentence-initial function words only with evidence of ordinary prose."""
    result = []
    for clause in re.split(r"[.!?;\n]+", text.translate(_DIGITS)):
        words = re.findall(r"[^\W_]+", clause)
        if (len(words) > 1 and words[0] in _AMBIGUOUS and words[1].islower()
                and not _CHEMICAL.search(clause) and not any(_symbol(w) for w in words[1:])):
            words = words[1:]
        result.extend(words)
    return result


def symbols(text: str) -> set[str]:
    words = _words(text)
    result = {word for word in words if _symbol(word)}
    # Retain exact value–unit bindings, including prefixes, even when both units appear elsewhere.
    return result | _measurements(text)


def retrieval_terms(text: str) -> set[str]:
    result = _measurements(text)
    # Consume the complete measurement before case folding ordinary words.
    for word in _words(_MEASURE.sub(" ", text)):
        lower = word.casefold()
        if lower in _SHORT:
            result.add(lower)
        elif _symbol(word):
            result.add(word)
        elif len(word) > 3:
            result.add(lower)
        elif len(word) >= 2 and (word.isupper() or (any(c.isalpha() for c in word)
                                                    and any(c.isdigit() for c in word))):
            result.add(word)
    return result

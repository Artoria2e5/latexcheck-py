from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, List, Sequence, Tuple

from .diagnostics import Diagnostic


@dataclass(frozen=True)
class Fix:
    start: int
    end: int
    replacement: str
    code: str
    priority: int = 0


_OPERATORS = (
    "cos|csc|exp|ker|limsup|max|min|sinh|arcsin|cosh|deg|gcd|lg|ln|Pr|sup|"
    "arctan|cot|det|hom|lim|log|sec|tan|arg|coth|dim|liminf|sin|tanh"
)
_RE_OPERATOR = re.compile(r"(?<![\\A-Za-z])(" + _OPERATORS + r")(?![a-z])", re.IGNORECASE)
_OPERATOR_NAMES = {name.lower(): name for name in _OPERATORS.split("|")}
_RE_WORD = re.compile(r"(?<![\\A-Za-z])([a-z]{4,}|bad)(?![a-z])", re.IGNORECASE)
_RE_FONT = re.compile(r"\\(rm|bf|sf|it)(?![a-z])")
_RE_NOT_EQUAL = re.compile(r"\\not\s*=\s*")
_RE_NOT_IN = re.compile(r"\\not\s*\\in(?![a-z])")

_LOW_LEVEL_FONTS = {"rm": "mathrm", "bf": "mathbf", "sf": "mathsf", "it": "mathit"}
_GREEK_COMMANDS = {
    "alpha", "beta", "gamma", "delta", "epsilon", "zeta", "eta", "theta", "iota", "kappa",
    "lambda", "mu", "nu", "xi", "omicron", "pi", "rho", "sigma", "tau", "upsilon", "phi",
    "chi", "psi", "omega", "varepsilon", "vartheta", "varphi", "varrho", "varsigma", "varpi",
    "Gamma", "Delta", "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega",
}
_PROSE_WORDS = {
    "and", "are", "as", "at", "be", "by", "for", "from", "if", "images", "in", "is", "of",
    "on", "or", "otherwise", "point", "floating", "the", "this", "that", "to", "where", "with",
}
_MARKUP_ENTITIES = {
    r"\leftrightarrow": "&harr;",
    r"\rightarrow": "&rarr;",
    r"\leftarrow": "&larr;",
    r"\uparrow": "&uarr;",
    r"\downarrow": "&darr;",
}


def _add(fixes: List[Fix], start: int, end: int, replacement: str, code: str, priority: int = 0) -> None:
    fixes.append(Fix(start, end, replacement, code, priority))


def _command(name: str, source: str, end: int) -> str:
    replacement = "\\" + name
    if end < len(source) and source[end].isalpha():
        replacement += " "
    return replacement


def _fix_mult_star(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    if not diagnostic.in_math:
        return
    for match in re.finditer(r"\*", source[start:end]):
        _add(fixes, start + match.start(), start + match.end(), _command("cdot", source, start + match.end()), diagnostic.code, 20)


def _fix_operator(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    for match in _RE_OPERATOR.finditer(source[start:end]):
        name = _OPERATOR_NAMES.get(match.group(1).lower(), match.group(1).lower())
        _add(fixes, start + match.start(), start + match.end(), _command(name, source, start + match.end()), diagnostic.code, 30)


def _fix_word(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    if not diagnostic.in_math:
        return
    for match in _RE_WORD.finditer(source[start:end]):
        word = match.group(1)
        lower = word.lower()
        if lower in _PROSE_WORDS:
            continue
        if word.islower() and lower in _GREEK_COMMANDS:
            replacement = _command(lower, source, start + match.end())
        elif word in _GREEK_COMMANDS:
            replacement = _command(word, source, start + match.end())
        else:
            replacement = "\\mathit{" + word + "}"
        _add(fixes, start + match.start(), start + match.end(), replacement, diagnostic.code, 10)


def _fix_mbox(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    match = re.search(r"\\(?:mbox|hbox)(?![a-z])", source[start:end])
    if match:
        _add(fixes, start + match.start(), start + match.end(), r"\text", diagnostic.code, 20)


def _fix_low_level_font(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    for match in _RE_FONT.finditer(source[start:end]):
        _add(
            fixes,
            start + match.start(),
            start + match.end(),
            "\\" + _LOW_LEVEL_FONTS[match.group(1)],
            diagnostic.code,
            20,
        )


def _fix_textit(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    match = re.search(r"\\textit(?![a-z])", source[start:end])
    if match:
        _add(fixes, start + match.start(), start + match.end(), r"\emph", diagnostic.code, 20)


def _fix_le(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    for match in re.finditer(">=|<=", source[start:end]):
        name = "ge" if match.group(0) == ">=" else "le"
        _add(fixes, start + match.start(), start + match.end(), _command(name, source, start + match.end()), diagnostic.code, 20)


def _fix_not(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix]) -> None:
    match = _RE_NOT_EQUAL.match(source, start)
    if match:
        _add(fixes, start, match.end(), _command("ne", source, match.end()), diagnostic.code, 30)
        return
    match = _RE_NOT_IN.match(source, start)
    if match:
        _add(fixes, start, match.end(), _command("notin", source, match.end()), diagnostic.code, 30)


def _markup_entity(body: str):
    entity = _MARKUP_ENTITIES.get(body)
    if entity:
        return entity
    if body.startswith("\\") and body[1:] in _GREEK_COMMANDS:
        return f"&{body[1:]};"
    return None


def _fix_unnecessary_math(
    source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix], fmt: str
) -> None:
    if fmt == "tex" or diagnostic.span is None:
        return
    span = diagnostic.span
    if getattr(span, "mode", None) != "inline":
        return
    body = source[span.body_start : span.body_end].strip()
    if "\n" in body:
        return
    entity = _markup_entity(body)
    if entity:
        _add(fixes, span.start, span.end, entity, diagnostic.code, 40)


def _fix_ellipsis(source: str, diagnostic: Diagnostic, start: int, end: int, fixes: List[Fix], fmt: str) -> None:
    for match in re.finditer(r"\.\.\.", source[start:end]):
        if diagnostic.in_math or fmt == "tex":
            replacement = _command("ldots", source, start + match.end())
        elif fmt == "doxygen":
            replacement = "&hellip;"
        else:
            replacement = "…"
        _add(fixes, start + match.start(), start + match.end(), replacement, diagnostic.code, 10)


def suggest_fixes(source: str, diagnostics: Iterable[Diagnostic], fmt: str = "tex") -> List[Fix]:
    fixes: List[Fix] = []
    for diagnostic in diagnostics:
        if diagnostic.start is None:
            continue
        start = max(0, diagnostic.start)
        end = min(len(source), diagnostic.end if diagnostic.end is not None else diagnostic.start)
        if end < start:
            continue
        code = diagnostic.code
        if code == "MULTIPLICATION_SIGN":
            _fix_mult_star(source, diagnostic, start, end, fixes)
        elif code == "BACKSLASH_NEEDED":
            _fix_operator(source, diagnostic, start, end, fixes)
        elif code == "TEXT_IN_MATH_MODE":
            _fix_word(source, diagnostic, start, end, fixes)
        elif code == "REPLACE_MBOX_WITH_TEXT":
            _fix_mbox(source, diagnostic, start, end, fixes)
        elif code == "LOW_LEVEL_FONT_COMMANDS":
            _fix_low_level_font(source, diagnostic, start, end, fixes)
        elif code == "ITALIC_INSTEAD_OF_EMPH":
            _fix_textit(source, diagnostic, start, end, fixes)
        elif code == "LE_AS_SINGLE_COMMAND":
            _fix_le(source, diagnostic, start, end, fixes)
        elif code == "INCORPORATE_NOT":
            _fix_not(source, diagnostic, start, end, fixes)
        elif code == "UNNECESSARY_MATH_MODE":
            _fix_unnecessary_math(source, diagnostic, start, end, fixes, fmt)
        elif code == "ELLIPSIS_LDOTS":
            _fix_ellipsis(source, diagnostic, start, end, fixes, fmt)
    return fixes


def apply_fixes(source: str, fixes: Sequence[Fix]) -> Tuple[str, List[Fix], List[Fix]]:
    valid: List[Fix] = []
    seen = set()
    for fix in fixes:
        start = max(0, min(len(source), fix.start))
        end = max(start, min(len(source), fix.end))
        if start == end and not fix.replacement:
            continue
        key = (start, end, fix.replacement, fix.code)
        if key in seen:
            continue
        seen.add(key)
        valid.append(Fix(start, end, fix.replacement, fix.code, fix.priority))

    valid.sort(key=lambda fix: (fix.start, -(fix.end - fix.start), -fix.priority))
    chosen: List[Fix] = []
    skipped: List[Fix] = []
    last_end = -1
    for fix in valid:
        if fix.start < last_end:
            skipped.append(fix)
            continue
        chosen.append(fix)
        last_end = fix.end

    result = source
    for fix in reversed(chosen):
        result = result[: fix.start] + fix.replacement + result[fix.end :]
    return result, chosen, skipped


def fix_source(source: str, diagnostics: Iterable[Diagnostic], fmt: str = "tex") -> Tuple[str, List[Fix], List[Fix]]:
    return apply_fixes(source, suggest_fixes(source, diagnostics, fmt))

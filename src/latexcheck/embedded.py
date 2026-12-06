from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

import jsonc

from .diagnostics import Diagnostic, diagnostics_to_positions
from .helpers import SupportedLanguages


@dataclass(frozen=True)
class MathRule:
    prefix: str
    suffix: str
    mode: str = "inline"
    line_prefix: Optional[str] = None
    infer_line_prefix: bool = False


@dataclass(frozen=True)
class MathSpan:
    start: int
    end: int
    body_start: int
    body_end: int
    mode: str
    line_prefix: Optional[str] = None


@dataclass
class EmbeddedFormat:
    name: str
    rules: List[MathRule]
    extensions: List[str] = field(default_factory=list)


BUILTIN_FORMATS: Dict[str, EmbeddedFormat] = {
    "markdown": EmbeddedFormat(
        name="markdown",
        rules=[MathRule("$$", "$$", "display"), MathRule("$", "$", "inline")],
    ),
    "doxygen": EmbeddedFormat(
        name="doxygen",
        rules=[
            MathRule(r"\f[", r"\f]", "display", infer_line_prefix=True),
            MathRule(r"\f$", r"\f$", "inline", infer_line_prefix=True),
        ],
    ),
}


def _normalize_mode(mode: str) -> str:
    if mode in ("inline", "math-inline"):
        return "inline"
    if mode in ("display", "math-display"):
        return "display"
    raise ValueError(f"unknown math mode: {mode!r}")


def _parse_rule(raw) -> MathRule:
    if not isinstance(raw, dict):
        raise ValueError("each rule must be an object")
    prefix = raw.get("prefix")
    suffix = raw.get("suffix")
    if not isinstance(prefix, str) or not prefix:
        raise ValueError("rule prefix must be a non-empty string")
    if not isinstance(suffix, str) or not suffix:
        raise ValueError("rule suffix must be a non-empty string")
    line_prefix = raw.get("line_prefix")
    if line_prefix is not None and not isinstance(line_prefix, str):
        raise ValueError("rule line_prefix must be a string")
    infer_line_prefix = raw.get("infer_line_prefix", False)
    if not isinstance(infer_line_prefix, bool):
        raise ValueError("rule infer_line_prefix must be a boolean")
    return MathRule(
        prefix=prefix,
        suffix=suffix,
        mode=_normalize_mode(raw.get("mode", "inline")),
        line_prefix=line_prefix or None,
        infer_line_prefix=infer_line_prefix,
    )


def load_jsonc(path: str):
    """Read a JSON with Comments file, dropping comments and trailing commas."""
    with open(path, mode="r", encoding="utf-8") as infile:
        return jsonc.load(infile)


def load_formats(path: str) -> Dict[str, EmbeddedFormat]:
    data = load_jsonc(path)
    if isinstance(data, dict):
        raw_formats = data.get("formats", [])
    elif isinstance(data, list):
        raw_formats = data
    else:
        raise ValueError("config must be a JSON with Comments object or array")
    if not isinstance(raw_formats, list):
        raise ValueError("formats must be an array")

    formats: Dict[str, EmbeddedFormat] = {}
    for raw in raw_formats:
        if not isinstance(raw, dict):
            raise ValueError("each format must be an object")
        name = raw.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("each format needs a non-empty name")
        if name in BUILTIN_FORMATS or name == "tex":
            raise ValueError(f"format name {name!r} is reserved")
        raw_rules = raw.get("rules")
        if not isinstance(raw_rules, list) or not raw_rules:
            raise ValueError(f"format {name!r} needs a non-empty rules list")
        extensions = raw.get("extensions", [])
        if not isinstance(extensions, list) or not all(isinstance(ext, str) and ext for ext in extensions):
            raise ValueError(f"format {name!r} extensions must be strings")
        formats[name] = EmbeddedFormat(
            name=name,
            rules=[_parse_rule(rule) for rule in raw_rules],
            extensions=list(extensions),
        )
    return formats


def resolve_format(
    filename: str, format_name: Optional[str], config_formats: Dict[str, EmbeddedFormat]
) -> Tuple[str, Optional[List[MathRule]]]:
    if format_name:
        if format_name == "tex":
            return "tex", None
        if format_name in BUILTIN_FORMATS:
            return format_name, BUILTIN_FORMATS[format_name].rules
        if format_name in config_formats:
            return format_name, config_formats[format_name].rules
        raise ValueError(f"unknown format: {format_name!r}")

    for name, fmt in config_formats.items():
        for extension in fmt.extensions:
            if filename.lower().endswith(extension.lower()):
                return name, fmt.rules
    return "tex", None


def resolve_rules(
    filename: str, format_name: Optional[str], config_formats: Dict[str, EmbeddedFormat]
) -> Optional[List[MathRule]]:
    return resolve_format(filename, format_name, config_formats)[1]


def extract_math(source: str, rules: Iterable[MathRule]) -> List[MathSpan]:
    candidates: List[MathSpan] = []
    for rule in rules:
        cursor = 0
        while True:
            start = source.find(rule.prefix, cursor)
            if start < 0:
                break
            body_start = start + len(rule.prefix)
            body_end = source.find(rule.suffix, body_start)
            if body_end < 0:
                break
            if source[body_start:body_end].strip():
                line_prefix = rule.line_prefix
                if line_prefix is None and rule.infer_line_prefix:
                    line_start = source.rfind("\n", 0, start) + 1
                    before = source[line_start:start]
                    match = re.match(r"^[ \t]*(/\*\*|/\*!|\*|///|//!|//)[ \t]*", before)
                    if match:
                        marker = "*" if match.group(1) in ("/**", "/*!") else match.group(1)
                        line_prefix = r"^[ \t]*" + re.escape(marker) + r"[ \t]*"
                candidates.append(
                    MathSpan(
                        start,
                        body_end + len(rule.suffix),
                        body_start,
                        body_end,
                        rule.mode,
                        line_prefix,
                    )
                )
            cursor = start + 1

    candidates.sort(key=lambda span: (span.start, -(span.end - span.start)))
    spans: List[MathSpan] = []
    last_end = -1
    for span in candidates:
        if span.start >= last_end:
            spans.append(span)
            last_end = span.end
    return spans


def _strip_line_prefixes(body: str, base: int, pattern: Optional[str]):
    if not pattern:
        return body, None
    regex = re.compile(pattern)
    chars = []
    offsets = []
    for lineno, line in enumerate(body.splitlines(keepends=True)):
        start = 0
        if lineno:
            match = regex.match(line)
            if match:
                start = match.end()
        for index in range(start, len(line)):
            chars.append(line[index])
            offsets.append(base + index)
    return "".join(chars), offsets


def _map_position(position: int, span: MathSpan, wrapper_length: int, body_offsets=None) -> int:
    if position < wrapper_length:
        mapped = span.start + position
    else:
        body_index = position - wrapper_length
        if body_offsets is not None:
            if body_index < len(body_offsets):
                return body_offsets[body_index]
            return span.body_end
        mapped = span.body_start + body_index
    return max(span.start, min(mapped, span.end))


def collect_diagnostics_embedded(
    source: str,
    rules: Iterable[MathRule],
    language: SupportedLanguages = SupportedLanguages.EN,
) -> List[Diagnostic]:
    from . import collect_diagnostics

    diagnostics: List[Diagnostic] = []
    for span in extract_math(source, rules):
        body, body_offsets = _strip_line_prefixes(
            source[span.body_start : span.body_end], span.body_start, span.line_prefix
        )
        if span.mode == "display":
            fragment = "\\[" + body + "\\]"
            wrapper_length = 2
        else:
            fragment = "$" + body + "$"
            wrapper_length = 1

        try:
            fragment_diagnostics = collect_diagnostics(fragment, language=language)
        except Exception:
            fragment_diagnostics = [Diagnostic("PARSE_ERROR", 0, 0)]

        for diagnostic in fragment_diagnostics:
            if diagnostic.start is None:
                if diagnostic.code == "PARSE_ERROR":
                    diagnostics.append(
                        Diagnostic(
                            diagnostic.code,
                            span.start,
                            span.start,
                            in_math=True,
                            display_math=span.mode == "display",
                            span=span,
                        )
                    )
                continue
            start = _map_position(diagnostic.start, span, wrapper_length, body_offsets)
            end = _map_position(
                diagnostic.end if diagnostic.end is not None else diagnostic.start,
                span,
                wrapper_length,
                body_offsets,
            )
            diagnostics.append(
                Diagnostic(
                    diagnostic.code,
                    start,
                    max(start, end),
                    in_math=True,
                    display_math=span.mode == "display" or diagnostic.display_math,
                    span=span,
                )
            )
    return diagnostics


def perform_checks_embedded(
    source: str,
    rules: Iterable[MathRule],
    language: SupportedLanguages = SupportedLanguages.EN,
):
    return diagnostics_to_positions(collect_diagnostics_embedded(source, rules, language=language))

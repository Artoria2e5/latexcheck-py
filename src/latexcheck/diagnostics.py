from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional


@dataclass(frozen=True)
class Diagnostic:
    code: str
    start: Optional[int] = None
    end: Optional[int] = None
    in_math: bool = False
    display_math: bool = False
    span: Optional[object] = None


def diagnostics_to_positions(diagnostics: Iterable[Diagnostic]):
    errors = {}
    for diagnostic in diagnostics:
        positions = errors.setdefault(diagnostic.code, [])
        if diagnostic.start is not None:
            positions.append(diagnostic.start)
    for code in list(errors):
        errors[code] = list(dict.fromkeys(sorted(errors[code])))
        if not errors[code]:
            del errors[code]
    return errors

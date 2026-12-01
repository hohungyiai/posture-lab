"""Banned terms from docs/spec/NEVER_CLAIM.md, and the scanner used by
tests/test_copy_rules.py.

Scanned: every string literal in backend/records (not docstrings, not tests),
and string literals and JSX text in frontend/src once it exists. Export
templates added later must be added to SCAN_TARGETS.

A hit is either fixed, or listed in ALLOWED_PHRASES with the reason. Allowed
phrases are removed from the text before the banned terms are searched, so
"raw model score" is fine but "score" on its own is not.

Convention that follows from the N3 patterns: shares (for example check 6.4,
frames with the subject detected) are shown as counts, "312 of 372 frames",
never as a percentage, and positions are never given in pixels in UI text.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BANNED: dict[str, list[str]] = {
    "N1 scores, grades, verdicts": [
        r"scores?", r"scored", r"scoring", r"grades?", r"graded", r"ratings?", r"rated", r"rank(?:ed|ing|s)?",
        r"percentage", r"stars?", r"traffic light", r"pass/fail", r"passed", r"good", r"bad", r"correct",
        r"incorrect", r"ideal", r"optimal", r"improved?", r"improvement", r"better", r"worse",
    ],
    "N2 technique, performance, weapons": [
        r"weapons?", r"guns?", r"rifles?", r"pistols?", r"firearms?", r"shooting", r"shooter",
        r"trigger", r"aiming", r"stance", r"technique", r"performance", r"recommend\w*",
        r"optimi[sz]\w*", r"prescri\w*", r"corrective",
    ],
    "N3 accuracy figures": [
        r"accura\w*", r"precise\w*", r"precision", r"lab-grade", r"clinical-grade", r"millimet\w*",
        r"validated", r"certified", r"\d+(?:\.\d+)?\s?(?:mm|cm|°|deg\w*|px|pixels?)",
        r"\d+(?:\.\d+)?\s?%",
    ],
    "N4 small changes": [r"subtle", r"minute changes?", r"small changes?", r"drift", r"sway", r"fatigue\w*"],
    "N5 judgemental differences": [
        r"deviation\w*", r"errors?", r"erroneous", r"faults?", r"faulty", r"mistakes?", r"wrong", r"should",
    ],
    "N6 estimated 3D": [
        r"measured", r"actual", r"real 3d", r"true 3d", r"depth measurement", r"confidence",
        r"certainty", r"probability", r"(?<!estimated )reconstruction",
    ],
    "N7 beyond visible geometry": [
        r"diagnos\w*", r"injur\w*", r"force", r"load", r"muscle\w*", r"balance", r"weight distribution",
        r"cent(?:re|er) of (?:pressure|mass)",
    ],
    "N10 mode and consent wording": [r"consented", r"athlete'?s? (?:own )?consent(?! .*not)"],
    "N11 novelty and compliance": [
        r"novel", r"first of its kind", r"compliant", r"compliance", r"legally reviewed", r"more useful",
    ],
}

# phrase (lower case) -> why it is allowed
ALLOWED_PHRASES: dict[str, str] = {
    "raw model score": "N6 requires model scores to be labelled exactly this way",
    "not a validated measurement": "check 12.6 requires this disclaimer",
    "not a validated threshold": "check 6.4 requires every cut-off to be labelled this way",
    "athlete's own consent": (
        "used only in the Research level reason, saying Research needs it and this "
        "prototype does not have it (N10 forbids claiming it, not naming its absence)"
    ),
}


@dataclass(frozen=True)
class Hit:
    where: str
    rule: str
    term: str
    text: str


def _python_strings(path: Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(), filename=str(path))
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                docstrings.add(id(body[0].value))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            out.append((node.lineno, node.value))
    return out


_TS_STRING = re.compile(r"""(['"`])((?:\\.|(?!\1).)*)\1""", re.S)
_JSX_TEXT = re.compile(r">([^<>{}]+)<")
_TS_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def _frontend_strings(path: Path) -> list[tuple[int, str]]:
    src = _TS_COMMENT.sub(lambda m: "\n" * m.group(0).count("\n"), path.read_text())
    out = []
    for rx in (_TS_STRING, _JSX_TEXT):
        for m in rx.finditer(src):
            text = m.group(2) if rx is _TS_STRING else m.group(1)
            if text.strip():
                out.append((src.count("\n", 0, m.start()) + 1, text))
    return out


def _is_identifier_like(text: str) -> bool:
    """Keys, enum values and import paths are not user-facing sentences."""
    return re.fullmatch(r"[A-Za-z0-9_./@:\-]*", text) is not None and " " not in text


def check_text(where: str, text: str) -> list[Hit]:
    lowered = text.lower()
    for phrase in ALLOWED_PHRASES:
        lowered = lowered.replace(phrase, " ")
    hits = []
    for rule, terms in BANNED.items():
        for term in terms:
            if re.search(rf"(?<!\w){term}(?!\w)", lowered):
                hits.append(Hit(where, rule, term, text))
    return hits


SCAN_TARGETS = [
    ("backend/records", "*.py", _python_strings),
    ("frontend/src", "*.ts", _frontend_strings),
    ("frontend/src", "*.tsx", _frontend_strings),
]


def scan(root: Path = ROOT) -> list[Hit]:
    hits: list[Hit] = []
    for folder, pattern, reader in SCAN_TARGETS:
        base = root / folder
        if not base.exists():
            continue
        for path in sorted(base.rglob(pattern)):
            rel = path.relative_to(root)
            if "tests" in rel.parts or "node_modules" in rel.parts or path.name.endswith((".test.ts", ".test.tsx")):
                continue
            for line, text in reader(path):
                if _is_identifier_like(text):
                    continue
                hits.extend(check_text(f"{rel}:{line}", text))
    return hits

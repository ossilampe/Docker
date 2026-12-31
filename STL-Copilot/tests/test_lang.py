"""Jede Sprachdatei muss dieselben Texte mit denselben Platzhaltern haben. Gelesen wird nur, nicht ausgeführt."""
import re
from pathlib import Path

import pytest

STATIC = Path(__file__).parent.parent / "app" / "static"
MAIN = (STATIC / "i18n.js").read_text("utf-8")
LANGS = re.findall(r"\['(\w\w)', '", MAIN[:MAIN.index("const T = ")])
EXACT = r"stlcopilot://|orcaslicer://|\\\\STL-Copilot|docker [a-z]+(?: [a-z-]+)*|verwaltung \w+|/api/[\w./-]*\w|UPDATE_CHECK|sicherungen|\w+\.md|127\.0\.0\.1|\.gcode\.3mf|:/data|PayPal"


def after_text(s, i):
    """Stelle hinter der Zeichenkette, die bei i beginnt."""
    quote, i = s[i], i + 1
    while s[i] != quote:
        if quote == "`" and s.startswith("${", i):
            i = s.index("}", i)
        i += 2 if s[i] == "\\" else 1
    return i + 1


def parts(s):
    """Zerlegt den Inhalt einer Klammer an den Kommas der obersten Ebene."""
    out, depth, i, start = [], 0, 0, 0
    while i < len(s):
        if s[i] in "'`\"":
            i = after_text(s, i)
            continue
        depth += (s[i] in "([{") - (s[i] in ")]}")
        if s[i] == "," and not depth:
            out.append(s[start:i].strip())
            start = i + 1
        i += 1
    return [x for x in [*out, s[start:].strip()] if x]


def block(s, name):
    """Inhalt von `const name = {…}` oder `[…]`."""
    s = re.sub(r"(?m)^\s*//.*$", "", s)
    i = start = s.index(f"const {name} = ") + len(f"const {name} = ")
    depth = 0
    while True:
        if s[i] in "'`\"":
            i = after_text(s, i)
            continue
        depth += (s[i] in "([{") - (s[i] in ")]}")
        i += 1
        if not depth:
            return parts(s[start + 1:i - 1])


def table(s, name):
    rows = [x.split(":", 1) for x in block(s, name)]
    assert len({k for k, _ in rows}) == len(rows), "Text doppelt"
    return {k: v.strip() for k, v in rows}


def shape(v):
    """Was in jeder Sprache gleich sein muss: Art, Platzhalter, Anzahl der Absätze und feste Befehle."""
    head = re.match(r"(\([\w, ]+\)|\w+) =>", v)
    names = re.findall(r"\w+", head[1]) if head else []
    used = [bool(re.search(rf"\b{n}\b", v[head.end():])) for n in names]
    return len(names), used, len(parts(v[1:-1])) if v[0] == "[" else 0, sorted(set(re.findall(EXACT, v)))


@pytest.mark.parametrize("lang", LANGS[2:])
def test_language_is_complete(lang):
    text = (STATIC / "lang" / f"{lang}.js").read_text("utf-8")
    for name in ("T", "WINDOWS"):
        base, own = table(MAIN, name), table(text, name)
        assert base.keys() == own.keys()
        for key, v in base.items():
            english = parts(v[1:-1])[1]
            assert shape(own[key]) == shape(english), key
    for name in ("HELP", "WINDOWS_HELP"):
        english = parts(table(MAIN, name)["en"][1:-1])
        own = block(text, name)
        assert len(own) == len(english)
        for a, b in zip(own, english):
            assert len(parts(parts(a[1:-1])[1][1:-1])) == len(parts(parts(b[1:-1])[1][1:-1])), a[:40]
            assert sorted(set(re.findall(EXACT, a))) == sorted(set(re.findall(EXACT, b))), a[:40]


def test_no_foreign_code():
    """Sprachdateien kommen auch von anderen: Sie dürfen nur Texte und einfache Textfunktionen enthalten."""
    files = sorted((STATIC / "lang").glob("*.js"))
    assert [f.stem for f in files] == sorted(LANGS[2:])
    for f in files:
        text = f.read_text("utf-8")
        assert text.rstrip().endswith("export default { T, WINDOWS, HELP, WINDOWS_HELP };")
        rest, i = "", 0
        while i < len(text):
            if text[i] in "'`\"":
                j = after_text(text, i)
                rest += " ".join(re.findall(r"\$\{(.*?)\}", text[i:j])) if text[i] == "`" else ""
                i = j
            else:
                rest, i = rest + text[i], i + 1
        rest = re.sub(r"(?m)^\s*//.*$", "", rest)
        assert set(re.findall(r"\w+(?=\s*[(`.\[])", rest)) == set(), f.name
        assert not re.search(r"\b(import|window|document|fetch|eval|function|new)\b", rest), f.name

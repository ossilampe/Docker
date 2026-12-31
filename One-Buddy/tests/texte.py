"""Findet alle deutschen Texte der Oberfläche: python tests/texte.py zeigt sie nummeriert."""
import re
from pathlib import Path

STATIC = Path(__file__).parent.parent / "app/static"
S = r"'((?:[^'\\\n]|\\.)*)'"


def texts():
    js = {n: (STATIC / f"{n}.js").read_text("utf-8") for n in ("basis", "app", "termine", "links", "notizen", "einkauf")}
    out = []
    for s in js.values():
        for m in re.finditer(r"\bt\(", s):
            rest = s[m.end():m.end() + 400]
            if rest.startswith("'"):
                out.append(re.match(S, rest)[1])
            elif q := re.match(rf"[\w.= ]+(?:'[^']*' )?\? {S} : {S}", rest):
                out += q.groups()
    b = js["basis"]
    errors = b[b.index("const ERRORS"):b.index("const PW_RULE")]
    out += re.findall(rf"\w+: {S}", errors) + re.findall(rf"PW_RULE = {S}", b)
    tools = b[b.index("const CARDS"):b.index("export const isOn")]
    out += re.findall(rf"(?:name|about|add|empty): {S}", tools) + re.findall(rf"\['\w+', {S}\]", tools)
    freq = re.search(r"const FREQ = .*", js["termine"])[0]
    out += [x for p in re.findall(rf"\[{S}, {S}\]", freq) for x in p]
    out += re.findall(S, re.search(r"h\('ul', null, \[(.*?)\]\.map", js["app"])[1])
    return list(dict.fromkeys(out))


if __name__ == "__main__":
    for i, x in enumerate(texts()):
        print(i, x)

"""The pages in Norwegian: every text the scripts mark for translation is in the table, and the table has nothing else.

English is the text in the code (`tx("…")`, tx`…${x}…`, `many(n, "one", "more")`, `txAs("word", "which")`), and `static/lang/nb.js` is what
each is in Norwegian. A text that is not in the table is shown in English, so nothing breaks when one is missing:
this is what tells that one is.
"""
import json
import re
from html import unescape
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "src/stiflyt2/api/static"
SCRIPTS = [STATIC / "common.js", STATIC / "basemap.js", STATIC / "maplayers.js", STATIC / "profile.js", STATIC / "associations.js", *sorted((STATIC / "front").glob("*.js")),
           *sorted((STATIC / "editor").glob("*.js")), STATIC / "felt" / "felt.js", STATIC / "about.js", STATIC / "book.js", STATIC / "admin.js", STATIC / "networks.js", STATIC / "networks-signs.js", STATIC / "numbers.js"]
PAGES = [STATIC / "drift.html", STATIC / "index.html", STATIC / "felt" / "felt.html", STATIC / "about.html", STATIC / "book.html", STATIC / "admin.html", STATIC / "networks.html", STATIC / "numbers.html"]
# Words that come from the server and are shown as they are (`txOf`), and the two forms of nouns that the code
# keeps in a list of its own and counts with `many`. What the server says in whole sentences it says in the
# language asked for itself (`stiflyt2.say`, tests/test_say.py).
FROM_THE_SERVER = {"text", "colour", "direction", "distance", "post", "taken_out"}
COUNTED_ELSEWHERE = {"hut|huts", "parking place|parking places", "glacier edge|glacier edges", "other place|other places"}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "b": "\b", "f": "\f", "v": "\v"}


def table() -> dict[str, str]:
    source = (STATIC / "lang/nb.js").read_text()
    return json.loads(source[source.index("const NB = ") + len("const NB = "):].rstrip().rstrip(";"))


class Script:
    """Just enough of a reading of JavaScript to find the texts in it: strings, templates with what is put in
    them, comments, and a regular expression where one can stand."""

    def __init__(self, source: str) -> None:
        self.s, self.texts, self.nouns = source, [], []

    def string(self, i: int) -> tuple[str, int]:
        """The string that begins at i (a quote), as it is said, and where it ends."""
        quote, out, i = self.s[i], [], i + 1
        while self.s[i] != quote:
            said, i = self.escaped(i) if self.s[i] == "\\" else (self.s[i], i + 1)
            out.append(said)
        return "".join(out), i + 1

    def escaped(self, i: int) -> tuple[str, int]:
        """What the escape that begins at i (a backslash) stands for, and where it ends."""
        c = self.s[i + 1]
        if c == "u":
            return chr(int(self.s[i + 2:i + 6], 16)), i + 6
        if c == "x":
            return chr(int(self.s[i + 2:i + 4], 16)), i + 4
        return ("" if c == "\n" else ESCAPES.get(c, c)), i + 2

    def template(self, i: int) -> tuple[str, int]:
        """The template that begins at i (a backtick), with {0}, {1} where values are put in, and where it ends."""
        out, n, i = [], 0, i + 1
        while self.s[i] != "`":
            if self.s[i] == "\\":
                said, i = self.escaped(i)
            elif self.s.startswith("${", i):
                said, i, n = f"{{{n}}}", self.code(i + 2, until="}"), n + 1
            else:
                said, i = self.s[i], i + 1
            out.append(said)
        return "".join(out), i + 1

    def code(self, i: int = 0, until: str | None = None) -> int:
        """Read code from i to the closing bracket asked for (or the end), noting the texts met on the way."""
        s, depth, last = self.s, 0, ""          # last: the last thing of weight before here, to tell a division from a regex
        while i < len(s):
            c = s[i]
            if s.startswith("//", i):
                i = s.find("\n", i) if "\n" in s[i:] else len(s)
                continue
            if s.startswith("/*", i):
                i = s.index("*/", i) + 2
                continue
            if c in "\"'`":
                _, i = self.string(i) if c != "`" else self.template(i)
                last = "x"
                continue
            if c == "/" and (last in "(,=:[!&|?{};+-*%<>~^" or last in ("", "return", "typeof")):
                i += 1
                while s[i] != "/" or s[i - 1] == "\\":
                    if s[i] == "[":
                        i = s.index("]", i)
                    i += 1
                i, last = i + 1, "x"
                continue
            if until and depth == 0 and c == until:
                return i + 1
            if c in "([{":
                depth += 1
            elif c in ")]}":
                depth -= 1
            word = re.match(r"[A-Za-z_$][\w$]*", s[i:]) if c.isalpha() or c in "_$" else None
            if word:
                name, after = word.group(0), i + len(word.group(0))
                if name == "tx" and s[after:after + 1] == "`" and s[i - 1:i] != ".":
                    text, i = self.template(after)
                    self.texts.append(text)
                    last = "x"
                    continue
                if name == "tx" and s[after:after + 1] == "(" and s[after + 1:after + 2] in ("\"", "'") and s[i - 1:i] != ".":
                    self.texts.append(self.string(after + 1)[0])
                if name == "txAs" and s[after:after + 2] == "(\"":
                    text, comma = self.string(after + 1)
                    self.texts.append(f"{text} [{self.string(s.index(chr(34), comma))[0]}]")
                if name == "many" and s[after:after + 1] == "(":
                    close = Script(s).code(after + 1, until=")") - 1
                    pair = re.search(r",\s*\"([^\"]+)\",\s*\"([^\"]+)\"\s*$", s[after + 1:close])
                    if pair:
                        self.nouns.append(f"{pair.group(1)}|{pair.group(2)}")
                i, last = after, name
                continue
            if not c.isspace():
                last = c
            i += 1
        return i


def scripts() -> list[str]:
    """The scripts of the pages: the files, and what a page has written into itself (none has since F12; would one)."""
    within = [m.group(1) for page in PAGES for m in re.finditer(r"<script>(.*?)</script>", page.read_text(), flags=re.DOTALL)]
    return [file.read_text() for file in SCRIPTS] + within


def marked() -> tuple[set[str], set[str]]:
    texts, nouns = set(), set()
    for source in scripts():
        script = Script(source)
        script.code()
        texts |= {t.strip() for t in script.texts if re.search(r"[^\W\d_]", re.sub(r"\{\d+\}", "", t))}
        nouns |= set(script.nouns)
    return texts, nouns


def of_the_page() -> set[str]:
    """What stands in a page as it comes: its texts, and what its elements are called."""
    said = set()
    for page in PAGES:
        source = page.read_text()
        body = re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>", " ", source[source.index("<body"):], flags=re.DOTALL)
        said |= {unescape(x).strip() for x in re.findall(r">([^<>]+)<", body)}
        said |= {unescape(m.group(1)).strip() for m in re.finditer(r'\b(?:title|placeholder|aria-label|alt)="([^"]*)"', body)}
        said.add(re.search(r"<title>(.*?)</title>", source).group(1))
    return {x for x in said if re.search(r"[^\W\d_]", x)}


def test_the_reading_of_a_script_finds_its_texts():
    script = Script(r'''const a = tx("Cancel"), b = tx`${n} of ${m} done…`, c = x / 2, d = /`"/.test(y); // tx("not this")
        el("b", { title: tx('It\'s here') }, tx`Day ${d.day}: ${d.hut.name || tx("a hut")}`, many(list.filter(p => p.id).length, "photo", "photos"));
        const t = `plain ${tx(" or ")} text`; obj.tx("nor this"); /* tx("nor that") */ el("b", {}, txAs("Done", "a route"));''')
    script.code()
    assert script.texts == ["Cancel", "{0} of {1} done…", "It's here", "a hut", "Day {0}: {1}", " or ", "Done [a route]"]
    assert script.nouns == ["photo|photos"]


def test_every_text_marked_in_the_pages_is_in_the_norwegian_table():
    texts, nouns = marked()
    have = table()
    assert len(texts) > 1500 and len(nouns) > 15       # the reading has not gone blind
    missing = sorted((texts | nouns | COUNTED_ELSEWHERE | of_the_page() | FROM_THE_SERVER) - set(have))
    assert not missing, f"not in static/lang/nb.js: {missing[:20]}"


def test_the_norwegian_table_has_nothing_that_is_not_used_and_keeps_the_places_for_values():
    texts, nouns = marked()
    have = table()
    unused = sorted(set(have) - texts - nouns - COUNTED_ELSEWHERE - of_the_page() - FROM_THE_SERVER)
    assert not unused, f"in static/lang/nb.js and used nowhere: {unused[:20]}"
    for english, norwegian in have.items():
        assert sorted(re.findall(r"\{\d+\}", english)) == sorted(re.findall(r"\{\d+\}", norwegian)), english
        assert english.count("|") == norwegian.count("|"), english
        assert norwegian == norwegian.strip() and norwegian, english

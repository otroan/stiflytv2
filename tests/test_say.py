"""What the service says in words: in the language of the one who asked, and every text it marks is in the table.

English is the text in the code (`tx("…")`, `later("…")`, `many(n, "one", "more")` of `stiflyt2.say`), and
`src/stiflyt2/lang/nb.json` is what each is in Norwegian. A text that is not in the table is said in English, so
nothing breaks when one is missing: this is what tells that one is.
"""
import ast
import json
import string
import uuid
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from stiflyt2 import say, seasons
from stiflyt2.api.app import create_app
from stiflyt2.domain import places

SRC = Path(__file__).resolve().parents[1] / "src/stiflyt2"
V1 = "/api/v1"
# Texts that are put together where they are said, one for each word of a list of the code's own.
PUT_TOGETHER = {f"the {word}" for *_, word in places.NAMED_AFTER} | {seasons.SUMMER, seasons.WINTER} | {"up", "down"}


def table() -> dict[str, str]:
    return json.loads((SRC / "lang/nb.json").read_text())


def marked() -> set[str]:
    """Every text the service's code marks for translation."""
    found = set()
    for file in SRC.rglob("*.py"):
        for node in ast.walk(ast.parse(file.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            texts = [a.value for a in node.args if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if name in ("tx", "later") and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                found.add(node.args[0].value)
            elif name == "many" and len(node.args) == 3 and len(texts) == 2:
                found.add(f"{texts[0]}|{texts[1]}")
    return found


def values(text: str) -> list[str]:
    """The places for values in a text: {0}, {1}, {code}."""
    return sorted(str(f[1]) for f in string.Formatter().parse(text) if f[1] is not None)


def test_a_text_is_said_in_the_language_asked_for_and_in_english_otherwise():
    assert say.tx("no such place") == "no such place"
    with say.speaking("nb"):
        assert say.tx("no such place") == "stedet finnes ikke"
        assert say.tx("{0} and {1} more", "a, b", 3) == "a, b og 3 til"
        assert say.tx("an end of {code} moved", code="bre12") == "et endepunkt i bre12 flyttet"
        assert say.many(1, "change", "changes") == "1 endring" and say.many(3, "change", "changes") == "3 endringer"
        assert say.num(18.84, 1) == "18,8" and say.day(date(2026, 11, 30)) == "30. nov. 2026"
        assert say.listed(["a", "b", "c"]) == "a, b og c"
        assert say.tx("a text nobody has translated") == "a text nobody has translated"
        with say.speaking("xx"):        # a language there is no table for
            assert say.tx("no such place") == "no such place"
        assert say.tx("no such place") == "stedet finnes ikke"
    assert say.many(1, "change", "changes") == "1 change" and say.many(3, "change", "changes") == "3 changes"
    assert say.num(18.84, 1) == "18.8" and say.day(date(2026, 11, 30)) == "30 Nov 2026"
    assert say.listed(["a", "b", "c"]) == "a, b and c" and say.listed(["a"]) == "a" and say.listed([]) == ""
    assert say.later("a stretch divided") == "a stretch divided"


def test_every_text_the_service_marks_is_in_the_norwegian_table_and_the_table_has_nothing_else():
    texts, have = marked() | PUT_TOGETHER, table()
    assert len(texts) > 450         # the reading has not gone blind
    missing = sorted(texts - set(have))
    assert not missing, f"not in src/stiflyt2/lang/nb.json: {missing[:20]}"
    unused = sorted(set(have) - texts)
    assert not unused, f"in src/stiflyt2/lang/nb.json and used nowhere: {unused[:20]}"
    for english, norwegian in have.items():
        assert values(english) == values(norwegian), english
        assert english.count("|") == norwegian.count("|"), english
        assert norwegian == norwegian.strip() and norwegian, english


def test_a_request_is_answered_in_the_language_it_names(loaded):
    nowhere = f"{V1}/places/{uuid.uuid4()}"
    with TestClient(create_app()) as client:
        assert client.get(nowhere).json() == {"detail": "no such place"}
        assert client.get(nowhere, headers={"X-Stiflyt-Lang": "en"}).json() == {"detail": "no such place"}
        assert client.get(nowhere, headers={"X-Stiflyt-Lang": "nb"}).json() == {"detail": "stedet finnes ikke"}
        assert client.get(nowhere, params={"lang": "nb"}).json() == {"detail": "stedet finnes ikke"}       # a link
        assert client.get(nowhere, headers={"X-Stiflyt-Lang": "tlh"}).json() == {"detail": "no such place"}
        assert client.get(nowhere).json() == {"detail": "no such place"}        # and the next one is not
        # A page the browser is sent to has neither: it goes by what the pages last left with the browser.
        norsk = {"Cookie": "stiflyt2_lang=nb"}
        assert "How to use it" in client.get("/guide").text
        assert "Slik brukes det" in client.get("/guide", headers=norsk).text
        assert client.get(nowhere, headers=norsk).json() == {"detail": "stedet finnes ikke"}
        assert client.get(nowhere, headers={**norsk, "X-Stiflyt-Lang": "en"}).json() == {"detail": "no such place"}

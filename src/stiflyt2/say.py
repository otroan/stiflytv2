"""What the service says in words, in the language of the one who asked.

English is the text in the code. Norwegian (bokmål) is looked up by it in `lang/nb.json`, as the pages look
theirs up in `api/static/lang/nb.js` (docs/reference/development.md, "The language of the pages"); a text the
table lacks is said in English. The pages name their language with each request (the header X-Stiflyt-Lang, or
`lang` in the address of a file that is fetched by a link), and leave it with the browser for the pages it is sent
to without them (the cookie stiflyt2_lang: the guide, the pages for signing an assistant in). An assistant and a
script name none and are answered in English, and what is kept in the database is in English whoever asked.

    raise Conflict(tx("{0} came after, and touches the same stretches: take that back first", what))
    many(n, "stretch", "stretches")         # "3 stretches", "3 strekninger"
    _WHAT = {"edge.split": later("a stretch divided")}  ...  tx(_WHAT[kind])

A text is translated where it is said, while the request is answered: one that is set where a module is read
is only marked there (`later`), and given to `tx` where it is used. The name is the pages' own for the same
thing; `t` is a point in time or a track in too many places here.
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import parse_qs

LANGS = ("en", "nb")
HEADER = "x-stiflyt-lang"
COOKIE = "stiflyt2_lang"
_lang: ContextVar[str] = ContextVar("stiflyt2_lang", default="en")
_TABLES: dict[str, dict[str, str]] = {"nb": json.loads((Path(__file__).parent / "lang" / "nb.json").read_text())}


def language() -> str:
    return _lang.get()


@contextmanager
def speaking(lang: str):
    """What is said within is said in this language: English where it is none of those known."""
    token = _lang.set(lang if lang in LANGS else "en")
    try:
        yield
    finally:
        _lang.reset(token)


def tx(text: str, *put, **named) -> str:
    """The text in the language of the one who asked, with the values put in where {0}, {1} or {name} stand."""
    to = _TABLES.get(_lang.get(), {}).get(text, text)
    return to.format(*put, **named) if put or named else to


def later(text: str) -> str:
    """Marks a text that is said later, by `tx`: where it stands nobody has asked yet."""
    return text


def many(n: int, one: str, more: str) -> str:
    """A number of things, with the noun in the form the number asks for."""
    forms = _TABLES.get(_lang.get(), {}).get(f"{one}|{more}")
    single, several = forms.split("|") if forms else (one, more)
    return f"{n} {single if n == 1 else several}"


def listed(things) -> str:
    """Things named in a row: a, b and c."""
    things = list(things)
    return tx("{0} and {1}", ", ".join(things[:-1]), things[-1]) if len(things) > 1 else things[0] if things else ""


def num(x: float, digits: int = 0) -> str:
    """A number as the language writes it: 18.8, 18,8."""
    said = f"{x:.{digits}f}"
    return said.replace(".", ",") if _lang.get() == "nb" else said


_MONTHS = {"en": ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"),
           "nb": ("jan.", "feb.", "mars", "apr.", "mai", "juni", "juli", "aug.", "sep.", "okt.", "nov.", "des.")}


def day(d) -> str:
    """A day as the language writes it: 30 Nov 2026, 30. nov. 2026."""
    lang = _lang.get()
    return f"{d.day}{'.' if lang == 'nb' else ''} {_MONTHS[lang][d.month - 1]} {d.year}"


class Language:
    """What is said while a request is answered is said in the language the request names. Pure ASGI, so that it
    holds in the threads the answers are worked out in."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        named = next((v for k, v in scope["headers"] if k == HEADER.encode()), b"").decode("latin-1")
        if not named:       # a file fetched by a link carries no header of ours: the address says it
            named = (parse_qs(scope.get("query_string", b"").decode("latin-1")).get("lang") or [""])[0]
        if not named:       # and a page the browser is sent to says it by what the pages last left with the browser
            cookies = next((v for k, v in scope["headers"] if k == b"cookie"), b"").decode("latin-1")
            named = next((c.split("=", 1)[1].strip() for c in cookies.split(";") if c.strip().startswith(COOKIE + "=")), "")
        with speaking(named):
            await self.app(scope, receive, send)

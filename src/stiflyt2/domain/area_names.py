"""What the three letters of an area stand for: DNT's areas, as the route numbers in Turrutebasen begin.

Shown beside the letters wherever areas are listed (Ole, 2026-12-10: "hva med i det minste å skrive ut hele navnet.
HAR - Hardangervidda, JOT - Jotunheimen?"). An area that is not here is shown by its letters alone: a name is put
here when it is known, not guessed from where its routes lie.
"""
from __future__ import annotations

NAMES = {
    "aus": "Austheiane",
    "ble": "Blefjell",
    "bre": "Breheimen",
    "dov": "Dovrefjell",
    "fem": "Femundsmarka",
    "fin": "Finnmark",
    "fsk": "Finnskogen",
    "har": "Hardangervidda",
    "hed": "Hedmark",
    "hul": "Huldreheimen",
    "jot": "Jotunheimen",
    "lil": "Lillehammer",
    "nar": "Narvik",
    "nor": "Norefjell",
    "osl": "Oslomarka",
    "ost": "Østfold",
    "ron": "Rondane",
    "ryf": "Ryfylkeheiane",
    "set": "Setesdalsheiane",
    "ska": "Skarvheimen",
    "sul": "Sulitjelma",
    "sun": "Sunnmøre",
    "syl": "Sylan",
    "tnm": "Trollheimen",
    "tro": "Troms",
}


def name(area: str | None) -> str | None:
    """The area's name, where it is known."""
    return NAMES.get((area or "").strip().lower())

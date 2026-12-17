"""What the three letters of an area stand for: DNT's areas, as the route numbers in Turrutebasen begin.

Shown beside the letters wherever areas are listed (asked for 2026-12-10). An area that is not here is shown by its
letters alone: a name is put here when it is known, not guessed from where its routes lie. The names added on
2026-12-13/14 are the route responsible's, and those in the contents of "Til fots i Norge".
"""
from __future__ import annotations

NAMES = {
    "aus": "Austheiane",
    "ble": "Blefjell",
    "bre": "Breheimen",
    "dov": "Dovrefjell",
    "eik": "Eikesdals- og Romsdalsfjellene",
    "etn": "Etne-, Saudafjellene og Folgefonna",
    "fem": "Femundsmarka",
    "fhv": "Finnemarka, Holleia og Vikerfjell",
    "fin": "Finnmark",
    "fjo": "Fjordane",
    "fsk": "Finnskogen",
    "har": "Hardangervidda",
    "hgt": "Hadeland og Gjøvik",       # the route responsible's (2026-12-17)
    "hed": "Hedmark",
    "hul": "Langsua",                  # its name now (2026-12-15); the letters stay
    "jot": "Jotunheimen",
    "lil": "Lillehammer",
    "lvh": "Lofoten, Vesterålen og Hinnøya",
    "nar": "Narvik",
    "nor": "Norefjell",
    "ntr": "Nord-Trøndelag",
    "osl": "Oslomarka",
    "ost": "Østfold",
    "ran": "Rana–Nord-Helgeland",
    "ron": "Rondane",
    "ryf": "Ryfylkeheiane",
    "sal": "Saltfjellet – Svartisen",
    "set": "Setesdalsheiane",
    "she": "Sør-Helgeland",
    "ska": "Skarvheimen",
    "sul": "Sulitjelma",
    "sun": "Sunnmøre",
    "syl": "Sylan",
    "tnm": "Trollheimen",
    "tro": "Troms",
    "ves": "Vestfold, Skrim og Telemark",
    "vsb": "Vossefjellene, Stølsheimen og Bergsdalen",
}


def name(area: str | None) -> str | None:
    """The area's name, where it is known."""
    return NAMES.get((area or "").strip().lower())


# The association an area is, where it is one association's: a route there that says only "DNT" is that association's
# (2026-12-13: "hvis en rute ligger i en forenings område velg det området om den er merket DNT. F.eks ryf65"). Put
# here when it is known: ryf as said; nor and ble as their routes have it (every route in nor, ten of thirteen in
# ble); the others as Turrutebasen has them, where one association names 85 % or more of the area's routes that name
# an association, or is the only DNT association there (nar). Not an area several share (har, tnm, syl, vsb, ves,
# fin, dov, ...). DNT Oslo og omegn's areas are not here: there "DNT" alone is as `whose.home_dnt` has it.
ASSOCIATIONS = {
    "aus": "DNT | Aust-Agder Turistforening",
    "ble": "DNT | Kongsberg og Omegns Turistforening",
    "btl": "Bamble Turlag",
    "eik": "DNT | DNT Romsdal",
    "fhv": "DNT | DNT Ringerike",
    "fjo": "DNT | Sogn og Fjordane Turlag",
    "fsk": "DNT | DNT Finnskogen og Omegn",
    "nar": "DNT | Narvik og Omegn Turistforening",
    "nor": "DNT | DNT Drammen og Omegn",
    "ntr": "DNT | Nord-Trøndelag Turistforening",
    "ost": "DNT | Tistedalen Friluftslag",
    "ryf": "DNT | Stavanger Turistforening",
    "sal": "DNT | Bodø og Omegns Turistforening",
    "set": "DNT | DNT Sør",
    "sun": "DNT | Ålesund-Sunnmøre Turistforening",
}


def association(area: str | None) -> str | None:
    """The association the area is, where it is one association's."""
    return ASSOCIATIONS.get((area or "").strip().lower()[:3])

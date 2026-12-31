"""DNT's associations and their local ones (turlag), as DNT lists them, and which of them a maintainer's name is.

Turrutebasen spells an association in many ways: "DNT | Skien Turlag", "Skien turlag og Grenland Golfklubb", "POT |
Porsgrunn og Omegn Turistforening", some with "DNT" before the name and some without. Held against DNT's own list, an
association is found however it is spelt; a turlag that is not on it (Gvarv, Hurdal, Tynset) is not taken for DNT's.

The list is DNT's public one, https://www.dnt.no/dnt-der-du-er/, read 2026-12-29: 155 names. It is kept here and not
fetched: it changes rarely, and a page made anew would leave us with none.
"""
from __future__ import annotations

import re

# Each association, and its local ones.
ASSOCIATIONS: dict[str, tuple[str, ...]] = {
    "Aust-Agder Turistforening": ("Fyresdal Turlag", "Grimstad Padleklubb", "Havrefjell Turlag",
        "Tvedestrand og Vegårshei Turlag"),
    "Bergen og Hordaland Turlag": ("Askøy Turlag", "Austevoll Turlag", "Bømlo Turlag", "DNT Stord-Fitjar",
        "DNT Vaksdal", "DNT Øygarden", "Eidfjord Turlag", "Fusa Turlag", "Kvam Turlag", "Kvinnherad Turlag",
        "Nordhordland Turlag", "Odda/Ullensvang Turlag", "Os Turlag", "Osterøy Turlag", "Samnanger Turlag",
        "Tysnes Turlag", "Ulvik Turlag"),
    "Brurskanken Turlag": (),
    "DNT Alta og Omegn": (),
    "DNT Bodø og Omegn": ("Beiarn Turlag", "Gildeskål Turlag", "Meløy Turlag", "Rødøy Turlag",
        "Saltdal Turlag"),
    "DNT Drammen og Omegn": ("DNT Gyldenløve Kajakklubb", "Hemsedal Turlag", "Hol Turlag", "Ål Turlag"),
    "DNT Engerdal og Trysil": (),
    "DNT Finnskogen og Omegn": ("DNT Finnskogen og Omegn, Elverum",
        "DNT Finnskogen og Omegn, Kongsvinger og Eidskog", "DNT Finnskogen og Omegn, Solør"),
    "DNT Gjøvik og Omegn": (),
    "DNT Gudbrandsdalen": (),
    "DNT Hadeland": (),
    "DNT Halden og Omegn": (),
    "DNT Harstad og Omegn": ("Lødingen og Vestbygd Turlag",),
    "DNT Indre Østfold": (),
    "DNT Lillehammer": (),
    "DNT Narvik": (),
    "DNT Nedre Glomma": (),
    "DNT Nord-Trøndelag": ("Innherred Turlag", "Namdal Turlag", "Skarven Turlag"),
    "DNT Nord-Østerdal": (),
    "DNT Nordkapp og Omegn": (),
    "DNT Odal": (),
    "DNT Oslo og Omegn": ("Asker Turlag", "Bærum Turlag", "Eidsvoll Turlag", "Frogn Turlag", "Gjerdrum Turlag",
        "Lillestrøm og Rælingen Turlag", "Lørenskog Turlag", "Nannestad Turlag", "Nesodden Turlag",
        "Nordre Follo Turlag", "Turkameratene Nittedal Turlag", "Ullensaker Turlag", "Vestby Turlag",
        "Ås Turlag"),
    "DNT Rana og Omegn": (),
    "DNT Ringerike": (),
    "DNT Romsdal": (),
    "DNT Sogn og Fjordane": ("Aurland Turlag", "Balestrand og Høyanger Turlag", "Flora Turlag",
        "Indre Nordfjord Turlag", "Indre Sunnfjord Turlag", "Keipen Turlag", "Luster Turlag", "Lærdal Turlag",
        "Midtre Nordfjord Turlag", "Sogndal Turlag", "Vik Turlag", "Ytre Nordfjord Turlag", "Ytre Sogn Turlag",
        "Årdal Turlag"),
    "DNT Stavanger og Omegn": ("Dalane Turlag", "Hjelmeland Turlag", "Jæren Turlag", "Randaberg Turlag",
        "Rennesøy og Finnøy Turlag", "Sandnes Turlag", "Sola Turlag", "Strand og Forsand Turlag",
        "Suldal Turlag"),
    "DNT Sunnmøre": (),
    "DNT Sør": (),
    "DNT Sør-Helgeland": (),
    "DNT Telemark": ("Bamble Turlag", "DNT Skien Turlag", "Gautefall Turlag", "Kragerø Turlag",
        "Kviteseid Turlag", "Notodden og Hjartdal Turlag", "Porsgrunn Turlag", "Seljord Turlag",
        "Siljan Turlag", "Tinn og Rjukan Turlag", "Tokke Turlag", "Vinje Turlag"),
    "DNT Valdres": (),
    "DNT Vansjø": (),
    "DNT Vesterålen": (),
    "DNT Vestfold": ("DNT Horten", "DNT Sandefjord", "DNT Tønsberg og Omegn",
        "Holmestrand og Omegn Turistforening"),
    "DNT Åmot og Storelvdal": (),
    "Flekkefjord og Oplands Turistforening": (),
    "Hamar og Hedemarken Turistforening": ("Løten krets", "Ringsaker krets", "Stange krets"),
    "Hammerfest og Omegn Turlag": (),
    "Haugesund Turistforening": ("Etne Turlag", "Sauda Turlag", "Vindafjord Turlag"),
    "Hemnes Turistforening": (),
    "Kongsberg og Omegns Turistforening": (),
    "Kristiansund og Nordmøre Turistforening": (),
    "Larvik og Omegns Turistforening": (),
    "Lofoten Turlag": (),
    "Nord-Salten Turlag": (),
    "Sandnessjøen og Omegn Turistforening": (),
    "Sulitjelma og Omegn Turistforening": (),
    "Sør-Varanger Turlag": (),
    "Troms Turlag": ("Balsfjord og Omegn Turlag", "Nord-Troms Turlag", "Senja Turlag"),
    "Trondhjems Turistforening": ("Fosen Turlag", "Frøya Turlag", "Hitra Turlag"),
    "Varangerhalvøya Turlag": (),
    "Voss Utferdslag": (),
}
PARENT = {local: name for name, locals_ in ASSOCIATIONS.items() for local in locals_}
NAMES = (*PARENT, *ASSOCIATIONS)         # the local ones first: "DNT Oslo og omegn, Nannestad Turlag" is Nannestad's

# What an association is or was called beside its name: earlier names, letters it goes by, and spellings met with. As
# regular expressions, whole as they stand.
ALSO = {
    "DNT Oslo og Omegn": (r"dnt oo", r"rutegruppa østmarka"),
    "DNT Drammen og Omegn": ("dntd",),
    "Hamar og Hedemarken Turistforening": (r"hamar og hed\w*marken", "hht"),
    "DNT Sunnmøre": (r"ålesund-sunnmøre turistforening",),
    "DNT Bodø og Omegn": (r"bodø og omegns turistforening",),
    "DNT Stavanger og Omegn": (r"stavanger turistf",),
    "DNT Rana og Omegn": (r"polarsirkelen turlag", r"rana turistforening"),
    "Porsgrunn Turlag": (r"porsgrunn og omegn turistforening",),
    "Notodden og Hjartdal Turlag": (r"notodden og hjard?t?dal", r"notodden turlag"),
    "DNT Stord-Fitjar": (r"stord (og )?fitjar",),
    "Turkameratene Nittedal Turlag": (r"nittedal\W*turlag",),
    "Tvedestrand og Vegårshei Turlag": (r"tve\w*strand og vegårshei",),
    "Nordre Follo Turlag": (r"oppegård turlag",),
    "DNT Finnskogen og Omegn, Elverum": (r"finnskogen og omegn-lokallag elverum",),
    "DNT Engerdal og Trysil": (r"trysil og engerdal",),
    "DNT Åmot og Storelvdal": (r"åmot og stor-elvdal",),
    "DNT Vansjø": (r"dnt vannsjø",),
    "DNT Nord-Trøndelag": (r"nord-trøndelag t", r"dnt nord trøndelag"),
}
_MAY_BE = r"dnt|turl|turistf|\mtf\M|utferd|krets|hht|pot"        # what every pattern below has: the rest need not be tried
_KIND = r"(?:turlag|turistf|tf\M|utferdslag|lokallag)"


def _core(name: str) -> str:
    """What tells an association apart: its name without DNT, "og omegn", and what kind of association it is."""
    core = re.sub(r"^dnt (finnskogen og omegn, )?", "", name.lower())
    return re.sub(r"( og omegns?| turlag| turistforening| utferdslag| krets| padleklubb| kajakklubb)+$", "", core)


def pattern(name: str) -> str:
    """The regular expression (PostgreSQL's) that finds an association in a maintainer's name, without case: its name
    after "DNT", or before what says it is an association. A municipality of the same name is not it."""
    core = _core(name).replace(" ", r"\s+")
    kind = "krets" if name.lower().endswith("krets") else _KIND
    ways = [rf"^dnt[\s|?-]*(dnt)?[\s|-]*{core}(?![\w-])", rf"\m{core}(\s+og\s+om(egns?|land))?[\s,-]*{kind}",
            rf"\mdnt\s+{core}(?![\w-])", *(rf"\m{a}" for a in ALSO.get(name, ()))]
    return "|".join(f"({w})" for w in ways)


def sql(column: str) -> str:
    """SQL for the association a maintainer's name is, as its place in NAMES (from 1); NULL where it is none of them."""
    rows = ",".join(f"({i},'{pattern(n)}')" for i, n in enumerate(NAMES, 1))
    return (f"CASE WHEN {column} ~* '{_MAY_BE}' THEN (SELECT min(a.i) FROM (VALUES {rows}) a(i, re) "
            f"WHERE {column} ~* a.re) END")


def names_sql() -> str:
    """SQL for NAMES as an array, for `sql`'s place in it."""
    return "ARRAY[" + ",".join(f"'{n}'" for n in NAMES) + "]"


# DNT's: on the list, or saying DNT.
DNT_SQL = r"({column} ~* '^dnt' OR {column} ~ '\mDNT\M')"

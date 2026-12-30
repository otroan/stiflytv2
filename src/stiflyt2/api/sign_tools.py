"""The assistants' tools for the signs: an area's sites, posts and signs, what a person decides about them, an
order taken out, decisions that have lost their sign, and one's own latest decision taken back.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from stiflyt2 import refusals, seasons
from stiflyt2.api.mcp import UUID, Area, Args, Call, DryRun, Lat, Lon, Point, Season, tool
from stiflyt2.domain import identity
from stiflyt2.ops import signs as sign_ops
from stiflyt2.ops import undo as sign_undo

SiteKey = Annotated[str, Field(max_length=60, description="The key of a sign site, from `signs`: place:…, node:… or point:…, "
                                                         "the winter's with v- before it")]


def _site_after(conn, area: str, key: str | None = None, *, post: str | None = None, sign: str | None = None) -> dict:
    """A sign site as it is now: by its key, or the one that has a post or a sign."""
    season, _ = sign_ops.season_of(key or post or sign or "")
    for site in sign_ops.listing(conn, area, season)["sites"]:
        if (site["key"] == key or any(p["key"] == post for p in site["posts"])
                or any(g["key"] == sign for p in site["posts"] for g in p["signs"])):
            return site
    raise refusals.NotFound("no such sign site, post or sign in that area: `signs` lists them with their keys")


class Signs(Args):
    area: Area
    site: str | None = Field(None, max_length=120, description="A site's name, code (BRE-SS-0001) or key: gives that "
                                                               "site in full. Left out: every site in short")
    season: Season = seasons.SUMMER


@tool("The signs of an area")
def signs(c: Call, a: Signs) -> dict:
    """The sign sites of an area, worked out from the routes with what people have decided laid over. In short:
    each site's key, name (or, for a site with none, what it lies near), code and how many posts and signs it
    has. With `site`: that site in full, with
    each post (its key, where it stands, whether that is assumed) and each sign (its key, text, kilometres,
    arrow, colour, routes, what it would say untouched, what is said by hand, and whether it says something else
    than when it was last ordered). The winter routes have signs on posts of their own (`season`): their keys begin
    with v-, and the other sign tools know the season by the key."""
    found = sign_ops.listing(c.conn, a.area, a.season)
    sites = found["sites"]
    if a.site:
        said = a.site.strip().lower()
        hits = [s for s in sites if said in (s["key"].lower(), (s["code"] or "").lower(), (s["name"] or "").lower())] or [
            s for s in sites if s["name"] and said in s["name"].lower()]
        if not hits:
            raise refusals.NotFound(f"no sign site in {a.area} is called {a.site}. Leave `site` out to see them all")
        return {"area": a.area, "sites": hits}
    return {"area": a.area, "totals": found["totals"], "sites": [
        {"key": s["key"], "name": s["name"], "code": s["code"], "routes": s["routes"],
         **({"no_signs": True} if s["no_signs"] else {}),
         "posts": sum(not p["taken_out"] for p in s["posts"]),
         "signs": sum(not g["taken_out"] for p in s["posts"] if not p["taken_out"] for g in p["signs"]),
         **({"free": True} if s["free"] else {}), **({"near": s["near"]["name"]} if s["near"] else {})} for s in sites]}


class SignSite(Args):
    area: Area
    site: SiteKey
    no_signs: bool | None = Field(None, description="True: there are to be no signs here, and nothing of it is "
                                                    "ordered. False: there are after all")
    name: str | None = Field(None, max_length=120, description="Empty: back to the place's own name")
    back_text: str | None = Field(None, max_length=400, description="Empty: back to name and position")
    send_to_name: str | None = Field(None, max_length=160)
    send_to_address: str | None = Field(None, max_length=400)
    dry_run: DryRun = True


@tool("Decide about a sign site", changes=True, operations=True)
def sign_site(c: Call, a: SignSite) -> dict:
    """Say that a sign site is to have no signs, or say its name, the text on the back of its signs and who they
    are sent to. A site has no other state: it is its signs that are ordered and put up (`sign`). It gets its
    code the first time a sign of it is ordered. Gives the site as it is after."""
    sign_ops.set_site(c.conn, a.site, c.author, **a.model_dump(exclude={"site", "dry_run"}))
    return _site_after(c.conn, a.area, a.site)


class SignPost(Args):
    area: Area
    post: str | None = Field(None, max_length=60, description="The key of a post, from `signs`. Left out with "
                                                              "`junction`: a further post is put there")
    junction: str | None = Field(None, max_length=40, description="For a further post: the junction (the first part "
                                                                  "of a post's key) it stands at")
    lon: Lon | None = None
    lat: Lat | None = None
    assumed: bool = Field(False, description="True: back to where a post is assumed to stand")
    taken_out: bool | None = None
    name_sign: bool | None = Field(None, description="Whether the post carries a sign with the place's name on top "
                                                     "(no arrow), where nothing else says where one is")
    name_text: str | None = Field(None, max_length=120, description="What the name sign says, if not the site's name")
    verified: bool | None = Field(None, description="True only when the person says that somebody has looked at where the "
                                                    "post stands and that its arrows are right. It must be placed first")
    arrows_right: bool | None = Field(None, description="True: the post's arrows are right as they are now, though "
                                                        "one has turned since it was placed (`turned` of a sign)")
    dry_run: DryRun = True


@tool("Say where a sign post stands", changes=True, operations=True)
def sign_post(c: Call, a: SignPost) -> dict:
    """Say where a post stands (longitude, latitude), which works its arrows out anew: an arrow is read by someone
    standing at the junction and looking at the post, so a post on the other side of the path turns them. Or put
    it back where it is assumed to stand, take it out, say that it carries a sign with the place's name on top,
    or put a further post at a junction (`junction`, `lon`, `lat`), for a place with several. Signs are moved
    onto a further post with `sign`. A post that a person has placed remembers which way its signs pointed: where
    the routes have been mended since and an arrow comes out the other way, the sign says so (`turned`: the way it
    pointed), for the person to look at; `arrows_right` says they are right as they are. A post nobody has verified
    (`verified`) may stand on the other side, and its arrows (`unsure`) then point the wrong way. Gives the site after."""
    if a.post is None:
        if a.junction is None or a.lon is None or a.lat is None:
            raise refusals.Invalid("name a post, or give a junction and where the further post stands")
        made = sign_ops.add_post(c.conn, a.junction, c.author, a.lon, a.lat)
        return _site_after(c.conn, a.area, post=made)
    sign_ops.set_post(c.conn, a.post, c.author, lon=a.lon, lat=a.lat, assumed=a.assumed, taken_out=a.taken_out,
                      name_sign=a.name_sign, name_text=a.name_text, arrows_right=a.arrows_right, verified=a.verified)
    return _site_after(c.conn, a.area, post=a.post)


class OneSign(Args):
    area: Area
    sign: str = Field(max_length=160, description="The key of a sign, from `signs`")
    direction: Literal["", "venstre", "høyre"] | None = Field(None, description="Empty: as worked out")
    colour: Literal["", "trehvit", "grønn"] | None = None
    text: str | None = Field(None, max_length=120, description="Empty: as worked out")
    distance_m: float | None = Field(None, ge=0, le=500_000, description="Metres, as the sign is to say them "
                                                                         "(rounded as signs are). 0: as worked out")
    post_no: int | None = Field(None, ge=0, le=20, description="Which post at its junction it hangs on. 0: the first")
    taken_out: bool | None = None
    to_order: bool | None = Field(None, description="True: it is to be made, and goes on the order that is taken out "
                                                    "next. False: off it")
    why: str | None = Field(None, max_length=200, description="Why it is to be made: worn, broken, says the wrong thing")
    up: bool | None = Field(None, description="For a sign that has been ordered: True, it is up; False, not after all")
    dry_run: DryRun = True


@tool("Say something else of a sign", changes=True, operations=True)
def sign(c: Call, a: OneSign) -> dict:
    """Say something else of one sign than what is worked out: its arrow, colour, text, distance, which post it
    hangs on, or that it is taken out; or mark it to be made (`to_order`, with `why`), which puts it on the order
    that is taken out next. What is said stands when the routes change; an empty value goes back to what is
    worked out. Gives the site after."""
    said = a.model_dump(exclude={"area", "sign", "dry_run", "up"}, exclude_none=True)
    if said:
        sign_ops.set_sign(c.conn, a.sign, c.author, **said)
    if a.up is not None and not sign_ops.mark_up(c.conn, [a.sign], c.author, a.up):
        raise refusals.Invalid("that sign has not been ordered, so it is not waiting to be put up")
    return _site_after(c.conn, a.area, sign=a.sign)


class NewSite(Args):
    area: Area
    at: Point
    name: str | None = Field(None, max_length=120)
    season: Season = seasons.SUMMER
    dry_run: DryRun = True


@tool("Put a sign site at a spot on a route", changes=True, operations=True)
def new_sign_site(c: Call, a: NewSite) -> dict:
    """Put a sign site at a spot on a route where the routes give none (where a path leaves a road, at a bridge,
    at a parking place by the way). The spot must lie on a route in use, and not at a junction that has a site
    already: an end of a route, a meeting of three ways or more, a hut or a parking place. Where two stretches
    meet and nothing more it may stand, and is put a few metres in on the stretch. Gives the site, with signs
    both ways along the route."""
    return _site_after(c.conn, a.area, sign_ops.add_site(c.conn, c.author, a.area, a.at[0], a.at[1], a.name, a.season))


class Destination(Args):
    area: Area
    post: str = Field(max_length=60, description="The key of the post, from `signs`")
    place: str | None = Field(None, max_length=120, description="A place of ours, by name or id")
    at: Point | None = Field(None, description="Or where it is: a place of ours within 150 m is meant, else the spot "
                                               "on the route there, which needs `name`")
    name: str | None = Field(None, max_length=120, description="What the sign is to say, for a spot that is no place")
    dry_run: DryRun = True


@tool("Add a destination to a sign post", changes=True, operations=True)
def add_sign_destination(c: Call, a: Destination) -> dict:
    """Add a destination to a post that the routes do not give it: a place nearer than the next hut (a farm on
    the way), or one further on than it. It points the shortest way there over the routes, and is told as added
    by hand. Give a place of ours, or a position: a place within 150 m of it is the one meant, else it is a spot
    on a route, and `name` says what the sign is to say. Gives the site after."""
    place = None
    if a.place:
        if UUID.match(a.place.strip()):
            place = a.place.strip()
        else:
            found = [f for f in identity.lookup(c.conn, a.place) if f["type"] == "place"
                     and str(f["label"]).lower() == a.place.strip().lower()]
            if len(found) != 1:
                raise refusals.NotFound(f"{len(found) or 'no'} places of ours are called {a.place}: give its id, or where it is")
            place = str(found[0]["id"])
    got = sign_ops.add_destination(c.conn, c.author, a.post, place=place, lon=a.at[0] if a.at else None,
                                   lat=a.at[1] if a.at else None, name=a.name)
    if "needs" in got:
        raise refusals.Invalid(got["why"])
    return _site_after(c.conn, a.area, sign=got["key"])


class OrderSigns(Args):
    area: Area
    signs: list[Annotated[str, Field(max_length=160)]] | None = Field(None, max_length=2000, description=(
        "Keys of the signs to order. Left out: the signs that are marked to be made"))
    note: str | None = Field(None, max_length=400)
    season: Season = seasons.SUMMER
    dry_run: DryRun = True


@tool("Take out an order for signs", changes=True, operations=True)
def order_signs(c: Call, a: OrderSigns) -> dict:
    """Take out an order for the signs that are marked to be made (most signs hang already: an order is the ones
    to be replaced, marked with `sign` and `to_order`). What each sign says now is kept with the order and
    stays, whatever happens to the routes; the signs are then no longer marked. Dry, it gives the rows the order would hold. For real, the order's
    number and where the list for whoever makes the signs is fetched. Only when the person has asked for it."""
    if a.dry_run:
        rows = sign_ops.order_rows(c.conn, a.area, a.signs, a.season)
        return {"would_order": len(rows), "rows": rows}
    done = sign_ops.take_out_order(c.conn, a.area, c.author, a.signs, a.note, a.season)
    return {**done, "list": f"/api/v1/signs/orders/{done['id']}.xlsx"}


class Adrift(Args):
    pass


@tool("Decisions about signs that have lost their sign")
def signs_adrift(c: Call, a: Adrift) -> dict:
    """What has been decided about a sign, a post or a sign site that is no longer there to decide about, in
    any area: the routes have been changed since. Each says what it said, where it was, why it is adrift, and
    for a sign which signs at the same junction it could be moved to (`moves`). Nothing is done about them by
    itself. Settle one with `settle_adrift`."""
    found = sign_ops.adrift(c.conn)
    return {"adrift": found, "count": len(found)}


class Settle(Args):
    adrift: str = Field(max_length=40, description="The `id` of what is adrift, from `signs_adrift`")
    move_to: str | None = Field(None, max_length=160, description=(
        "The key of the sign it is about now, one of its `moves`. Left out: it is forgotten"))
    dry_run: DryRun = True


@tool("Settle a decision that has lost its sign", changes=True, operations=True)
def settle_adrift(c: Call, a: Settle) -> dict:
    """Say which sign a decision that is adrift is about now (`move_to`), or forget it. Only when the person has
    said which: which sign a decision belongs to is theirs to say. Gives what is still adrift after."""
    done = (sign_ops.move(c.conn, a.adrift, a.move_to, c.author) if a.move_to
            else sign_ops.forget(c.conn, a.adrift, c.author))
    return {"moved_to" if a.move_to else "forgotten": done, "still_adrift": len(sign_ops.adrift(c.conn))}


class UndoSigns(Args):
    dry_run: DryRun = True


@tool("Take back your own latest decision about signs", changes=True, operations=True)
def undo_signs(c: Call, a: UndoSigns) -> dict:
    """Take back the latest decision about signs made through an assistant in this person's name: a sign
    changed, a post moved, signs put on the order. Not what the person did in the page, and not an order that
    has been taken out, which stands. Dry, it says what it would take back."""
    if a.dry_run:
        return {"would_take_back": sign_undo.last(c.conn, c.author)}
    return sign_undo.undo(c.conn, c.author)

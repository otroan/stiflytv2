"""GPX tracks over HTTP, and for an assistant: the feature `tracks`.

Looking needs the feature; adding and changing need it and the editor or operations role too. A track is sent as
the body of a POST (the GPX file as it is), with its name and area in the query.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.responses import FileResponse
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from stiflyt2 import height, seasons
from stiflyt2.api import auth, mcp
from stiflyt2.api.owned_routes import Seen
from stiflyt2.api.params import Season
from stiflyt2.api.places import Liner
from stiflyt2.domain import routes
from stiflyt2.ops import tracks, undo
from stiflyt2.say import tx

V1 = "/api/v1/tracks"
May = Annotated[str, Depends(auth.may("tracks"))]
Id = Annotated[str, Path(max_length=40)]
Area = Annotated[str | None, Query(pattern="^[A-Za-z]{3}$")]


def _adder(who: May, request: Request):
    person = auth.person_of(request)
    if not (person.edits or person.operates):
        raise HTTPException(403, tx("you may look at tracks; adding and changing them needs the editor or operations role"))
    return who


Adder = Annotated[str, Depends(_adder)]


class Change(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    area: str | None = Field(None, pattern="^[A-Za-z]{3}$")


class Undo(BaseModel):
    txid: int | None = None


class OnTrack(BaseModel):
    track: str = Field(max_length=40, description="The track to lay the stretch on")
    dry_run: bool = False


class Cut(BaseModel):
    from_point: mcp.Point = Field(description="Where on the track the part to cut out begins, [lon, lat]")
    to_point: mcp.Point = Field(description="And where it ends")


def register(app: FastAPI, read: ConnectionPool, write: ConnectionPool) -> None:
    @app.get(V1)
    def listed(_: May, area: Area = None, route: Annotated[str | None, Query(max_length=40)] = None,
               season: Season = seasons.SUMMER) -> list[dict]:
        """The tracks of an area (or that come within 100 m of one of its routes of the season), or near a route: the
        latest first."""
        with read.connection() as conn:
            return tracks.listing(conn, area, route, season=season)

    @app.get(f"{V1}.geojson")
    def drawn(_: May, area: Annotated[str, Query(pattern="^[A-Za-z]{3}$")], season: Season = seasons.SUMMER) -> dict:
        """The tracks of an area as lines to draw, simplified to a few metres."""
        with read.connection() as conn:
            return tracks.lines(conn, area, season=season)

    @app.post(V1, status_code=201)
    async def add(request: Request, response: Response, author: Adder, area: Area = None,
                  name: Annotated[str | None, Query(max_length=200)] = None,
                  filename: Annotated[str | None, Query(max_length=300)] = None,
                  only_along: Annotated[bool, Query(description="Keep it only where it follows a route of the areas "
                                                                "here")] = False) -> dict:
        """Add a track: the GPX file as the body. The same file again is the track already kept (`again`). With
        `only_along`, one that follows no route here for half a kilometre is not kept (200, `kept` false, and how
        far it did go along them)."""
        data = await request.body()

        def keep() -> dict:     # off the event loop: a track is read and measured, which takes a while
            with write.connection() as conn:
                along = tracks.areas_here(conn) if only_along else None
                return undo.kept_as_made(conn, author, lambda: tracks.add(conn, author, data, name=name, area=area,
                                                                          filename=filename, only_along=along))
        made = await run_in_threadpool(keep)
        if made.get("kept") is False:
            response.status_code = 200
        return made

    @app.get(f"{V1}/compared")
    def compared(_: May, area: Area = None, season: Season = seasons.SUMMER) -> dict:
        """What the checked tracks of an area (or all) come to: time walking against Naismith's rule, and the
        device's climb against the height model's."""
        with read.connection() as conn:
            return tracks.compared(conn, area, season=season)

    @app.get(f"{V1}/off")
    def off(_: May, area: Annotated[str, Query(pattern="^[A-Za-z]{3}$")], season: Season = seasons.SUMMER) -> list[dict]:
        """The stretches of the area's routes that lie away from where two or more tracks agree the way goes."""
        with read.connection() as conn:
            return tracks.off_the_tracks(conn, area, season=season)

    @app.get(f"{V1}/undo")
    def would_undo(author: May) -> dict:
        """What an undo would take back: your own latest decision in operations."""
        with read.connection() as conn:
            return {"last": undo.last(conn, author)}

    @app.post(f"{V1}/undo")
    def take_back(author: May, body: Undo | None = None) -> dict:
        with write.connection() as conn:
            return undo.undo(conn, author, body.txid if body else None)

    @app.get(f"{V1}/{{track}}")
    def single(track: Id, _: May, drawn: bool = True) -> dict:
        """A track: what it comes to, and (`drawn`) its lines, cleaned and as it came, its stops and what was cut out."""
        with read.connection() as conn:
            return tracks.one(conn, track, drawn)

    @app.get(f"{V1}/{{track}}/gpx")
    def as_gpx(track: Id, _: May, cleaned: bool = False) -> Response:
        """The file the track came as; `cleaned`, the track cleaned, as GPX."""
        with read.connection() as conn:
            if cleaned:
                body, name = tracks.gpx(conn, track)
                return Response(body, media_type="application/gpx+xml",
                                headers={"Content-Disposition": f"attachment; filename*=UTF-8''{_quoted(name)}"})
            where, name = tracks.file(conn, track)
        return FileResponse(where, media_type="application/gpx+xml", filename=name)

    @app.post(f"{V1}/{{track}}/check")
    def check(track: Id, _: Adder) -> dict:
        """Check a track against Kartverket's height model and Naismith's rule (asks the height service)."""
        with read.connection() as conn:
            try:
                told = tracks.check(conn, track)
            except height.Unavailable as e:
                raise HTTPException(502, str(e)) from e
        with write.connection() as conn:
            tracks.keep_check(conn, track, told)
            return tracks.one(conn, track, drawn=True)

    @app.patch(f"{V1}/{{track}}")
    def change(track: Id, body: Change, author: Adder) -> dict:
        """Say what a track is called, or which area it is of."""
        said = body.model_dump(exclude_unset=True)
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: tracks.change(conn, author, track, said))

    @app.post(f"{V1}/{{track}}/cuts")
    def cut(track: Id, body: Cut, author: Adder) -> dict:
        """Cut out of a track the part between two points on it: what came stays, and Undo puts it back."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: tracks.cut(conn, author, track, body.from_point, body.to_point))

    @app.delete(f"{V1}/{{track}}/cuts/{{n}}")
    def put_back(track: Id, n: Annotated[int, Path(ge=0, le=1000)], author: Adder) -> dict:
        """Put back a part that was cut out, by its place in the track's list of cuts."""
        with write.connection() as conn:
            return undo.kept_as_made(conn, author, lambda: tracks.put_back(conn, author, track, n))

    @app.delete(f"{V1}/{{track}}", status_code=204)
    def take_away(track: Id, author: Adder) -> Response:
        """Take a track away. Undo brings it back."""
        with write.connection() as conn:
            undo.kept_as_made(conn, author, lambda: tracks.take_away(conn, author, track))
        return Response(status_code=204)


    @app.get("/api/v1/owned/stretches/{edge_id}/tracks")
    def along(edge_id: Annotated[str, Path(max_length=40)], _: May) -> list[dict]:
        """The tracks that pass both ends of a stretch, each with the line the stretch would have laid on it."""
        with read.connection() as conn:
            return routes.tracks_along(conn, edge_id)

    @app.post("/api/v1/owned/stretches/{edge_id}/track")
    def lay(edge_id: Annotated[str, Path(max_length=40)], body: OnTrack, author: Liner, _: May, seen: Seen = None) -> dict:
        """Lay a stretch on a track: its line becomes the track's way between its ends. Or preview that."""
        with (read if body.dry_run else write).connection() as conn:
            routes.as_seen(conn, edge_id, None if body.dry_run else seen)
            return routes.on_track(conn, edge_id, author, body.track, dry_run=body.dry_run)


def _quoted(name: str) -> str:
    from urllib.parse import quote
    return quote(name)


class Tracks(mcp.Args):
    area: str | None = Field(None, pattern="^[A-Za-z]{3}$", description="An area: its three letters")
    route: str | None = Field(None, max_length=40, description="Or the tracks that come within 100 m of a route, by "
                                                               "its code or id")
    season: mcp.Season = seasons.SUMMER


@mcp.tool("GPX tracks walked on the routes", feature="tracks")
def route_tracks(c: mcp.Call, a: Tracks) -> dict:
    """The GPX tracks of an area, or those that come within 100 m of a route: who added each and when it was walked,
    its length, its time walking (without stops of two minutes or more) and in all, and the climb by the device's
    heights, as cleaned (jumps and stops taken out, parts cut out by hand left out: `cleaned` says how many). Where a
    track has been checked (`checked`), the climb by Kartverket's height model along the same way and the time
    Naismith's rule gives against the time walking; `compared` is that over the area's checked tracks. Tracks
    from v1 are lines alone, with no times or heights. A track is somebody's way that day: not the route, and not
    proof that a path is there."""
    rid = mcp._route_id(c.conn, a.route) if a.route else None
    told = tracks.listing(c.conn, a.area, rid, season=a.season)
    return {"tracks": told, "count": len(told), "compared": tracks.compared(c.conn, a.area, season=a.season)}


class LayOnTrack(mcp.Args):
    stretch: mcp.Stretch
    track: str | None = Field(None, max_length=40, description="The id of a track, from `route_tracks`. Left out: "
                                                               "say which tracks pass both ends of the stretch")
    dry_run: mcp.DryRun = True


@mcp.tool("Lay a stretch on a GPX track", changes=True, feature="tracks", lines=True)
def lay_on_track(c: mcp.Call, a: LayOnTrack) -> dict:
    """Lay a stretch on a GPX track that somebody walked: its line becomes the track's way between the stretch's two
    ends (the track cleaned; the ends stay where they are). Without a track, the tracks that pass both ends within
    60 m, each with the length the stretch would have. Dry, it says what it would do. A track is where somebody
    walked that day, as their device logged it some metres off: say so, and lay a stretch on one only where the
    person has said that is the way. Every route on the stretch moves with it."""
    if not a.track:
        found = routes.tracks_along(c.conn, a.stretch)
        return {"tracks": [{k: t[k] for k in ("track", "length_m", "was_m", "ends_m")} for t in found]}
    told = routes.on_track(c.conn, a.stretch, c.author, a.track, dry_run=a.dry_run)
    told.pop("geometry")
    return told

"""Query parameters that many endpoints take alike."""
from __future__ import annotations

from typing import Annotated

from fastapi import Path, Query

from stiflyt2 import seasons

AREA = "^[A-Za-z]{3}$"      # an area: the three letters the codes of its routes begin with

# The season asked for: the summer's routes unless the winter's (DNT's winter routes) are.
Season = Annotated[seasons.Season, Query(description="summer, or winter: DNT's winter routes")]
# An area: in the address (/areas/bre), asked for, or asked for and left out for all of them.
AreaPath = Annotated[str, Path(pattern=AREA)]
AreaQuery = Annotated[str, Query(pattern=AREA)]
AreaOrAll = Annotated[str | None, Query(pattern=AREA)]
# The id of something kept (an issue, a photo, a report, a track, a winter period) in the address.
IdPath = Annotated[str, Path(max_length=40)]
# A position: longitude and latitude, WGS84.
Lon = Annotated[float, Query(ge=-180, le=180)]
Lat = Annotated[float, Query(ge=-90, le=90)]

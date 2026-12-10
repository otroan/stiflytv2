"""The field page: Stiflyt on a phone, out on the routes, also where there is no connection. The feature `field`.

A page of its own (`/felt`), made for a phone held in one hand: the map where one stands, which route of ours
that is, and two things to do there: say what is wrong (an issue at that spot on the route) and take a photo.
It can be put on the phone's home screen and opened as an app.

Out of reach of the network it goes on working with what it last had: the page itself, the routes, and the map
one has looked at (a service worker keeps them on the phone). What is said or photographed meanwhile waits on the
phone and is sent when the network is back, in the order it was made. Nothing of the routes is changed from here:
that is the route editor's, with its own way of saving.

What the page sends is the features `issues` and `photos`, with the role they ask for: the field page asks for
nothing more of the service than the pages already do.
"""
from __future__ import annotations

from stiflyt2 import features

features.feature("field", "use Stiflyt on a phone in the field: the map where one stands, and issues and photos "
                          "sent when there is a connection", "ask to be given the feature `field`")

# What the page keeps on the phone: the map seen, at most this many tiles (about 25 kB each).
MAP_TILES = 15000

# Where the page is, and what a phone fetches to make it an app: reached without being signed in (`api/auth.py`),
# since a phone asks for some of it without the sign-in. None of it holds anything but how the page looks.
PAGE, MANIFEST, WORKER = "/felt", "/felt.webmanifest", "/felt-sw.js"
ICONS = ("icon-180.png", "icon-192.png", "icon-512.png", "icon-maskable-512.png")
OPEN = (MANIFEST, WORKER, *(f"/static/felt/{i}" for i in ICONS))

// The field page's service worker. The service makes it from this file (api/field.py), putting in the version, the
// files the page is made of and how many map tiles to keep. It keeps on the phone what the page needs to work
// without a connection:
//
// - the page and its scripts, one version at a time, taken from the phone first: a new version comes as a new
//   worker, which takes all the files in one go;
// - what the service last said (the routes, the areas, who one is): asked of the network first, and what was kept
//   shown when the network does not answer within a few seconds, or answers that one is signed out (except for who
//   one is: the page must know that);
// - the photos seen, small and large: taken from the phone first, as a photo never changes;
// - the map, kept on the server from Kartverket's (stiflyt2.basemap): taken from the phone first. What has been looked
//   at is kept up to a number of tiles, the oldest let go; an area's map taken along (the page puts it in a store
//   of its own, felt-area-<area>) is kept until the person lets it go.
//
// What is sent (a POST and the like) goes to the network as it is. What could not be sent is kept by the page.
const VERSION = "__VERSION__", SHELL = __SHELL__, MAP_TILES = __TILES__;
const PAGE = `felt-page-${VERSION}`, DATA = "felt-data", MAP = "felt-map", PHOTOS = "felt-photos";
const WAIT_MS = 6000;
const TILE = /^\/api\/v1\/basemap\/[a-z]+\/\d+\/\d+\/\d+\.(png|webp)$/;
const PHOTO = /^\/api\/v1\/photos\/[0-9a-f-]{36}\/(thumb|1600)$/;       // a photo never changes under its id
const MOST_PHOTOS = 4000;
const ANY = { ignoreVary: true, ignoreSearch: false };

self.addEventListener("install", e => {
  e.waitUntil((async () => {
    const cache = await caches.open(PAGE);
    await cache.addAll(SHELL.map(u => new Request(u, { cache: "reload", ...(u.startsWith("http") ? { mode: "cors", credentials: "omit" } : {}) })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", e => {
  e.waitUntil((async () => {
    for (const name of await caches.keys()) if (name.startsWith("felt-page-") && name !== PAGE) await caches.delete(name);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", e => {
  const q = e.request;
  if (q.method !== "GET") return;
  const url = new URL(q.url);
  if (url.origin === self.location.origin) {
    if (q.mode === "navigate" && url.pathname === "/felt") e.respondWith(ofPage(new Request("/felt")));
    else if (SHELL.includes(url.pathname)) e.respondWith(ofPage(q));
    else if (TILE.test(url.pathname)) e.respondWith(url.searchParams.has("pack") ? fetch(q) : tile(q));
    else if (PHOTO.test(url.pathname)) e.respondWith(photo(q));
    else if (url.pathname.startsWith("/api/v1/") && !url.pathname.startsWith("/api/v1/auth/log")) {
      // One answer for the page and a copy to keep, made as soon as it comes, before either is read.
      const both = fetch(q).then(r => [r, r.clone()]);
      e.waitUntil(both.then(([, copy]) => keep(q, url, copy)).catch(() => {}));
      e.respondWith(fromData(q, url, both.then(([r]) => r)));
    }
  } else if (SHELL.includes(url.href)) e.respondWith(ofPage(q));
});

async function ofPage(q) {
  return (await caches.match(q, { ...ANY, cacheName: PAGE })) || fetch(q);
}

// What the service says is kept, when it is said in full and in JSON, and a route's GPX. A few stretches read anew after a change are
// not kept apart: the lines in full are.
async function keep(q, url, r) {
  if (r.ok && !url.searchParams.has("edges") && /json|gpx/.test(r.headers.get("content-type") || ""))
    await (await caches.open(DATA)).put(q, r);
}

async function fromData(q, url, network) {
  const kept = await caches.match(q, { ...ANY, cacheName: DATA });
  if (!kept) return network;
  const said = await Promise.race([network.catch(() => null), new Promise(r => setTimeout(r, WAIT_MS, null))]);
  if (!said) return kept;
  if ((said.status === 401 && url.pathname !== "/api/v1/auth/me") || said.status >= 500) return kept;
  return said;
}

let added = 0;
async function tile(q) {
  const kept = await caches.match(q, ANY);           // in the map seen, or in an area's map taken along
  if (kept) return kept;
  const cache = await caches.open(MAP);
  const r = await fetch(q);
  if (r.ok && r.type !== "opaque") {
    await cache.put(q, r.clone());
    if (++added % 250 === 0) trim(cache);
  }
  return r;
}

async function trim(cache) {
  const keys = await cache.keys();
  for (const k of keys.slice(0, Math.max(0, keys.length - MAP_TILES))) await cache.delete(k);
}

let photosAdded = 0;
async function photo(q) {
  const cache = await caches.open(PHOTOS), kept = await cache.match(q, ANY);
  if (kept) return kept;
  const r = await fetch(q);
  if (r.ok) {
    await cache.put(q, r.clone());
    if (++photosAdded % 100 === 0) cache.keys().then(keys => Promise.all(keys.slice(0, Math.max(0, keys.length - MOST_PHOTOS)).map(k => cache.delete(k))));
  }
  return r;
}

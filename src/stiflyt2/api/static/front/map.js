// The front page's map: the routes in use, the one open, the sign sites, and what a click on it means.
const empty = { type: "FeatureCollection", features: [] };
const GLACIER = css("--ice");   // a route over a glacier: the same colour on every map (`--ice`; F11 of the review)
const WATER = "#0d3b8c";        // the dark blue of a route over water: by boat, dashed where a glacier is dotted
const NOT_ON_FOOT = ["literal", ["glacier", "water"]];      // drawn apart from the routes walked on a path
const NOTICE_RED = "#c62828", ISSUE_AMBER = "#ef8f00", ISSUE_DONE = "#9aa5ad";     // an issue: a notice to walkers, work, done
const PHOTO_BLUE = "#3949ab";   // where a photo was taken
const OWNED_PURPLE = "#7b3fa0"; // a property: its parcel, and where a route crosses it
const GONE_GREY = "#7a8691";    // a discontinued route, open: grey and dotted, plainly not one to walk
const MANUAL = "#ff1fce";       // a route on the manual list, for a person to look at: a glaring magenta band under it
const SKETCH = "#8a6a3a";       // a sketch, laid out roughly by a script: brown and dashed, plainly not looked at
const OPEN_WIDTH = ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 7];        // the open route
const SINCE_WIDTH = ["interpolate", ["linear"], ["zoom"], 8, 2.5, 15, 6];     // how long since a stretch was done
// A line some route in use runs over. One that only discontinued routes run over is there for the route that is open.
const IN_USE_HERE = ["!=", ["get", "unused"], true];
// The colour of the routes of the season shown: the summer's red, the winter's blue.
const seasonColour = () => season === "winter" ? WINTER_COLOUR : css("--sign");
// The routes' lines: in the winter by where each route stands on the day chosen (today), open in the winter's blue and
// the others paler (`winter` of the tiles); in the summer the summer's colour.
const routeLineColour = () => season === "winter"
  ? ["match", ["get", "winter"], ...WINTER_SHADES.slice(0, -1).flatMap(([n, c]) => [n, c]), WINTER_SHADES.at(-1)[1]] : seasonColour();

const map = new maplibregl.Map({
  container: "map", hash: true, center: [7.6, 61.7], zoom: 9, maxZoom: 19,
  style: {
    version: 8, glyphs: `${location.origin}/static/vendor/glyphs-1/{fontstack}/{range}.pbf`,
    sources: {
      ...baseSources(),
      // The routes of ours, as tiles made for the season (`/api/v1/tiles/owned`): the page holds none of the lines.
      routes: { type: "vector", tiles: [routeTilesUrl(seasonAsked(), "")], maxzoom: 14 }, sites: { type: "geojson", data: empty }, rays: { type: "geojson", data: empty },
      places: { type: "geojson", data: empty }, entries: { type: "geojson", data: empty }, "entry-lines": { type: "geojson", data: empty }, "entry-pick": { type: "geojson", data: empty }, since: { type: "geojson", data: empty }, owned: { type: "geojson", data: empty },
      // The property map, from zoom 13: drawn among the owners, where a click asks who owns the ground.
      parcels: { type: "vector", minzoom: 13, maxzoom: 15, tiles: [`${API}tiles/parcels/{z}/{x}/{y}.mvt`] }, photos: { type: "geojson", data: empty, cluster: true, clusterRadius: 42, clusterMaxZoom: 17 },
    },
    layers: [
      ...baseLayers(),
      { id: "route-hot", type: "line", source: "routes", "source-layer": "routes", filter: ["in", "|none|", ["get", "ids"]], layout: { "line-cap": "round", "line-join": "round" }, paint: { "line-color": "#f5c400", "line-width": 9 } },
      // An issue along a stretch is a band under the route (the feature `issues`): red for a notice to walkers.
      { id: "entry-lines", type: "line", source: "entry-lines", layout: { visibility: "none", "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ["case", ["!", ["get", "open"]], ISSUE_DONE, ["get", "notice"], NOTICE_RED, ISSUE_AMBER],
                 "line-width": ["interpolate", ["linear"], ["zoom"], 8, 5, 15, 14], "line-opacity": ["case", ["get", "chosen"], 0.7, 0.4] } },
      // The parts of an issue while they are chosen: the same band, stronger.
      { id: "entry-pick", type: "line", source: "entry-pick", filter: ["==", ["geometry-type"], "LineString"], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": ISSUE_AMBER, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 6, 15, 16], "line-opacity": 0.7 } },
      // A property (the feature `landowners`): every parcel, faintly, among the owners; the parcel clicked, under the routes.
      { id: "parcels-fill", type: "fill", source: "parcels", "source-layer": "parcels", minzoom: 13, layout: { visibility: "none" },
        paint: { "fill-color": OWNED_PURPLE, "fill-opacity": 0.04 } },
      { id: "parcels-edge", type: "line", source: "parcels", "source-layer": "parcels", minzoom: 13, layout: { visibility: "none" },
        paint: { "line-color": OWNED_PURPLE, "line-opacity": 0.35, "line-width": ["interpolate", ["linear"], ["zoom"], 13, 0.5, 16, 1.2] } },
      { id: "owned-fill", type: "fill", source: "owned", filter: ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon"]]], paint: { "fill-color": OWNED_PURPLE, "fill-opacity": 0.12 } },
      { id: "owned-edge", type: "line", source: "owned", filter: ["in", ["geometry-type"], ["literal", ["Polygon", "MultiPolygon"]]], paint: { "line-color": OWNED_PURPLE, "line-width": 2 } },
      // Over a glacier a route is blue round dots: there is no path there, and it is crossed as the ice lies.
      // Over water it is dark blue dashes: a boat, or a crossing.
      // A winter route on a white edge: apart from the rivers.
      // The discontinued routes, where no route in use runs: grey and dotted, there to be seen and opened, not walked.
      { id: "routes-gone", type: "line", source: "routes", "source-layer": "routes", filter: ["all", ["!=", ["get", "gone_ids"], "||"], ["==", ["get", "unused"], true]],
        layout: { "line-join": "round" }, paint: { "line-color": GONE_GREY, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.5, 15, 3.5], "line-dasharray": [1, 1.6], "line-opacity": 0.85 } },
      // The routes on the manual list, for a person to look at: a wide magenta band under them, when asked for.
      { id: "routes-manual", type: "line", source: "routes", "source-layer": "routes", filter: ["!=", ["get", "manual_ids"], "||"],
        layout: { "line-cap": "round", "line-join": "round", visibility: "none" },
        paint: { "line-color": MANUAL, "line-width": ["interpolate", ["linear"], ["zoom"], 6, 5, 10, 8, 15, 16], "line-opacity": 0.6 } },
      { id: "routes-edge", type: "line", source: "routes", "source-layer": "routes", filter: ["all", IN_USE_HERE, ["!", ["in", ["get", "kind"], NOT_ON_FOOT]]], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": "#fff", "line-width": ROUTE_EDGE.summer, "line-opacity": 0.9 } },
      { id: "routes", type: "line", source: "routes", "source-layer": "routes", filter: ["all", IN_USE_HERE, ["!", ["in", ["get", "kind"], NOT_ON_FOOT]]], layout: { "line-join": "round" }, paint: { "line-color": css("--sign"), "line-width": ROUTE_WIDTH.summer, "line-opacity": 0.75 } },
      { id: "routes-ice", type: "line", source: "routes", "source-layer": "routes", filter: ["all", IN_USE_HERE, ["==", ["get", "kind"], "glacier"]], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": GLACIER, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 2.5, 15, 5], "line-dasharray": [0, 2], "line-opacity": 0.75 } },
      { id: "routes-water", type: "line", source: "routes", "source-layer": "routes", filter: ["all", IN_USE_HERE, ["==", ["get", "kind"], "water"]], layout: { "line-join": "round" },
        paint: { "line-color": WATER, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 2, 15, 4], "line-dasharray": [2.5, 1.5], "line-opacity": 0.8 } },
      // The sketches (laid out roughly by a script from a guide): only when asked for, thin, brown and dashed.
      { id: "routes-sketch", type: "line", source: "routes", "source-layer": "routes", filter: ["!=", ["get", "sketch_ids"], "||"],
        layout: { "line-join": "round", visibility: "none" }, paint: { "line-color": SKETCH, "line-width": 2, "line-dasharray": [2, 2], "line-opacity": 0.8 } },
      // How long since each stretch was inspected, or had a work party (the feature `reports`): the latest on top.
      { id: "since", type: "line", source: "since", layout: { "line-cap": "round", "line-join": "round", "line-sort-key": ["get", "t"] },
        paint: { "line-color": ["get", "colour"], "line-width": SINCE_WIDTH } },
      { id: "route-open", type: "line", source: "routes", "source-layer": "routes", filter: ["in", "|none|", ["get", "ids"]], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": css("--sign"), "line-width": OPEN_WIDTH } },
      { id: "route-open-ice", type: "line", source: "routes", "source-layer": "routes", filter: ["in", "|none|", ["get", "ids"]], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": GLACIER, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 5, 15, 8], "line-dasharray": [0, 1.8] } },
      { id: "route-open-water", type: "line", source: "routes", "source-layer": "routes", filter: ["in", "|none|", ["get", "ids"]], layout: { "line-join": "round" },
        paint: { "line-color": WATER, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 7], "line-dasharray": [2.5, 1.2] } },
      // Where the route open crosses the property pointed at in its list.
      { id: "owned-along", type: "line", source: "owned", filter: ["in", ["geometry-type"], ["literal", ["LineString", "MultiLineString"]]], layout: { "line-cap": "round", "line-join": "round" },
        paint: { "line-color": OWNED_PURPLE, "line-width": ["interpolate", ["linear"], ["zoom"], 8, 4, 15, 9], "line-opacity": 0.85 } },
      { id: "places", type: "circle", source: "places", minzoom: 10, paint: { "circle-radius": 3, "circle-color": "#fff", "circle-stroke-color": css("--ink"), "circle-stroke-width": 1.5 } },
      { id: "place-names", type: "symbol", source: "places", minzoom: 12,
        layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": 11, "text-offset": [0, 1], "text-anchor": "top" },
        paint: { "text-color": css("--muted"), "text-halo-color": "#fff", "text-halo-width": 1.5 } },
      { id: "rays-hot", type: "line", source: "rays", filter: ["==", ["get", "hot"], true], paint: { "line-color": "#f5c400", "line-width": 9 } },
      { id: "rays", type: "line", source: "rays", paint: { "line-color": css("--ink"), "line-width": 3 } },
      { id: "ray-text", type: "symbol", source: "rays", minzoom: 15,
        layout: { "symbol-placement": "line-center", "text-field": ["get", "text"], "text-font": ["Open Sans Semibold"], "text-size": 12, "text-offset": [0, -0.9], "text-allow-overlap": true },
        paint: { "text-halo-color": "#fff", "text-halo-width": 2 } },
      { id: "sites", type: "circle", source: "sites",
        paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 8, 4, 14, 8],
                 // What is going on at a site: signs on the order, signs ordered and not up yet, or no signs there at all.
                 "circle-color": ["match", ["get", "state"], "order", "#e65100", "waiting", "#00796b", "none", "#b9c1c7", "#fff"],
                 "circle-stroke-color": ["case", ["get", "open"], css("--ink"), css("--sign")], "circle-stroke-width": ["case", ["get", "open"], 3.5, 2] } },
      { id: "site-names", type: "symbol", source: "sites", minzoom: 10,
        layout: { "text-field": ["get", "name"], "text-font": ["Open Sans Semibold"], "text-size": 12, "text-offset": [0, 1.2], "text-anchor": "top" },
        paint: { "text-halo-color": "#fff", "text-halo-width": 1.5 } },
      // An issue at a spot, or of a whole route (at its middle): amber, red for a notice, grey when done.
      { id: "entries", type: "circle", source: "entries", layout: { visibility: "none" },
        paint: { "circle-radius": ["case", ["get", "chosen"], 9, ["get", "open"], 6.5, 4.5],
                 "circle-color": ["case", ["!", ["get", "open"]], ISSUE_DONE, ["get", "notice"], NOTICE_RED, ISSUE_AMBER],
                 "circle-stroke-color": ["case", ["get", "chosen"], css("--ink"), "#fff"], "circle-stroke-width": ["case", ["get", "chosen"], 3, 1.5] } },
      // Where a photo was taken (the feature `photos`); photos near each other are one circle with their number.
      { id: "photo-groups", type: "circle", source: "photos", filter: ["has", "point_count"], layout: { visibility: "none" },
        paint: { "circle-radius": ["step", ["get", "point_count"], 11, 10, 14, 50, 18], "circle-color": PHOTO_BLUE, "circle-opacity": 0.9,
                 "circle-stroke-color": "#fff", "circle-stroke-width": 2 } },
      { id: "photo-counts", type: "symbol", source: "photos", filter: ["has", "point_count"], layout: { visibility: "none",
          "text-field": ["get", "point_count_abbreviated"], "text-font": ["Open Sans Semibold"], "text-size": 12, "text-allow-overlap": true },
        paint: { "text-color": "#fff" } },
      { id: "photos", type: "circle", source: "photos", filter: ["!", ["has", "point_count"]], layout: { visibility: "none" },
        paint: { "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 4, 16, 6.5], "circle-color": PHOTO_BLUE, "circle-stroke-color": "#fff", "circle-stroke-width": 1.5 } },
      { id: "entry-pick-at", type: "circle", source: "entry-pick", filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-radius": 7, "circle-color": "#fff", "circle-stroke-color": ISSUE_AMBER, "circle-stroke-width": 3 } },
    ],
  },
});
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
map.addControl(new BaseControl(), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-right");
// What is drawn waits for the map's style once. After that it is drawn at once, also while the map is busy with something else.
let styled = false;
const waiting_for_style = [];
map.once("load", () => { styled = true; for (const draw of waiting_for_style.splice(0)) draw(); });
const whenLoaded = draw => { if (styled) draw(); else waiting_for_style.push(draw); };
// A sign post, among the routes and what one looks at them through: a post with a board, standing on its spot and
// tall enough to show over the photos taken there and the issues reported there. Drawn here, as the map has no
// such sign. The board is coloured by what goes on at the site, as the circles among the signs are.
const POST_BOARDS = { "": "#fff", order: "#e65100", waiting: "#00796b", none: "#b9c1c7" };
function postImage(fill) {
  const k = document.createElement("canvas"), g = k.getContext("2d");
  k.width = 64; k.height = 80;
  const board = () => { g.beginPath(); g.moveTo(20, 7); g.lineTo(47, 7); g.lineTo(59, 18); g.lineTo(47, 29); g.lineTo(20, 29); g.closePath(); };
  const post = from => { g.beginPath(); g.moveTo(32, from); g.lineTo(32, 75); g.stroke(); };
  g.lineJoin = "round"; g.lineCap = "round";
  g.strokeStyle = "#fff"; g.lineWidth = 10; post(20);              // a white edge, to stand out from the lines of the map
  g.lineWidth = 8; board(); g.stroke();
  g.strokeStyle = css("--ink"); g.lineWidth = 5; post(26);
  g.fillStyle = fill; g.strokeStyle = css("--sign"); g.lineWidth = 3.5; board(); g.fill(); g.stroke();
  return g.getImageData(0, 0, k.width, k.height);
}
const POST_SIZES = [10, 0.6, 13, 0.85, 15, 1];       // zoom, size: the post grows as one comes nearer
// The sign post whose board the pointer is on, if any. The board stands over whatever else is at the spot (photos,
// an issue), so there it is the post that is meant; at its foot it is those, as they lie on the spot itself.
function postBoardAt(point) {
  if (!map.getLayer("site-posts") || map.getLayoutProperty("site-posts", "visibility") !== "visible") return null;
  const z = map.getZoom(), [z0, s0, z1, s1, z2, s2] = POST_SIZES;
  const size = z <= z0 ? s0 : z <= z1 ? s0 + (z - z0) / (z1 - z0) * (s1 - s0) : z <= z2 ? s1 + (z - z1) / (z2 - z1) * (s2 - s1) : s2;
  for (const f of map.queryRenderedFeatures(point, { layers: ["site-posts"] })) {
    const foot = map.project(f.geometry.coordinates), dx = (point.x - foot.x) / size, dy = (point.y - foot.y) / size;
    if (dx >= -8 && dx <= 15 && dy >= -39 && dy <= -23) return f;
  }
  return null;
}
whenLoaded(() => {
  for (const [state, fill] of Object.entries(POST_BOARDS)) map.addImage(`signpost-${state}`, postImage(fill), { pixelRatio: 2 });
  map.addLayer({ id: "site-posts", type: "symbol", source: "sites", minzoom: 10,
    layout: { visibility: "none", "icon-image": ["concat", "signpost-", ["get", "state"]], "icon-anchor": "bottom", "icon-allow-overlap": true, "icon-ignore-placement": true,
              "icon-size": ["interpolate", ["linear"], ["zoom"], ...POST_SIZES],
              "text-field": ["step", ["zoom"], "", 11, ["get", "name"]], "text-font": ["Open Sans Semibold"], "text-size": 11, "text-anchor": "top", "text-offset": [0, 0.3], "text-optional": true },
    paint: { "text-color": css("--ink"), "text-halo-color": "#fff", "text-halo-width": 1.5 } });
});
function drawMap() {
  whenLoaded(() => {
    // Among the routes, the issues, the reports and the photos the sign sites are sign posts to click, which a
    // button among the map's own hides and shows; among the signs they say what is going on at each.
    const among = POSTS_AMONG.includes(view), posts = among && Boolean(area && found);
    map.setLayoutProperty("sites", "visibility", among ? "none" : "visible");
    map.setLayoutProperty("site-names", "visibility", among ? "none" : "visible");
    map.setLayoutProperty("site-posts", "visibility", posts && postsShown ? "visible" : "none");
    postControl.box.hidden = !posts;
    postSwitch.setAttribute("aria-pressed", String(postsShown));
    postSwitch.title = postsShown ? tx("Hide the sign posts on the map") : tx("Show the sign posts on the map");
    postSwitch.setAttribute("aria-label", postSwitch.title);
    // The routes of the area stand out; those of other areas are there to be seen past.
    const others = area ? ["case", ["in", `|${area}|`, ["get", "areas"]], 0.9, 0.3] : 0.9;
    for (const id of ["routes", "routes-ice", "routes-water"]) map.setPaintProperty(id, "line-opacity", others);
    map.setPaintProperty("routes-gone", "line-opacity", area ? ["case", ["in", `|${area}|`, ["get", "areas"]], 0.85, 0.3] : 0.85);
    // A winter route is blue, thicker, on a white edge: another season's line, staked over lakes and bogs.
    const winter = season === "winter", routeColour = seasonColour();
    // In the winter, by where each route stands on the day chosen (today): open in the winter's blue, the others paler.
    map.setPaintProperty("routes", "line-color", routeLineColour());
    map.setPaintProperty("routes", "line-width", ROUTE_WIDTH[winter ? "winter" : "summer"]);
    map.setPaintProperty("routes-edge", "line-width", ROUTE_EDGE[winter ? "winter" : "summer"]);
    map.setPaintProperty("routes-edge", "line-opacity", area ? ["case", ["in", `|${area}|`, ["get", "areas"]], 0.9, 0.3] : 0.9);
    // The route that is open. A discontinued one is grey and dotted: there, and plainly not one to walk.
    const walked = route && routeCalled(route), sketch = Boolean(walked && walked.sketch), gone = Boolean(walked && (walked.discontinued || sketch));
    const mine = ["in", `|${walked ? walked.id : "none"}|`, ["get", sketch ? "sketch_ids" : gone ? "gone_ids" : "ids"]];
    map.setLayoutProperty("routes-sketch", "visibility", typeof sketchesShown !== "undefined" && sketchesShown ? "visible" : "none");
    map.setLayoutProperty("routes-manual", "visibility", typeof manualShown !== "undefined" && manualShown ? "visible" : "none");
    // Among the reports the open route is an outline, ice and all: the colour of how long since it was done is in it.
    const outline = view === "reports";
    map.setPaintProperty("route-open", "line-color", outline ? css("--ink") : gone ? GONE_GREY : routeColour);
    map.setPaintProperty("route-open", "line-dasharray", gone && !outline ? [0.5, 1.7] : null);
    map.setPaintProperty("route-open", "line-width", outline ? 2.5 : OPEN_WIDTH);
    map.setPaintProperty("route-open", "line-gap-width", outline ? SINCE_WIDTH : 0);
    map.setFilter("route-open", outline ? mine : ["all", mine, ["!", ["in", ["get", "kind"], NOT_ON_FOOT]]]);
    map.setFilter("route-open-ice", outline ? ["in", "|none|", ["get", "ids"]] : ["all", mine, ["==", ["get", "kind"], "glacier"]]);
    map.setFilter("route-open-water", outline ? ["in", "|none|", ["get", "ids"]] : ["all", mine, ["==", ["get", "kind"], "water"]]);
    map.setFilter("routes-ice", ["all", IN_USE_HERE, ["!", mine], ["==", ["get", "kind"], "glacier"]]);     // the open route's own dots alone: two rows of dots smear
    map.setFilter("routes-water", ["all", IN_USE_HERE, ["!", mine], ["==", ["get", "kind"], "water"]]);
    map.getSource("sites").setData({ type: "FeatureCollection", features: (found ? found.sites : []).map(s => ({ type: "Feature",
      properties: { key: s.key, name: s.name || (s.near ? `by ${s.near.name}` : ""), state: s.no_signs ? "none" : onOrder(s) ? "order" : waiting(s) ? "waiting" : "", open: s.key === open }, geometry: { type: "Point", coordinates: [s.lon, s.lat] } })) });
    for (const m of stakes) m.remove();
    stakes = [];
    const site = found && found.sites.find(s => s.key === open), rays = [];
    for (const post of site ? site.posts : []) {
      if (post.taken_out) continue;
      const number = site.posts.indexOf(post) + 1;
      const stake = el("div", { class: `stake${post.assumed ? " assumed" : ""}${me.operates ? "" : " fixed"}`,
        title: tx`Post ${number}${post.assumed ? tx(", where it is assumed to stand") : ""}${me.operates ? tx(". Drag it to where it stands: the arrows follow.") : ""}` },
        site.posts.length > 1 ? String(number) : "");
      const marker = new maplibregl.Marker({ element: stake, draggable: me.operates }).setLngLat([post.lon, post.lat]).addTo(map);
      marker.on("drag", () => arrowsAhead(site, post, marker.getLngLat()));       // the arrows follow while it is held
      marker.on("dragend", () => { aheadDone(); const at = marker.getLngLat(); change(() => send("PATCH", `signs/posts/${post.key}`, { lon: at.lng, lat: at.lat })); });
      stakes.push(marker);
      const ways = new Map();                     // the signs of a post by the way they point: one line for each way
      for (const sign of post.signs) if (!sign.taken_out && sign.bearing !== null) ways.set(sign.bearing, [...(ways.get(sign.bearing) || []), sign]);
      for (const [bearing, signs] of ways) {
        const far = 28, b = bearing * Math.PI / 180, named = signs.filter(g => g.text);
        const text = named.length ? `${named[0].text}${named[0].km === null ? "" : ` ${kmText(named[0].km)}`}${signs.length > 1 ? tx`, and ${signs.length - 1} more` : ""}` : tx`${signs.length} with no name`;
        rays.push({ type: "Feature", properties: { text, post: post.key, bearing, hot: Boolean(hot && hot.post === post.key && hot.bearing === bearing) }, geometry: { type: "LineString", coordinates: [[post.lon, post.lat],
          [post.lon + far * Math.sin(b) / (111320 * Math.cos(post.lat * Math.PI / 180)), post.lat + far * Math.cos(b) / 111320]] } });
      }
    }
    drawn = rays;
    map.getSource("rays").setData({ type: "FeatureCollection", features: rays });
  });
}

map.on("click", e => {
  if (placing && placing.issue) { placedEntry(e); return; }
  if (placing && placing.photo) { placedPhoto(e); return; }
  if (placing && placing.trackCut) { placedTrackCut(e); return; }
  if (placing && placing.reportPart !== undefined) { placedReportPart(e); return; }
  if (placing === "site") { stopPlacing(); change(async () => { open = (await send("POST", "signs/sites", { area, lon: e.lngLat.lng, lat: e.lngLat.lat })).key; }); return; }
  if (placing && placing.to) {
    const wanted = { post: placing.to, lon: e.lngLat.lng, lat: e.lngLat.lat };
    stopPlacing();
    change(async () => {
      const got = await send("POST", "signs/destinations", wanted);
      if (got.needs !== "name") return;
      const name = prompt(tx("That is no place of yours, but a spot on a route. What is the sign to say?"), "");
      if (name && name.trim()) await send("POST", "signs/destinations", { ...wanted, name: name.trim() });
    });
    return;
  }
  if (placing) { const node = placing.node; stopPlacing(); change(() => send("POST", "signs/posts", { node, lon: e.lngLat.lng, lat: e.lngLat.lat })); return; }
  if (view === "planner") { if (!planIgnoreClick) planAt(e.lngLat); return; }      // anywhere: a point of the walk
  const box = [[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]];
  // Among the tracks a click on one opens it; off them it is a click on what else is there (a photo, a heritage site).
  if (view === "tracks") { const t = map.getLayer("tracks") && map.queryRenderedFeatures(box, { layers: ["tracks"] })[0]; if (t) { if (t.properties.id !== trackOpen) openTrack(t.properties.id); return; } }
  // Among the signs a site comes before the photos taken by it: they are there to be looked at beside it. So does
  // the board of a sign post elsewhere, which stands over them.
  const site = view === "signs" ? map.queryRenderedFeatures(box, { layers: ["sites"] })[0] : postBoardAt(e.point);
  if (site) { openSite(site.properties.key); return; }
  const shown = map.getLayoutProperty("photos", "visibility") === "visible";
  const group = shown && map.queryRenderedFeatures(box, { layers: ["photo-groups"] })[0];
  if (group) { openGroup(group); return; }
  const shot = shown && map.queryRenderedFeatures(box, { layers: ["photos"] })[0];
  if (shot) { openPhoto(shot.properties.id); return; }
  const issue = map.getLayoutProperty("entries", "visibility") === "visible" && map.queryRenderedFeatures(box, { layers: ["entries", "entry-lines"] })[0];
  if (issue) { openEntry(issue.properties.id); return; }
  const hit = map.queryRenderedFeatures(box, { layers: [view === "signs" ? "sites" : "site-posts"] })[0];
  if (hit) { openSite(hit.properties.key); return; }
  // A heritage site, where the click is on no route and means nothing else (among the owners it asks who owns the
  // ground there): what it is, and the way to what Riksantikvaren says of it.
  if (view !== "landowners" && view !== "authorities" && !(routesOpen() && routesAt(e.point).length)) { const h = heritageAt(box); if (h) { showHeritage(h, e.lngLat); return; } }
  if (!routesOpen()) return;
  // Among the routes, the reports and the issues a click on one opens it there; where several run together, it asks which.
  const at = routesAt(e.point);
  if (several) { several.remove(); several = null; }
  if (view === "landowners" && area && !at.length) { lookAt(e.lngLat); return; }      // off the routes: who owns it there
  if (view === "authorities" && area && !at.length) { authoritiesAt(e.lngLat); return; }      // off the routes: who manages the land there
  if (!area && at.length) visit({ area: at[0].code.slice(0, 3).toLowerCase() });
  else if (at.length === 1) showRoute(at[0].code);
  else if (at.length > 1) several = new maplibregl.Popup({ closeButton: false, maxWidth: "300px" }).setLngLat(e.lngLat).setDOMContent(el("div", {},
    el("div", { class: "sub" }, tx`${at.length} routes go here.`),
    el("ul", {}, ...at.map(r => el("li", {}, el("button", { class: "link", onclick: () => showRoute(r.code) }, r.code), r.name ? ` ${r.name}` : ""))))).addTo(map);
});
// What is under the pointer, said in a small box that follows it: the routes of a line, with their length, grading,
// climb, and whether they are closed or have open issues, and what the stretch is; an issue; a photo.
const tip = new maplibregl.Popup({ closeButton: false, closeOnClick: false, className: "map-tip", offset: 16, maxWidth: "320px" });
let tipSays = "";
const STRETCH = { trail: tx("path"), tractor_road: tx("tractor road"), road: tx("road"), glacier: tx("glacier"), water: tx("over water"), off_trail: tx("no path"), connector: tx("connector"), other: tx("other") };
function showTip(e) {
  const box = [[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]];
  const visible = id => map.getLayer(id) && map.getLayoutProperty(id, "visibility") !== "none";
  const hit = layers => { const on = layers.filter(visible); return on.length ? map.queryRenderedFeatures(box, { layers: on })[0] : null; };
  let key = "", body = null;
  const board = postBoardAt(e.point), under = board ? () => null : hit;
  const group = under(["photo-groups"]), shot = !group && under(["photos"]), issue = !group && !shot && under(["entries", "entry-lines"]);
  // A track says what it is among the tracks; elsewhere a route it runs along comes first, and it speaks beside them.
  const trackTip = f => { const t = (tracksAll || []).find(x => x.id === f.properties.id);
    return () => el("div", {}, el("strong", {}, f.properties.name), t ? el("div", { class: "sub" }, [walkedOn(t), t.length_m !== null ? km(t.length_m / 1000) : null, tx`added by ${t.made_by}`].filter(Boolean).join(", ")) : ""); };
  const stop = !group && !shot && !issue && under(["track-stops"]), track = !group && !shot && !issue && !stop && view === "tracks" && under(["tracks"]);
  const post = board || (!group && !shot && !issue && !stop && !track && hit(["site-posts"]));
  if (group) {
    key = `g${group.properties.cluster_id}`;
    body = () => el("div", {}, el("strong", {}, many(group.properties.point_count, "photo", "photos")), el("div", { class: "sub" }, tx("Click to come nearer")));
  } else if (shot) {
    const p = (photosAll || []).find(x => x.id === shot.properties.id);
    key = `p${shot.properties.id}`;
    body = () => el("div", { class: "tip-photo" }, p ? el("img", { src: photoUrl(p, "thumb"), alt: "", width: 96, height: 96 }) : "",
      el("div", {}, el("strong", {}, p && p.caption || tx("A photo")), p && whenTaken(p) ? el("div", { class: "sub" }, tx`Taken ${whenTaken(p)}`) : ""));
  } else if (stop) {
    key = `s${stop.properties.at}`;
    body = () => el("div", {}, el("strong", {}, tx`Stood still ${lasting(stop.properties.s)}`), el("div", { class: "sub" }, tx`From ${clock(stop.properties.at)}`));
  } else if (track) {
    key = `t${track.properties.id}`;
    body = trackTip(track);
  } else if (post) {
    const s = found && found.sites.find(x => x.key === post.properties.key);
    key = `post${post.properties.key}`;
    body = () => s ? el("div", {}, el("strong", {}, siteLabel(s)), el("div", { class: "sub" }, signsSaid(s)), el("div", { class: "sub" }, tx("Click to open the sign site")))
      : el("div", {}, tx("A sign site"));
  } else if (issue) {
    const x = (entries || []).find(y => y.id === issue.properties.id);
    key = `e${issue.properties.id}`;
    body = () => x ? el("div", {}, kindTag(x), " ", el("span", { class: "sub" }, placeSaid(x)), el("div", {}, x.text.length > 120 ? `${x.text.slice(0, 120)}…` : x.text)) : el("div", {}, tx("An issue"));
  } else {
    const at = routesAt(e.point), line = hit(["routes", "routes-ice", "routes-water", "routes-gone"]);
    if (at.length && !several) {
      const p = line ? line.properties : {};
      key = `r${at.map(r => r.id).join()}|${p.edge_id || ""}`;
      body = () => {
        const shown = at.slice(0, 3);
        const about = r => {
          if (r.on_foot_m === undefined) return "";
          const closed = typeof inForce === "function" ? inForce(r.id) : [], open = typeof entriesOn === "function" ? entriesOn(r.id).filter(x => x.open && !x.active) : [];
          return el("div", { class: "sub" }, [km(r.on_foot_m / 1000), r.grading && GRADING[r.grading] ? GRADING[r.grading].split(",")[0].toLowerCase() : null,
            r.up_m ? tx`${Math.round(r.up_m).toLocaleString(NUMBERS)} m up` : null].filter(Boolean).join(", "),
            ...closed.slice(0, 1).map(x => el("span", { class: "tip-closed" }, x.kind === "closed" ? tx(" Closed") : tx(" Warning"))),
            open.length ? ` ${many(open.length, "open issue", "open issues")}` : "");
        };
        return el("div", {},
          ...shown.map(r => el("div", { class: "tip-route" }, el("strong", {}, r.code), r.name ? ` ${r.name}` : "",
            r.discontinued ? el("span", { class: "sub" }, ` · ${tx("Discontinued")}`) : "", about(r))),
          at.length > shown.length ? el("div", { class: "sub" }, tx`and ${at.length - shown.length} more`) : "",
          p.kind ? el("div", { class: "sub tip-stretch" }, tx`This stretch: ${STRETCH[p.kind] || p.kind}, ${p.marked === true ? tx("marked") : p.marked === false ? tx("not marked") : tx("marking not said")}`
            + (at.length > 1 ? tx`, shared by ${at.length} routes` : "")) : "");
      };
    } else if (!at.length) {
      const beside = under(["tracks"]), old = !beside && under(["heritage-fill"]);
      if (beside) { key = `t${beside.properties.id}`; body = trackTip(beside); }
      else if (old) { key = `h${old.properties.id}`; body = () => heritageSaid(old.properties, false); }
    }
  }
  if (!body) { tip.remove(); tipSays = ""; return; }
  if (key !== tipSays) { tip.setDOMContent(body()); tipSays = key; }
  tip.setLngLat(e.lngLat);
  if (!tip.isOpen()) tip.addTo(map);
}
map.getCanvas().addEventListener("mouseleave", () => { tip.remove(); tipSays = ""; });
map.on("movestart", () => { tip.remove(); tipSays = ""; });
// Whether a click on a route opens it: in the parts a route opens in, and not while a report or an issue is being said.
const routesOpen = () => ROUTE_VIEWS.includes(view) && !reportAsk && !entryAsk;
// The routes in use that run where the map was clicked: of the area, or with none chosen, of any. Where none in use
// runs, the discontinued ones drawn there.
function routesAt(point) {
  const ids = new Map(), gone = new Map();
  for (const f of map.queryRenderedFeatures([[point.x - 5, point.y - 5], [point.x + 5, point.y + 5]], { layers: ["routes", "routes-ice", "routes-water", "routes-gone"] })) {
    const used = f.layer.id !== "routes-gone", codes = ((used ? f.properties.codes_in_use : f.properties.gone_codes) || "").split("|");
    (used ? f.properties.ids : f.properties.gone_ids).split("|").forEach((id, i) => { if (id) (used ? ids : gone).set(id, codes[i]); });
  }
  if (!ids.size && gone.size)
    return area ? (over ? (over.discontinued || []).filter(r => gone.has(r.id)) : []) : [...gone].filter(([, code]) => code).map(([id, code]) => ({ id, code }));
  return area ? (over ? over.routes.filter(r => ids.has(r.id)) : []) : [...ids].map(([id, code]) => ({ id, code }));
}
map.on("mousemove", e => {
  if (placing || map.isMoving()) { tip.remove(); tipSays = ""; return; }
  showTip(e);
  const issues = [...(map.getLayoutProperty("entries", "visibility") === "visible" ? ["entries", "entry-lines"] : []),
                  ...(map.getLayoutProperty("photos", "visibility") === "visible" ? ["photos", "photo-groups"] : []),
                  ...(view === "tracks" && map.getLayer("tracks") && !placing ? ["tracks"] : []),
                  ...(heritageShown && map.getLayer("heritage-fill") && view !== "landowners" && view !== "planner" ? ["heritage-fill"] : [])];
  // Among the owners every spot can be clicked: a hand where a property is drawn, else a crosshair (zoomed out, or none known).
  const owners = view === "landowners" && area && map.getLayoutProperty("parcels-fill", "visibility") === "visible";
  map.getCanvas().style.cursor = map.queryRenderedFeatures(e.point, { layers: [view === "signs" ? "sites" : "site-posts", ...issues] }).length || (routesOpen() && routesAt(e.point).length) ? "pointer"
    : owners ? (map.queryRenderedFeatures(e.point, { layers: ["parcels-fill"] }).length ? "pointer" : "crosshair") : view === "authorities" && area ? "crosshair" : view === "planner" ? (planDrag ? "grabbing" : map.getLayer("plan") && map.queryRenderedFeatures(e.point, { layers: ["plan", "plan-dashed"] }).length ? "grab" : "crosshair") : "";
  const ray = map.queryRenderedFeatures([[e.point.x - 5, e.point.y - 5], [e.point.x + 5, e.point.y + 5]], { layers: ["rays"] })[0];
  point(ray ? ray.properties.post : null, ray ? ray.properties.bearing : null);
});
// The map moves to what is chosen: a route ({ route: id }), the routes of an area ({ area }), or with no area all there
// are ({}). Where they are is asked of the server: the page holds only the tiles it shows.
async function fitTo(wanted, maxZoom) {
  try {
    const { bbox } = await get("owned/bounds", { season, area: wanted.area || null, route: wanted.route || null });
    if (!bbox) return false;
    map.fitBounds([[bbox[0], bbox[1]], [bbox[2], bbox[3]]], { padding: 60, maxZoom, animate: !calm });
    return true;
  } catch { return false; }
}
async function fit() {
  if (await fitTo(area ? { area } : {}, 13)) return;
  if (!found || !found.sites.length) return;
  const lons = found.sites.map(s => s.lon), lats = found.sites.map(s => s.lat);
  map.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]], { padding: 60, maxZoom: 13, animate: !calm });
}
let linesShown = null;            // the season and mark of the tiles on the map
async function showLines(of = season) {
  const { v } = await get("owned/routes.version"), on = of === "winter" ? winterDay() : null;
  if (linesShown === `${of}/${v}/${on}`) return;
  linesShown = `${of}/${v}/${on}`;
  whenLoaded(() => map.getSource("routes").setTiles([routeTilesUrl(of, v, on)]));
}
// Others change the routes too: once a minute the page asks whether the map shows them as they are.
setInterval(() => { if (document.visibilityState === "visible") showLines().catch(() => {}); }, 60000);
// The stretches drawn on the map just now (of the tiles loaded), as GeoJSON, each once: what the page knows of the
// lines, for whoever asks (the browser walk-through).
function shownLines() {
  const seen = new Map();
  for (const f of map.querySourceFeatures("routes", { sourceLayer: "routes" })) {
    // A line of the overview may be in several parts: each part a line of its own.
    const parts = f.geometry.type === "MultiLineString" ? f.geometry.coordinates : [f.geometry.coordinates];
    parts.forEach((coordinates, i) => {
      const key = `${f.properties.edge_id || `${f.properties.ids}${f.properties.kind}${seen.size}`}/${i}`;
      if (!seen.has(key)) seen.set(key, { type: "Feature", properties: f.properties, geometry: { type: "LineString", coordinates } });
    });
  }
  return { type: "FeatureCollection", features: [...seen.values()] };
}

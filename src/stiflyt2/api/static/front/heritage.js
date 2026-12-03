// Heritage sites (Riksantikvaren's, as the route editor draws them): a layer of their own on the front page's map,
// whatever part of the page is shown, from zoom 12. A button among the map's own switches them off and on, as the
// photos and the tracks are; the choice is remembered, and is the route editor's too. Pointing at one says what it
// is; a click on one, where it is on nothing of ours and means nothing else, gives the way to what Riksantikvaren
// says of it.
const HERITAGE_PURPLE = "#7b1fa2";      // the route editor's (its --heritage)
const HERITAGE_LAYERS = ["heritage-fill", "heritage-line", "heritage-zone"];
let heritageShown = localStorage.getItem("stiflyt2.heritage") !== "off";
// The looped square that road signs and maps mark a place worth seeing with.
const heritageSwitch = el("button", { type: "button", class: "heritage-switch", onclick: () => {
  heritageShown = !heritageShown;
  localStorage.setItem("stiflyt2.heritage", heritageShown ? "on" : "off");
  drawHeritage();
} }, svg("svg", { width: 18, height: 18, viewBox: "0 0 18 18", "aria-hidden": "true", style: "display:block;margin:auto" },
  svg("path", { d: "M7 7V5.2A1.8 1.8 0 1 0 5.2 7H11V5.2A1.8 1.8 0 1 1 12.8 7H11V11H12.8A1.8 1.8 0 1 1 11 12.8V11H7V12.8A1.8 1.8 0 1 1 5.2 11H7V7",
    fill: "none", stroke: "currentColor", "stroke-width": 1.4, "stroke-linejoin": "round" })));
const heritageControl = { onAdd() { this.box = el("div", { class: "maplibregl-ctrl maplibregl-ctrl-group" }, heritageSwitch); return this.box; }, onRemove() { this.box.remove(); } };
map.addControl(heritageControl, "top-right");

whenLoaded(() => {
  map.addSource("heritage", { type: "vector", minzoom: 12, maxzoom: 15, tiles: [`${API}tiles/heritage/{z}/{x}/{y}.mvt`], attribution: tx("© Riksantikvaren") });
  // Under everything of ours, over the map itself: a site filled, its edge, and the zone kept clear round it dashed.
  const site = ["!=", ["get", "kind"], "sikringssone"], off = { visibility: "none" };
  map.addLayer({ id: "heritage-fill", type: "fill", source: "heritage", "source-layer": "heritage", filter: site, layout: off,
    paint: { "fill-color": HERITAGE_PURPLE, "fill-opacity": 0.3 } }, "route-hot");
  map.addLayer({ id: "heritage-line", type: "line", source: "heritage", "source-layer": "heritage", filter: site, layout: off,
    paint: { "line-color": HERITAGE_PURPLE, "line-width": 1.2 } }, "route-hot");
  map.addLayer({ id: "heritage-zone", type: "line", source: "heritage", "source-layer": "heritage", filter: ["==", ["get", "kind"], "sikringssone"], layout: off,
    paint: { "line-color": HERITAGE_PURPLE, "line-width": 1, "line-dasharray": [2, 2] } }, "route-hot");
  drawHeritage();
});

function drawHeritage() {
  whenLoaded(() => {
    if (!map.getLayer("heritage-fill")) return;
    heritageSwitch.setAttribute("aria-pressed", String(heritageShown));
    heritageSwitch.title = heritageShown ? tx("Hide the heritage sites on the map") : tx("Show the heritage sites on the map (drawn from zoom 12)");
    heritageSwitch.setAttribute("aria-label", heritageSwitch.title);
    for (const id of HERITAGE_LAYERS) map.setLayoutProperty(id, "visibility", heritageShown ? "visible" : "none");
  });
}
// The heritage site at a spot on the map, where they are shown.
const heritageAt = box => heritageShown && map.getLayer("heritage-fill") ? map.queryRenderedFeatures(box, { layers: ["heritage-fill"] })[0] || null : null;
// What a heritage site is: its name, and what kind it is and how it is protected. With `linked`, the name is the way
// to what Riksantikvaren says of it.
function heritageSaid(p, linked) {
  const name = p.name || p.id || "", to = linked && typeof p.url === "string" && p.url.startsWith("https://");
  return el("div", {}, el("strong", {}, tx("Heritage site")),
    el("div", {}, to ? el("a", { href: p.url, target: "_blank", rel: "noopener" }, name) : name),
    el("div", { class: "sub" }, [p.category, p.protection].filter(Boolean).join(", ")),
    !linked && view !== "landowners" && view !== "planner" ? el("div", { class: "sub" }, tx("Click for what Riksantikvaren says of it")) : "");
}
let heritagePopup = null;
function showHeritage(f, at) {
  if (heritagePopup) heritagePopup.remove();
  heritagePopup = new maplibregl.Popup({ maxWidth: "300px" }).setLngLat(at).setDOMContent(heritageSaid(f.properties, true)).addTo(map);
}

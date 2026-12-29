// Heritage sites (Riksantikvaren's, as the route editor draws them): a layer of their own on the front page's map,
// whatever part of the page is shown, from zoom 12. A button among the map's own switches them off and on, as the
// photos and the tracks are; the choice is remembered, and is the route editor's too. Pointing at one says what it
// is; a click on one, where it is on nothing of ours and means nothing else, gives the way to what Riksantikvaren
// says of it.
let heritageShown = localStorage.getItem("stiflyt2.heritage") !== "off";
const [heritageSwitch, heritageControl] = mapSwitch("heritage", () => {
  heritageShown = !heritageShown;
  localStorage.setItem("stiflyt2.heritage", heritageShown ? "on" : "off");
  drawHeritage();
});
map.addControl(heritageControl, "top-right");

whenLoaded(() => {
  map.addSource("heritage", heritageSource());
  for (const layer of heritageLayers("none")) map.addLayer(layer, "route-hot");      // under everything of ours
  drawHeritage();
});

function drawHeritage() {
  whenLoaded(() => {
    if (!map.getLayer("heritage-fill")) return;
    heritageControl.box.hidden = false;
    saySwitch("heritage", heritageSwitch, heritageShown);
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

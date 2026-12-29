// DNT's trails without a route number (the feature `unnumbered`) on the front page: a layer among an area's routes, with a
// button among the map's own, and the list at the foot of the area. What they look like and what is said of them is
// shared with the route editor (maplayers.js), where a route is made of one.
const hasUnnumbered = () => (me.features || []).includes("unnumbered");
let unnumberedShown = localStorage.getItem("stiflyt2.unnumbered") !== "off";
const unnumberedSwitch = el("button", { type: "button", class: "unnumbered-switch", onclick: () => {
  unnumberedShown = !unnumberedShown;
  localStorage.setItem("stiflyt2.unnumbered", unnumberedShown ? "on" : "off");
  showUnnumbered();
} }, unnumberedMark());
const unnumberedControl = { onAdd() { this.box = el("div", { class: "maplibregl-ctrl maplibregl-ctrl-group", hidden: "" }, unnumberedSwitch); return this.box; }, onRemove() { this.box.remove(); } };
map.addControl(unnumberedControl, "top-right");
whenLoaded(() => {
  map.addSource("unnumbered", { type: "geojson", data: empty });
  for (const layer of unnumberedLayers()) map.addLayer(layer, "route-hot");      // under every route of ours
  drawUnnumbered();
  showUnnumbered();
});
const loadLost = () => loadUnnumbered(area, hasUnnumbered() && season === "summer");
function showUnnumbered() {
  whenLoaded(() => {
    if (!map.getLayer("unnumbered")) return;
    const here = Boolean(me) && hasUnnumbered() && Boolean(area) && view === "routes" && season === "summer";
    unnumberedControl.box.hidden = !here;
    unnumberedSwitch.setAttribute("aria-pressed", String(unnumberedShown));
    unnumberedSwitch.title = unnumberedShown ? tx("Hide DNT's trails without a route number") : tx("Show DNT's trails without a route number");
    unnumberedSwitch.setAttribute("aria-label", unnumberedSwitch.title);
    for (const id of UNNUMBERED_LAYERS) map.setLayoutProperty(id, "visibility", here && unnumberedShown ? "visible" : "none");
  });
}
let trailPopup = null;
function showTrail(at, where) {
  if (trailPopup) trailPopup.remove();
  trailPopup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(where).setDOMContent(trailSaid(at, () => trailPopup.remove())).addTo(map);
}

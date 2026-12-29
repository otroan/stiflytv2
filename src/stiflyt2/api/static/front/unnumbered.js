// DNT's trails without a route number (the feature `unnumbered`) on the front page: a layer among an area's routes, with a
// button among the map's own, and the list at the foot of the area. What they look like and what is said of them is
// shared with the route editor (maplayers.js), where a route is made of one.
const hasUnnumbered = () => (me.features || []).includes("unnumbered");
let unnumberedShown = localStorage.getItem("stiflyt2.unnumbered") !== "off";
const [unnumberedSwitch, unnumberedControl] = mapSwitch("unnumbered", () => {
  unnumberedShown = !unnumberedShown;
  localStorage.setItem("stiflyt2.unnumbered", unnumberedShown ? "on" : "off");
  showUnnumbered();
});
map.addControl(unnumberedControl, "top-right");
whenLoaded(() => {
  map.addSource("unnumbered", { type: "geojson", data: empty });
  for (const layer of unnumberedLayers()) map.addLayer(layer, "route-hot");      // under every route of ours
  drawUnnumbered();
  showUnnumbered();
});
// Those of the area; with none, those of the association chosen in the list of them (`associationsBox`).
let lostWhose = null;
function loadLost() {
  if (area) lostWhose = null;
  return loadUnnumbered(!hasUnnumbered() || season !== "summer" ? null : area ? { area } : lostWhose ? { association: lostWhose } : null);
}
// Among the areas: every association with how far such trails of its go, and how much of it is in no area, where no
// list by area shows it. One chosen has its trails on the map and in a list.
let whoseOpen = false;
function associationsBox() {
  if (!hasUnnumbered() || season !== "summer") return "";
  const box = el("div", { id: "unnumbered-whose" }), far = m => `${whole(m / 1000)} km`;
  const fill = () => {
    const A = lost.areas;
    box.replaceChildren(el("details", { class: "associations", style: "margin-top:10px", open: whoseOpen ? "" : false, ontoggle: e => { if (e.target !== e.currentTarget) return; whoseOpen = e.target.open; if (whoseOpen && !lost.areas) ask(); } },
      el("summary", {}, tx("DNT trails without a route number, by association")),
      !A ? el("div", { class: "sub" }, tx("Loading…")) : A.problem ? el("div", { class: "error" }, A.problem) : el("div", {},
        el("div", { class: "sub" }, tx("How far each goes in Turrutebasen under no route number, and how much of it is more than 15 km from any numbered route, in no area.")),
        lostWhose ? el("div", { class: "actions" }, el("strong", {}, lostWhose), el("button", { class: "btn", onclick: () => { lostWhose = null; loadLost(); showUnnumbered(); fill(); } }, tx("Close"))) : "",
        lostWhose ? unnumberedBox() : "",
        el("ul", {}, ...A.associations.map(a => { const choose = () => { lostWhose = a.name; lost.open = true; loadLost(); showUnnumbered(); fill(); };
          return el("li", { class: "hit" + (lostWhose === a.name ? " current" : ""), tabindex: 0, onclick: choose, onkeydown: enter(choose) },
            el("span", { class: "grow", style: "white-space:normal" }, a.name.replace(/^DNT ?\| ?/i, ""), a.parent ? el("span", { class: "sub" }, ` ${a.parent}`) : ""),
            el("span", { class: "far" }, far(a.length_m)), el("span", { class: "far", style: "min-width:92px;text-align:right" }, a.outside_m >= 500 ? tx`${far(a.outside_m)} in no area` : "")); })),
        el("details", {}, el("summary", { style: "font-weight:500" }, tx`Names that are not on DNT's list of associations (${A.not_listed.length})`),
          el("div", { class: "sub" }, tx("Held against the list on dnt.no. Those that do not say DNT are not counted as DNT's: an earlier name, a misspelling, or a turlag that is not DNT's.")),
          el("ul", {}, ...A.not_listed.map(n => el("li", { class: "sub", style: "display:flex;gap:8px" }, el("span", { class: "grow", style: "white-space:normal" }, n.name), n.dnt ? el("span", { class: "tag" }, "DNT") : "", el("span", {}, far(n.length_m)))))))));
  };
  const ask = async () => { try { lost.areas = await get("unnumbered/associations"); } catch (err) { lost.areas = { problem: err.message }; } fill(); };
  fill();
  if (whoseOpen && !lost.areas) ask();
  return box;
}
function showUnnumbered() {
  whenLoaded(() => {
    if (!map.getLayer("unnumbered")) return;
    const here = Boolean(me) && hasUnnumbered() && Boolean(area || lostWhose) && view === "routes" && season === "summer";
    unnumberedControl.box.hidden = !here;
    saySwitch("unnumbered", unnumberedSwitch, unnumberedShown);
    for (const id of UNNUMBERED_LAYERS) map.setLayoutProperty(id, "visibility", here && unnumberedShown ? "visible" : "none");
  });
}
let trailPopup = null;
function showTrail(at, where) {
  if (trailPopup) trailPopup.remove();
  trailPopup = new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(where).setDOMContent(trailSaid(at, () => trailPopup.remove())).addTo(map);
}

// The huts (the feature `huts`) on the front page: a layer whatever part is shown, with a button among the map's own,
// and what there is to settle of an area's huts at the foot of the area. Shared with the route editor (maplayers.js).
let hutsShown = localStorage.getItem("stiflyt2.huts") !== "off";
const hasHuts = () => (me.features || []).includes("huts");
const [hutSwitch, hutControl] = mapSwitch("huts", () => {
  hutsShown = !hutsShown;
  localStorage.setItem("stiflyt2.huts", hutsShown ? "on" : "off");
  drawHuts();
});
map.addControl(hutControl, "top-right");
whenLoaded(() => { map.addSource("huts", { type: "geojson", data: empty }); addHutImages(); map.addLayer(hutLayer(), "site-posts"); });
huts.may = () => ({ say: (me.features || []).includes("routes"), make: ["routes", "lines"].every(f => (me.features || []).includes(f)) });
function drawHuts() {
  whenLoaded(() => {
    const here = Boolean(me) && hasHuts();
    hutControl.box.hidden = !here;
    saySwitch("huts", hutSwitch, hutsShown);
    map.setLayoutProperty("huts", "visibility", here && hutsShown ? "visible" : "none");
    if (here && hutsShown && !huts.all && !huts.asked) { huts.asked = true; loadHuts(); }
  });
}
const loadAreaHuts = () => loadHutList(area && hasHuts() && huts.may().say ? area : null);

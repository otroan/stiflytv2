// What the front page keeps and the editor shows, to look at while a line is mended: the sign posts, the open issues and
// the photos. The layers are shared (maplayers.js); here they are fetched for the area, and a click on one says what
// it is, with the way to the front page, where it is changed.
"use strict";
let photosAll = null, photoList = [], photoAt = 0, sitesAll = [], entriesAll = [];
const photoBox = document.getElementById("photo");
const layersFor = {};           // each layer, and the area and season it was last fetched for
// The layers of the area chosen, or with none chosen of the area the open route is of, as the GPX tracks. `anew`: all
// of them again; `changed`: a line was changed, so the signs, which are worked out from the lines.
function loadLayers(anew, changed) {
  const area = (areaSelect.value || gpxOf).toLowerCase(), wanted = `${area}|${season}`;
  if (!/^[a-z]{3}$/.test(area)) return;
  const fetch = (name, path, feature, again, show) => {
    if ((feature && !myFeatures.includes(feature)) || (!again && layersFor[name] === wanted)) return;
    layersFor[name] = wanted;
    get(path, { area, season }).then(got => { if (layersFor[name] === wanted) { show(got); } }).catch(() => { if (layersFor[name] === wanted) layersFor[name] = null; });
  };
  fetch("photos", "photos", "photos", anew, got => { photosAll = got; whenStyled(() => map.getSource("photos").setData(photoPoints(got))); });
  fetch("signs", "signs", null, anew || changed, got => { sitesAll = got.sites; whenStyled(() => map.getSource("sites").setData(sitePoints(sitesAll))); });
  fetch("issues", "issues", "issues", anew, got => { entriesAll = got.filter(e => e.open);
    whenStyled(() => { map.getSource("entries").setData(entryPoints(entriesAll)); map.getSource("entry-lines").setData(entryLines(entriesAll)); }); });
}
const frontPage = q => el("a", { class: "btn", href: `/?${new URLSearchParams({ area: (areaSelect.value || gpxOf).toLowerCase(), season, ...q })}` }, tx("Open it on the front page"));
const sayAt = (at, ...body) => new maplibregl.Popup({ maxWidth: "320px" }).setLngLat(at).setDOMContent(el("div", { class: "pop" }, ...body)).addTo(map);
// A click on the board of a sign post: what hangs there. At its foot it is the junction that is meant.
function postClicked(e) {
  const post = postBoardAt(e.point), s = post && sitesAll.find(x => x.key === post.properties.key);
  if (!s) return false;
  sayAt([s.lon, s.lat], el("h3", {}, siteLabel(s)), el("div", {}, signsSaid(s, 12)), el("div", { class: "actions" }, frontPage({ view: "signs", site: s.key })));
  return true;
}
// A click on an issue: its spot, or the band along a route, where it is not the open route that is meant.
function issueClicked(box, at) {
  if (map.getLayoutProperty("entries", "visibility") !== "visible") return false;
  const hit = map.queryRenderedFeatures(box, { layers: openRoute ? ["entries"] : ["entries", "entry-lines"] })[0], x = hit && entriesAll.find(y => y.id === hit.properties.id);
  if (!x) return false;
  sayAt(at, kindTag(x), el("div", { style: "margin-top:4px" }, x.text), el("div", { class: "actions" }, frontPage({ view: "issues", issue: x.id })));
  return true;
}
// A click on a photo, or on a circle of them; whether there was one.
function photoClicked(box) {
  if (map.getLayoutProperty("photos", "visibility") !== "visible") return false;
  const group = map.queryRenderedFeatures(box, { layers: ["photo-groups"] })[0];
  if (group) { openGroup(group); return true; }
  const shot = map.queryRenderedFeatures(box, { layers: ["photos"] })[0], p = shot && (photosAll || []).find(x => x.id === shot.properties.id);
  if (p) showPhoto([p], 0);
  return Boolean(p);
}
function showPhoto(list, i) {
  photoList = list; photoAt = i;
  drawPhoto();
  if (!photoBox.open) photoBox.showModal();
  photoBox.focus({ preventScroll: true });
}
function stepPhoto(by) { photoAt = (photoAt + by + photoList.length) % photoList.length; drawPhoto(); photoBox.focus({ preventScroll: true }); }
function drawPhoto() {
  const p = photoList[photoAt], several = photoList.length > 1;
  photoBox.replaceChildren(el("img", { class: "photo-large", src: photoUrl(p, "1600"), alt: p.caption || tx("A photo") }),
    el("div", { class: "photo-about" }, p.caption ? el("div", {}, p.caption) : "",
      el("div", { class: "sub" }, whenTaken(p) ? tx`Taken ${whenTaken(p)}, added by ${p.made_by}. ` : tx`Added by ${p.made_by}. `),
      el("div", { class: "actions" },
        several ? el("button", { class: "btn", "aria-label": tx("The photo before"), onclick: () => stepPhoto(-1) }, "‹") : "",
        several ? el("span", { class: "sub" }, tx`${photoAt + 1} of ${photoList.length}`) : "",
        several ? el("button", { class: "btn", "aria-label": tx("The next photo"), onclick: () => stepPhoto(1) }, "›") : "",
        el("span", { class: "grow" }),
        el("a", { class: "btn", href: photoUrl(p, "original"), target: "_blank", rel: "noopener" }, tx("The original")),
        el("button", { class: "btn main", onclick: () => photoBox.close() }, tx("Close")))));
}
photoBox.tabIndex = -1;
photoBox.addEventListener("click", e => { if (e.target === photoBox) photoBox.close(); });
photoBox.addEventListener("keydown", e => {
  const by = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
  if (by && photoList.length > 1) { e.preventDefault(); stepPhoto(by); }
});

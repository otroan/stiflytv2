// The photos on the editor's map (the feature `photos`): the front page's layer, to look at while a line is mended.
// They are added, placed and changed on the front page.
"use strict";
let photosAll = null, photosFor = null, photoList = [], photoAt = 0;
const photoBox = document.getElementById("photo");
// The photos of the area chosen, or with none chosen of the area the open route is of, as the GPX tracks.
function loadPhotos(anew) {
  const area = (areaSelect.value || gpxOf).toLowerCase(), wanted = `${area}|${season}`;
  if (!/^[a-z]{3}$/.test(area) || !myFeatures.includes("photos") || (!anew && photosFor === wanted)) return;
  photosFor = wanted;
  get("photos", { area, season })
    .then(got => { if (photosFor !== wanted) return; photosAll = got; whenStyled(() => map.getSource("photos").setData(photoPoints(got))); })
    .catch(() => { if (photosFor === wanted) photosFor = null; });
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

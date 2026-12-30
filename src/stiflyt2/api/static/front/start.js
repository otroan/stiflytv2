// The front page starts: the browser's back, the tabs, Escape, and what the address asks for.
window.addEventListener("popstate", () => arrive(here()));
// A part at the top goes to the lens last used in it; a lens to itself, with the route that is open where it has
// something to say of it.
const goTo = to => e => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); visit({ site: null, entry: null, report: null, ...placeFor(to()) }); };
document.getElementById("tab-routes").addEventListener("click", goTo(() => lastOf("routes")));
document.getElementById("tab-signs").addEventListener("click", goTo(() => "signs"));
document.getElementById("tab-plan").addEventListener("click", goTo(() => lastOf("plan")));
for (const [v, id] of Object.entries(PART_TABS)) if (v !== "signs") document.getElementById(id).addEventListener("click", goTo(() => v));

document.addEventListener("keydown", e => {
  if ((e.metaKey || e.ctrlKey) && !e.shiftKey && e.key.toLowerCase() === "z" && (view === "signs" || view === "issues" || view === "reports" || view === "tracks") && !["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) { e.preventDefault(); if (view === "issues") undoEntry(); else if (view === "reports") undoReport(); else if (view === "tracks") undoTrack(); else undoLast(); }
});
document.addEventListener("keydown", e => { if (e.key === "Escape") { if (photoBox.open) return; if (!basketBox.hidden) { basketBox.hidden = true; basket.setAttribute("aria-expanded", "false"); basket.focus(); } else if (placing) { stopPlacing(); drawTracks(); if (entryAsk && entryAsk.picking) { entryAsk.picking = null; render(); } } else if (entryAsk) { entryAsk = null; render(); } else if (entryOpen) visit({ entry: null }); else if (reportAsk) { reportAsk = null; render(); } else if (reportOpen) visit({ report: null }); else if (trackRenaming) { trackRenaming = false; render(); } else if (trackOpen) visit({ track: null }); else if (editing) { editing = null; render(); } else if (open) visit({ site: null }); else if (lookingAtAdrift) { lookingAtAdrift = false; render(); } else if (ownedAt) ownedPopup.remove(); else if (route) leaveRoute(); } });

(async () => {
  try {
    // Asked for at once, side by side with who one is: the areas every page waits on, and the mark the route tiles
    // are asked with (so they are loaded once, with it, not first without it and again).
    const areasAsked = get("owned/areas", { season });
    const drawn = showLines().catch(() => {});
    areasAsked.catch(() => {});
    me = await get("auth/me");
    practiceMark(me, document.getElementById("who"));
    roleSwitch(me, document.getElementById("who"));
    presence(me, document.getElementById("present"), () => {
      const site = view === "signs" && open && found && found.sites.find(s => s.key === open);
      const issue = view === "issues" && entryOpen && (entries || []).find(x => x.id === entryOpen);
      return { page: view, area, route: route || (issue && issue.routes.length ? issue.routes[0].code : null),
               site: site ? site.name || (site.near ? tx`by ${site.near.name}` : null) : issue ? `${ISSUE_KINDS[issue.kind]}, ${issue.text}`.slice(0, 60) : null };
    });
    // The parts that are features of their own (ADR-005) are there only for one who has them.
    document.getElementById("tab-trips").hidden = !(me.features || []).includes("trips");
    document.getElementById("tab-issues").hidden = !hasIssues();
    document.getElementById("tab-photos").hidden = !hasPhotos();
    document.getElementById("tab-tracks").hidden = !hasTracks();
    document.getElementById("tab-reports").hidden = !hasReports();
    document.getElementById("tab-landowners").hidden = !hasLandowners();
    document.getElementById("tab-authorities").hidden = !hasAuthorities();
    document.getElementById("tab-planner").hidden = !hasPlanner();
    document.getElementById("tab-plan").hidden = !hasPlanner() && !(me.features || []).includes("trips");
    // Who one is and as what, one's own pages, Help, About and Sign out: in the menu at the right end of the band.
    personMenu(me, document.getElementById("person"));
    areas = areasKept[season] = await areasAsked;
    get("places.geojson").then(all => whenLoaded(() => map.getSource("places").setData({ type: "FeatureCollection", features: all.features.filter(f => f.properties.type === "place") }))).catch(() => {});
    // The address says where to start. With none, the area last looked at; with no such, the areas.
    const at = here();
    // With no area in the address: the first of yours, as your profile says; else the one last looked at.
    if (!new URLSearchParams(location.search).has("area")) at.area = (me.profile && me.profile.areas[0]) || localStorage.getItem("stiflyt2.area") || localStorage.getItem("stiflyt2.signs.area");
    // The map goes to the area at once, and to the route that was asked for when it is known which it is: not where the
    // address says where on the map (`CAME_TO`, as it was when the page was opened).
    const going = arrive(at, false), mayGo = !CAME_TO && view !== "planner";
    if (mayGo && area) fit();
    await Promise.all([going, drawn]);
    const r = route && routeCalled(route);
    if (mayGo && r) fitTo({ route: r.id }, 14); else if (mayGo && !area) fit();
  } catch (err) { panel.replaceChildren(el("div", { class: "error" }, tx`No contact with the server: ${err.message}`)); }
})();

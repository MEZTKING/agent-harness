// "Move this project to this PC" (1.7.6; ui/moveapi.py, projectmove.py): a project built on another computer (a cloud
// session, say) comes here with one tap – its files, plan, tasks and history – and is then built on this PC.
// On a project that was moved here: "Built on this PC", with Carry on.
import { h, fill, get, post, card, toast, refreshHall, has } from "./core.js";
import { waitJob } from "./slash.js";
import { t } from "./words.js";

export function moveCard(seat) {
  const box = h("div");
  if (!seat.hub_name) return box;
  (async () => {
    if (!(await has("/api/move"))) return;
    let v;
    try { v = await get(`/api/move?name=${encodeURIComponent(seat.hub_name)}`); } catch { return; }
    if (v.here) return;
    const line = h("p", { class: "muted small move-line" });
    const go = (useSaved) => async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      line.textContent = t("Starting…");
      try {
        const r = await post("/api/move", { name: seat.hub_name, use_saved: !!useSaved });
        const j = await waitJob(r.job, (l) => { line.textContent = l; });
        if (j.status !== "done") throw new Error(j.error || t("It didn't move. Try again."));
        toast(j.result.words);
        fill(box, card(t("Built on this PC"), h("p", {}, j.result.words)));
        await refreshHall();
        window.dispatchEvent(new HashChangeEvent("hashchange"));  // the page again, now with this PC's buttons
      } catch (e) {
        line.textContent = e.message;
        if (/copy it sent on/.test(e.message)) btn.after(h("button", { title: t("Brings the copy that computer sent earlier; changes made since then stay there"), onclick: go(true) }, t("Use that copy")));
      } finally { if (btn.isConnected) btn.disabled = false; }
    };
    const size = v.bundle ? t("Its latest copy: {v1}, sent on {v2}.", { v1: v.bundle.size_words, v2: v.bundle.when }) : "";
    fill(box, card(t("Move this project to this PC"),
      h("p", {}, v.words),
      v.can_move ? h("div", { class: "row" }, h("button", { class: "primary", title: t("Brings its files, plan, tasks and history here through your private hub. Keys never travel with it."), onclick: go(false) }, t("Move this project to this PC"))) : null,
      line,
      size ? h("details", { class: "fold" }, h("summary", {}, t("More")), h("p", { class: "muted small" }, size)) : null));
  })();
  return box;
}

// a project that was moved here: one line, and Carry on when it stopped part way
export function movedHereCard(seat) {
  const box = h("div");
  if (!seat.path) return box;
  (async () => {
    if (!(await has("/api/move/here"))) return;
    let r;
    try { r = await get(`/api/move/here?path=${encodeURIComponent(seat.path)}`); } catch { return; }
    if (!r.moved) return;
    const carry = ["idle", "paused", "failed", "stopped"].includes(seat.status) && (seat.actions || []).includes("resume");
    fill(box, card(t("Built on this PC"), h("p", {}, r.moved.words),
      carry ? h("div", { class: "row" }, h("button", { class: "primary", title: t("Picks up where it stopped, here on this PC"),
        onclick: async (ev) => { ev.currentTarget.disabled = true; try { await post("/api/project", { path: seat.path, action: "run" }); toast(t("Carrying on")); await refreshHall(); } catch (e) { toast(e.message, true); } } }, t("Carry on working"))) : null));
  })();
  return box;
}

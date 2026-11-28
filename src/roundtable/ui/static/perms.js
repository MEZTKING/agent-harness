// What each job may do (GET/POST /api/perms, ui/permsapi.py; the presets are harness/perms.py).
// permsCell(job): one small chooser for a job's row in Who does what (this computer's choice).
// permsDefaultBox(): this computer's default, for Settings. projectPermsBox(path): a project's own choices.
// Free asks "Are you sure?" first; Read only cuts the job's tools to reading.
// fullPermBadge(path): "Allow everything" on a project (1.6.1, harness/fullperm.py) with one tap to turn it off and
// "What ran without asking". fullPermSwitch(): Settings' "Full permission for every project" (24 hours, a restart).
import { h, get, post, has, toast, dialog, q } from "./core.js";
import { t } from "./words.js";

let shared = null; // one GET per page for every row
function load(path) {
  if (path) return get(`/api/perms?${q({ path })}`);
  if (!shared) shared = get("/api/perms").catch((e) => { shared = null; throw e; });
  return shared;
}

async function choose(body, after) {
  try {
    let out = await post("/api/perms", body);
    if (out && out.needs_sure) {
      const yes = await dialog({ title: "Let it run freely?", text: out.words, yes: "Yes, Free", danger: true });
      if (!yes) return null;
      out = await post("/api/perms", { ...body, sure: true });
    }
    if (!body.path) shared = Promise.resolve(out);
    toast("Saved");
    if (after) after(out);
    return out;
  } catch (e) { toast(String(e.message || e), true); return null; }
}

function picker(st, value, label, inherit, onpick) {
  const sel = h("select", { "aria-label": label, title: label, class: "perms-pick" },
    h("option", { value: "" }, inherit),
    st.presets.map((p) => h("option", { value: p.id, title: p.words }, p.title)));
  sel.value = value || "";
  const prev = sel.value;
  sel.addEventListener("change", async () => {
    const out = await onpick(sel.value);
    if (out === null) sel.value = prev; // not saved (Free not confirmed, or an error): show what's really there
  });
  return sel;
}

export async function permsCell(job) {
  if (!(await has("/api/perms"))) return null;
  let st;
  try { st = await load(); } catch { return null; }
  const row = (st.jobs || []).find((j) => j.job === job);
  if (!row) return null;
  const words = h("span", { class: "muted small perms-now", title: t("Comes from {source}", { source: row.source }) }, row.title);
  const sel = picker(st, row.computer, `What the ${job} job may do on this computer`, "As this computer's default",
    (v) => choose({ job, preset: v }, (out) => {
      const r = (out.jobs || []).find((j) => j.job === job);
      if (r) { words.textContent = r.title; words.title = `Comes from ${r.source}`; }
    }));
  permsStyles();
  return h("span", { class: "perms-cell", title: "What this job may do: Ask every time, Careful, Free or Read only" }, sel, words);
}

export async function permsDefaultBox() {
  if (!(await has("/api/perms"))) return null;
  let st;
  try { st = await load(); } catch { return null; }
  const now = (st.presets.find((p) => p.id === (st.default || "careful")) || {}).words || "";
  const words = h("p", { class: "muted small" }, now);
  const sel = picker(st, st.default, "What jobs may do on this computer", "Careful (the default)",
    (v) => choose({ preset: v }, (out) => {
      words.textContent = (out.presets.find((p) => p.id === (out.default || "careful")) || {}).words || "";
    }));
  permsStyles();
  const full = await fullPermSwitch().catch(() => null);
  const helpers = await helperSwitch().catch(() => null);
  return h("div", { class: "perms-box" },
    full, helpers,
    h("h3", {}, "What jobs may do"),
    h("p", { class: "small" }, "Before a job runs a command or changes a file, does it wait for your tap?"),
    h("label", { class: "small row" }, "Every job: ", sel),
    words,
    h("details", {}, h("summary", { title: "Each preset, and the box for commands" }, "More"),
      h("ul", { class: "small" }, st.presets.map((p) => h("li", {}, h("b", {}, p.title), ": ", p.words))),
      h("p", { class: "muted small" }, st.box.words),
      h("p", { class: "muted small" }, "A job's own choice is on Models → Who does what; a project's on its Settings. Learning never loosens one.")));
}

export async function projectPermsBox(path) {
  if (!path || !(await has("/api/perms"))) return null;
  let st;
  try { st = await load(path); } catch { return null; }
  const box = h("div", { class: "perms-box" });
  const draw = (s) => {
    const rows = (s.jobs || []).map((j) => h("div", { class: "row perms-row" },
      h("span", { class: "perms-job" }, j.job),
      picker(s, j.project, `What the ${j.job} job may do on this project`, "As this computer says",
        (v) => choose({ job: j.job, preset: v, path }, draw)),
      h("span", { class: "muted small", title: t("Comes from {source}", { source: j.source }) }, j.title)));
    const kept = s.allowed || {};
    const always = [["hosts", "Websites"], ["mcp", "Tools"], ["paths", "Files"], ["tools", "Deleting with"]]
      .flatMap(([k, label]) => (kept[k] || []).map((v) => h("li", {}, `${label}: ${v} `,
        h("button", { class: "btn small", type: "button", title: "Ask again next time",
          onclick: async () => { try { draw(await post("/api/perms/forget", { path, kind: k, value: v })); } catch (e) { toast(String(e.message || e), true); } } }, "Ask again"))));
    box.replaceChildren(
      h("h3", {}, "What each job may do here"),
      h("p", { class: "small" }, "This project's own choice wins over this computer's."),
      ...rows,
      always.length ? h("details", {}, h("summary", { title: "What you said to always allow in this project" }, "More"),
        h("ul", { class: "small" }, always)) : null);
  };
  permsStyles();
  draw(st);
  return box;
}

function permsStyles() {
  if (typeof document === "undefined" || document.getElementById("perms-style")) return;
  document.head.append(h("style", { id: "perms-style" }, `
.perms-cell { display: inline-flex; gap: 6px; align-items: center; }
.perms-pick { font: inherit; color: var(--color-text); background: var(--color-surface); border: 1px solid var(--color-line-strong); border-radius: var(--radius-small); padding: 2px 6px; }
.perms-box .row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin: 6px 0; }
.perms-box .perms-job { min-width: 8em; font-family: var(--font-mono); }
.perms-box details { margin-top: 8px; } .perms-box li { margin: 3px 0; overflow-wrap: anywhere; }
`));
}

// -- full permission (1.6.1) ---------------------------------------------------------------------------------------------
const ALWAYS_ASKS = "Deleting outside the project, keys and passwords, the computer's own settings, force-pushing or pushing to main, releases, spending money, downloading and running something, and sending files away always ask.";

export async function fullPermSwitch() {
  if (!(await has("/api/perms/full"))) return null;
  const box = h("div", { class: "perms-full" });
  const draw = (v) => {
    const e = v.every || {};
    const btn = h("button", { class: "btn small" + (e.on ? "" : " warn"), type: "button",
      title: e.on ? "Turn it off now: risky commands ask you first again" : "Builders run most commands without asking, in every project, for 24 hours" },
    e.on ? "Turn off" : "Turn on");
    btn.addEventListener("click", async () => {
      try {
        if (!e.on && !(await dialog({ title: "Full permission for every project?", text: t("Builders then run most commands without asking you, in every project. {always} It switches itself off after 24 hours or when the app starts again.", { always: t(ALWAYS_ASKS) }), yes: "Turn it on", danger: true }))) return;
        draw(await post("/api/perms/full", { on: !e.on, confirmed: true }));
      } catch (err) { toast(String(err.message || err), true); }
    });
    box.replaceChildren(h("h3", {}, "Full permission for every project"),
      h("p", { class: "small" }, e.words || ""), h("div", { class: "row" }, btn),
      h("details", {}, h("summary", { title: "What still asks, even with it on" }, "More"), h("p", { class: "small" }, ALWAYS_ASKS)));
  };
  draw(await get("/api/perms/full"));
  return box;
}

export async function fullPermBadge(path) {
  if (!path || !(await has("/api/perms/full"))) return null;
  const box = h("div", { class: "perms-full" });
  const draw = (v) => {
    const p = v.project || {};
    const ran = v.ran || [];
    if (!p.on && !ran.length) { box.replaceChildren(); return; }
    const off = p.project ? h("button", { class: "btn small", type: "button", title: "Risky commands ask you first again in this project" }, "Turn off") : null;
    if (off) off.addEventListener("click", async () => { try { draw(await post("/api/perms/full", { path, on: false })); toast("Off: risky commands ask you first again."); } catch (e) { toast(String(e.message || e), true); } });
    box.replaceChildren(
      p.on ? h("p", {}, h("span", { class: "pill warn", title: ALWAYS_ASKS }, "Allow everything"), " ", p.words || "", " ", off) : null,
      ran.length ? h("details", {}, h("summary", { title: "Every command that ran without asking you, newest first" }, t("What ran without asking ({n})", { n: ran.length })),
        h("ul", { class: "small" }, ran.slice(0, 50).map((r) => h("li", {}, h("span", { class: "muted" }, r.at.replace("T", " ").replace("Z", " ")), h("code", {}, r.command))))) : null);
  };
  try { draw(await get(`/api/perms/full?${q({ path })}`)); } catch { return null; }
  return box;
}

// Settings: "Install helper tools by myself" (1.6.1, harness/picmaker.py): on by default.
export async function helperSwitch() {
  if (!(await has("/api/picmaker"))) return null;
  const v = await get("/api/picmaker");
  const box = h("label", { class: "small row", title: "When a picture needs a tool this computer hasn't got (the picture maker), the harness installs it by itself into its own folder and tells you. Off: a card asks first." },
    h("input", { type: "checkbox", checked: !!v.auto }), " Install helper tools by myself");
  box.querySelector("input").addEventListener("change", async (e) => {
    try { await post("/api/picmaker", { action: "auto", on: e.target.checked }); toast(e.target.checked ? "On: helper tools are installed by themselves." : "Off: a card asks before installing."); }
    catch (err) { toast(String(err.message || err), true); }
  });
  return h("div", { class: "perms-full" }, h("h3", {}, "Helper tools"), box);
}

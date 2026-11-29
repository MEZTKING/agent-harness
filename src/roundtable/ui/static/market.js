// Plug-ins and skills: the list to add from, the owner's skills, and "Make one" from a sentence.
// The API is ui/marketapi.py (GET /api/market, POST /api/market {action}); read loosely so a missing field never breaks it.
// Every install shows what it asks for, in plain words, before anything changes; nothing here deletes.
import { h, fill, get, post, act, toast, dialog, card, empty, money, seg } from "./core.js";
import { t } from "./words.js";
import { installBar } from "./installbar.js";
import { waitJob } from "./slash.js";

const TABS = [["plugins", "Plug-ins", "Extra tools for the builders"], ["skills", "Skills", "Short know-how a builder reads when its task needs it"]];

export async function marketPage() {
  marketStyles();
  const box = h("div", { class: "mk" });
  const body = h("div", { class: "mk-body" });
  let tab = "plugins";
  let data = null;
  const draw = async (fresh = true) => {
    if (fresh || !data) {
      try { data = await get("/api/market"); } catch (e) { fill(body, empty(t("Couldn't read the list: {message}", { message: e.message }))); return; }
    }
    fill(body, tab === "plugins" ? pluginsTab(data, draw) : skillsTab(data, draw));
  };
  fill(box, seg(TABS, tab, (v) => { tab = v; draw(false); }, "Plug-ins or skills"), body);
  await draw();
  return box;
}

const perms = (x) => h("p", { class: "small mk-perm", title: "What it may do on this computer" }, "May: ", (x.permission_words || ["Nothing special"]).join(" · "));

function row(x, actions, more) {
  return h("div", { class: "mk-row" },
    h("div", { class: "mk-line" }, h("b", {}, x.name), x.installed ? h("span", { class: "pill " + (x.enabled ? "good" : "") }, x.enabled ? "On" : "Off") : null,
      h("span", { class: "grow" }), ...actions),
    h("p", { class: "muted small" }, x.blurb || x.when || ""),
    h("div", { class: "mk-progress" }),
    more ? h("details", {}, h("summary", { class: "small muted" }, "More"), more) : null);
}

// ---------- plug-ins ----------
function pluginsTab(d, draw) {
  const list = d.plugins || [];
  return [
    h("div", { class: "mk-line" }, h("p", { class: "grow" }, d.words || ""),
      h("button", { class: "small", title: "Reads a newer list from the harness's own repository. Nothing is added or updated by it.",
        onclick: (ev) => act(ev.currentTarget, () => post("/api/market", { action: "refresh" }), (r) => r.words, () => draw()) }, "Look for a newer list")),
    (d.updates || []).length ? card("Newer versions", (d.updates || []).map((u) => h("p", { class: "small" }, t("{name}: you have {have}, the list has {newer}.", { name: u.name, have: u.have, newer: u.newer })))) : null,
    list.length ? card("Plug-ins to add", list.map((x) => row(x, [
      x.installed ? h("button", { class: "small", title: "Takes it away. Its files are kept aside, not deleted.", onclick: (ev) => remove(ev.currentTarget, x, draw) }, "Take away")
        : h("button", { class: "small primary", title: "Shows what it may do, then adds it once you say yes", onclick: (ev) => install(ev.currentTarget, x, draw) }, "Add"),
    ], h("div", {}, perms(x), h("dl", { class: "small" },
      h("dt", {}, "Version"), h("dd", {}, x.version || "?"), x.checked ? [h("dt", {}, "Checked"), h("dd", {}, x.checked)] : null,
      x.licence ? [h("dt", {}, "Licence"), h("dd", {}, x.licence)] : null, h("dt", {}, "From"), h("dd", {}, h("code", {}, `${x.source}${x.commit ? " @ " + x.commit.slice(0, 10) : ""}`)))))))
      : empty("No outside plug-ins are on the list yet. Make your own with Make a plug-in, above."),
  ];
}

// An install runs as a job with its bar (1.6.3): the download is kept while you read what it asks for, so
// saying yes doesn't fetch it again. A failure says what to do next; Git's or pip's own words are under More.
export async function installJob(btn, url, body, holder) {
  const bar = installBar();
  const more = h("details", { hidden: true }, h("summary", { class: "small muted" }, "More"), h("pre", { class: "mk-text" }));
  if (holder) fill(holder, bar, more);
  btn.disabled = true;
  try {
    let r = await post(url, { ...body, job: true });
    let j = r.job ? await follow(r.job, bar, more) : null;
    let res = j ? j.result : r;
    if (j && j.status === "failed") return { ok: false, error: j.error };
    if (res && res.ok === false && res.needs_ok) {
      const m = res.needs_ok;
      const said = (m.permissions || []).map((p) => `• ${p.words}`).join("\n") || "• Nothing special: no internet, no programs, no files outside its own folder";
      if (!(await dialog({ title: t("Add {v1}?", { v1: m.name || "this plug-in" }), text: t("It may:\n{v1}\n\nIt runs in its own box unless you mark it Trusted.", { v1: said }), yes: "Add it" }))) { bar.show(null); return { ok: false, cancelled: true }; }
      r = await post(url, { ...body, job: true, confirmed: (m.permissions || []).map((p) => p.id) });
      j = r.job ? await follow(r.job, bar, more) : null;
      res = j ? j.result : r;
      if (j && j.status === "failed") return { ok: false, error: j.error };
    }
    return res || { ok: false, error: "It stopped." };
  } catch (e) {
    bar.show({ phase: "failed", words: e.message });
    return { ok: false, error: e.message };
  } finally { if (btn.isConnected) btn.disabled = false; }
}

async function follow(job, bar, more) {
  const lines = [];
  for (;;) {
    let j;
    try { j = await get(`/api/jobs/${encodeURIComponent(job.id)}`); } catch (e) { bar.show({ phase: "failed", words: e.message }); return { status: "failed", error: e.message }; }
    bar.show(j.progress);
    lines.splice(0, lines.length, ...(j.log || []).map((l) => String(l).replace(/^\d\d:\d\d:\d\d\s+/, "")));
    if (lines.length > 1) { more.hidden = false; more.querySelector("pre").textContent = lines.slice(1).join("\n"); }
    if (j.status !== "running") {
      if (j.status === "failed") bar.show({ phase: "failed", words: j.error || "It didn't install." });
      return j;
    }
    await new Promise((res) => setTimeout(res, 700));
  }
}

async function install(btn, x, draw) {
  const holder = btn.closest(".mk-row")?.querySelector(".mk-progress");
  const r = await installJob(btn, "/api/market", { action: "install", id: x.id }, holder);
  if (r.ok) { toast(r.warning || t("{name} added", { name: x.name }), !!r.warning); draw(); }
  else if (r.error && !holder) toast(r.error, true);
}

async function remove(btn, x, draw) {
  if (!(await dialog({ title: t("Take {name} away?", { name: x.name }), text: "Its files are kept aside, not deleted.", yes: "Take it away" }))) return;
  act(btn, () => post("/api/market", { action: x.kind === "skill" ? "skill_remove" : "remove", id: x.id }), t("{name} taken away", { name: x.name }), () => draw());
}

// ---------- skills ----------
function skillsTab(d, draw) {
  const list = d.skills || [];
  const file = h("input", { type: "file", accept: ".md,text/markdown,text/plain", "aria-label": "Choose a skill file (SKILL.md)",
    onchange: (ev) => addSkill(ev.target, draw) });
  return [
    h("p", { class: "muted" }, "A builder reads up to two skills that fit its task. A skill is only words: it can't run anything."),
    list.length ? card("Skills", list.map((x) => row(x, [
      h("button", { class: "small", title: x.enabled ? "Builders stop getting it" : "Builders get it again when it fits their task",
        onclick: (ev) => act(ev.currentTarget, () => post("/api/market", { action: "skill_switch", id: x.id, on: !x.enabled }), `${x.name} ${x.enabled ? "off" : "on"}`, () => draw()) },
        x.enabled ? "Switch off" : "Switch on"),
      x.own ? h("button", { class: "small", title: "Moves it aside; nothing is deleted", onclick: (ev) => remove(ev.currentTarget, x, draw) }, "Take away") : null,
    ], h("p", { class: "small muted" }, "For tasks about: ", (x.tags || []).join(", ") || "anything")))) : empty("No skills yet."),
    card("Add a skill from a file", h("p", { class: "small" }, "A SKILL.md file on this computer. You read all of it before it is added."), file),
  ];
}

async function addSkill(input, draw) {
  const f = input.files && input.files[0];
  input.value = "";
  if (!f) return;
  const text = await f.text();
  let r;
  try { r = await post("/api/market", { action: "skill_add", text, name: f.name }); } catch (e) { toast(e.message, true); return; }
  if (r.ok === false && r.needs_ok && r.needs_ok.skill) {
    const s = r.needs_ok.skill;
    const body = h("div", {}, h("p", { class: "small" }, t("For tasks about: {v1}", { v1: (s.tags || []).join(", ") })), h("pre", { class: "mk-text" }, s.text));
    if (!(await dialog({ title: t("Add {name}?", { name: s.name }), text: "This is everything it adds. Builders read it when their task fits.", body, yes: "Add it", wide: true }))) return;
    try { r = await post("/api/market", { action: "skill_add", text, name: f.name, digest: r.needs_ok.digest }); } catch (e) { toast(e.message, true); return; }
  }
  if (r.ok) { toast(t("{name} added", { name: r.added.name })); draw(); }
}

// ---------- make a plug-in (1.6.3: at the top of Settings → Plug-ins and the Tools page; /plugin in the chat) ----------
// The price first, then the job (watchable in Activity like any job), the checks in plain words, then Add it with
// what it may do said plainly. What plug-ins can and can't do is one line, with the rest under More.
export function makeCard(after) {
  marketStyles();
  const idea = h("textarea", { rows: 2, class: "grow", placeholder: t("For example: a tool that turns a list of prices into a total with VAT"), "aria-label": t("What the plug-in should do") });
  const out = h("div", { class: "mk-out", "aria-live": "polite" });
  const earlier = h("div", {});
  const about = h("div", {});
  const go = h("button", { class: "primary", title: t("Shows the price first; nothing is paid until you say yes"), onclick: (ev) => make(ev.currentTarget, idea.value, out, after) }, t("Make it"));
  (async () => {
    let d;
    try { d = await get("/api/market"); } catch { return; }
    const a = d.about || {};
    fill(about, h("p", { class: "small muted" }, a.line || ""),
      h("details", {}, h("summary", { class: "small", title: t("What a plug-in can hook into, and what it can't do yet") }, t("What can plug-ins do?")),
        h("ul", { class: "small" }, (a.hooks || []).map((x) => h("li", {}, x.words))),
        a.box ? h("p", { class: "small" }, a.box) : null,
        a.cannot ? h("p", { class: "small muted" }, a.cannot) : null));
    const ds = d.drafts || [];
    if (ds.length) fill(earlier, h("details", {}, h("summary", { class: "small muted" }, t("Made earlier ({n})", { n: ds.length })), ds.map((x) => h("div", { class: "mk-row" }, made(x, after)))));
  })();
  return card(t("Make a plug-in for Darkness Harness"),
    h("p", {}, t("Say what it should do. A builder writes it with tests, the tests run in a box with no internet, and you read it before adding it.")),
    about, h("div", { class: "mk-line" }, idea), h("div", { class: "mk-line" }, h("span", { class: "grow" }), go), out, earlier);
}

async function make(btn, idea, out, after) {
  const p = await act(btn, () => post("/api/market", { action: "make", idea }));
  if (!p || !p.price) return;
  if (!(await dialog({ title: t("Make this plug-in?"), text: p.price.words, yes: p.price.usd ? t("Make it ({v1})", { v1: money(p.price.usd) }) : t("Make it") }))) return;
  const r = await act(btn, () => post("/api/market", { action: "make", idea, go: true }));
  if (!r || !r.job) return;
  btn.disabled = true;
  const step = h("span", {}, t("Writing it… this takes a minute or two."));
  fill(out, h("p", { class: "muted small" }, step, " ", h("a", { href: `#/activity/work/${r.job.id}`, title: t("Opens this job in Activity → Background work") }, t("Watch it"))));
  let j;
  try { j = await waitJob(r.job, (l) => { step.textContent = l; }); } catch (e) { toast(e.message, true); }
  if (btn.isConnected) btn.disabled = false;
  if (!j || !out.isConnected) return;
  if (j.status !== "done") { fill(out, h("p", { class: "mk-bad" }, String(j.error || t("It stopped.")).replace(/^\w+Error: /, ""))); return; }
  fill(out, made(j.result || {}, after));
}

function checks(d) {
  const ok = (good, words) => h("li", { class: good ? "" : "mk-bad" }, good ? "✓ " : "✗ ", words);
  const probs = d.problems || [];
  return h("ul", { class: "small mk-checks", title: t("What was checked before it can be added") },
    ok(!!d.tests_passed, d.tests_passed ? t("Its own tests passed in the box") : t("Its own tests didn't pass")),
    ok(!probs.length, probs.length ? t("It broke {n} of the rules (under More)", { n: probs.length }) : t("It keeps to the rules: small, plain text, asks for nothing")),
    (d.tools || []).length ? ok(true, t("It gives the builders: {v1}", { v1: d.tools.join(", ") })) : null);
}

function made(d, after) {
  const files = (d.files || []).map((f) => h("details", {}, h("summary", { class: "small" }, f.path), h("pre", { class: "mk-text" }, f.text)));
  const may = h("p", { class: "small", title: t("What it may do on this computer") }, t("It may: nothing special – no internet, no programs, no files outside its own folder."));
  const add = d.offered ? h("button", { class: "primary", style: "align-self: flex-start", title: t("Adds it, in its own box, asking for nothing"), onclick: async (ev) => {
    const b = ev.currentTarget;
    let r = await act(b, () => post("/api/market", { action: "add_made", folder: d.folder }));
    if (r && r.ok === false && r.needs_ok) {
      const said = (r.needs_ok.permissions || []).map((p) => `• ${p.words}`).join("\n") || t("• Nothing special: no internet, no programs, no files outside its own folder");
      if (!(await dialog({ title: t("Add {name}?", { name: d.name }), text: t("It may:\n{v1}", { v1: said }), yes: t("Add it") }))) return;
      r = await act(b, () => post("/api/market", { action: "add_made", folder: d.folder, confirmed: (r.needs_ok.permissions || []).map((p) => p.id) }));
    }
    if (r && r.ok) { toast((r.added && r.added.warning) || t("{name} added", { name: d.name }), !!(r.added && r.added.warning)); if (after) after(); }
  } }, t("Add it")) : null;
  return h("div", { class: "mk-made" },
    h("p", { class: d.offered ? "" : "mk-bad" }, d.words || ""),
    checks(d), d.offered ? may : null,
    h("p", { class: "small muted" }, t("Cost {v1}", { v1: money(d.cost_usd) })),
    add,
    h("details", {}, h("summary", { class: "small muted" }, t("More")),
      d.idea ? h("p", { class: "small" }, t("Asked for: {v1}", { v1: d.idea })) : null,
      (d.problems || []).length ? h("ul", { class: "small" }, d.problems.map((x) => h("li", {}, x))) : null,
      h("p", { class: "small muted" }, d.model ? t("Written by {model}", { model: d.model }) : ""),
      files, d.test_output ? h("details", {}, h("summary", { class: "small" }, t("Test output")), h("pre", { class: "mk-text" }, d.test_output)) : null));
}

export function marketStyles() {
  if (typeof document === "undefined" || document.getElementById("mk-style")) return;
  document.head.append(h("style", { id: "mk-style" }, `
.mk { display: flex; flex-direction: column; gap: 12px; }
.mk-body { display: flex; flex-direction: column; gap: 12px; }
.mk-row { padding: 10px 0; border-top: 1px solid var(--color-line); }
.mk-row p { margin: 4px 0 0; }
.mk-line { display: flex; align-items: center; gap: 8px; }
.mk-line .grow, .mk-line textarea { flex: 1; min-width: 0; }
.mk-perm { color: var(--color-muted); }
.mk-text { max-height: 320px; overflow: auto; white-space: pre-wrap; background: var(--color-sunken); border-radius: var(--radius-small); padding: 8px; font-family: var(--font-mono); font-size: 12px; }
.mk-bad { color: var(--color-warn); }
.mk-made { display: flex; flex-direction: column; gap: 6px; margin-top: 10px; }
.mk-checks { list-style: none; padding: 0; margin: 0; }
`));
}

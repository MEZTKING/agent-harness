// Watch and App: following the work like a session (every step, changes in colour, pictures) and the app itself.
// Several tasks run at once: the ones still going sit side by side at the top, each one line with where its time
// went and how full its context is; the details (the split in words, tokens, files changed) are folded.
import { BRAND, h, fill, get, post, act, every, card, money, ago, clock, jobName, modelName, taskPill, picture, fileSize, q, refreshHall, has } from "./core.js";
import { hubSession } from "./machines.js";
import { hubCommand } from "./asks.js";
import { rewindButton } from "./rewind.js";
import { proofCard } from "./proof.js";
import { liveOutput } from "./terminal.js";
import { appStartCard } from "./appstart.js";
import { streamUnder, followBox } from "./stream.js";
import { openFocus } from "./focus.js";
import { pathLinker } from "./files.js";
import { tracesFold } from "./traces.js";
import { readIn } from "./language.js";
import { t as wt } from "./words.js";
import { cacheLine } from "./cache.js";

// paths in a step's output link to Files, local addresses to the Browser (files.js); plain text until it's known
let LINK = (t) => [t];

const rawUrl = (kind, path, name, task) => `/raw/${kind}?` + new URLSearchParams({ path, name, ...(task ? { task } : {}) });
const shotUrl = (path, rec, kind) => rawUrl("shot", path, (rec.pictures || {})[kind] || `${kind}.png`, rec.dir || rec.task);
const SHOT_NAMES = { desktop: "Computer", phone: "Phone", dark: "Dark", start: "Early on", middle: "Halfway" };

export async function watchTab(seat, now) {
  const term = h("div", { class: "term", role: "log", "aria-live": "polite" }, h("p", { class: "t-meta" }, "Loading…"));
  const outs = h("div");
  const nowBox = h("div");
  const details = h("div");
  const open = new Set();
  let cursor = 0, stick = true, held = [], runId = null;
  term.addEventListener("scroll", () => { stick = term.scrollHeight - term.scrollTop - term.clientHeight < 40; });
  term.addEventListener("load", () => { if (stick) term.scrollTop = term.scrollHeight; }, true);
  const status = h("span", { class: "muted small" });
  const path = seat.path;
  const lv = liveView(seat);  // the app itself as it is built (1.6.1), beside the steps on a wide screen
  const box = h("div", { class: "watch" }, nowBox, path ? cacheLine({ path }) : null,  // the open caches (1.7.3)
    h("div", { class: "watch-split" },
      h("section", { class: "card term-card" }, h("div", { class: "card-head" }, h("h2", {}, "The work, step by step"), status), term),
      lv.el),
    outs, details);
  if (path) pathLinker(seat).then((f) => { LINK = f; }).catch(() => {});
  // kept per task, so each redraw moves the same node: a command's output keeps flowing, the proof isn't fetched again
  const liveNodes = new Map(), proofNodes = new Map(), wordNodes = new Map(), followNodes = new Map();
  const [canLive, canRewind] = path ? await Promise.all([has("/api/terminal/task"), has("/api/rewind")]) : [false, false];
  const kept = (map, id, make) => { if (!map.has(id)) map.set(id, make()); return map.get(id); };
  const taskEnd = (t) => {
    if (!path || !t.id) return null;
    if (t.status === "running") return [kept(wordNodes, t.id, () => streamUnder(path, t.id)),  // its words as written
      canLive ? kept(liveNodes, t.id, () => liveOutput(path, t.id)) : null];
    liveNodes.delete(t.id);
    wordNodes.delete(t.id);
    const follow = ["done", "failed"].includes(t.status) ? kept(followNodes, t.id, () => followBox(path, t.id, t.title)) : null;
    if (t.status !== "done") return follow;
    return h("div", { class: "t-end" }, kept(proofNodes, t.id, () => proofCard(path, t.id)),
      canRewind && seat.status !== "running" ? h("div", { class: "row" }, rewindButton(seat, t, () => refreshHall())) : null, follow);
  };
  return every(box, async () => {
    const s = now();
    status.textContent = s.status === "running" ? "Following it live" : "";
    let d;
    if (path) d = await get(`/api/project/session?${q({ path, since: cursor })}`);
    else {
      d = await hubSession(s, "", held.length);
      if (!d) { fill(term, h("p", { class: "t-meta" }, "Another computer builds this project. Its steps show here when that computer shares them through the hub.")); return false; }
      if (d.run && d.run.run_id !== runId) { runId = d.run.run_id; held = []; if (d.run.since) d = await hubSession(s, runId, 0) || d; }
      held = held.concat(d.events || []);
      lv.remote(s);
      status.textContent = d.live ? `Following it live${d.claim && d.claim.machine_name ? ` on ${d.claim.machine_name}` : ""}` : d.run ? `The newest build, ${ago(d.run.ended || d.run.started)}` : "";
      fill(term, held.length ? remoteSteps(held) : h("p", { class: "t-meta" }, s.status === "done" ? "This project was built before the harness kept a step list."
        : d.message || "No build of this project has been watched yet: it shows here once one starts."));
      if (stick) term.scrollTop = term.scrollHeight;
      return;
    }
    if (d.changed === false) return;
    cursor = d.cursor || 0;
    lv.steps(d.tasks || [], s);
    fill(nowBox, s.status === "running" ? workingNow(d.tasks || [], d.running || []) : null);
    fill(outs, (d.outputs || []).length ? card("What it made", h("p", { class: "muted small" }, "Pictures and files the project made, newest first."), outputList(path, d.outputs)) : null);
    fill(term, (d.tasks || []).length ? d.tasks.map((t, i) => h("div", { class: "t-task" },
      h("div", { class: "t-head" }, h("span", { class: "t-prompt" }, "▶"), h("b", {}, t.title || t.id), h("span", { class: "t-meta" }, ` · ${jobName(t.role)}`),
        h("span", { class: "spacer" }), taskPill(t.status), t.cost ? h("span", { class: "t-cost", title: "What this task cost" }, money(t.cost)) : null,
        path && t.id ? h("button", { class: "small", type: "button", title: "See this one task full screen", onclick: () => openFocus(seat, t.id) }, "Focus") : null),
      taskSummary(t, `${i}:sum`, open),
      t.steps.map((st, j) => stepNode(path, st, `${i}:${j}`, open)),
      changedFiles(t, `${i}:files`, open),
      taskEnd(t),
      t.outputs && t.outputs.length ? h("div", { class: "t-outs" }, outputList(path, t.outputs)) : null))
      : h("p", { class: "t-meta" }, "Nothing yet: the steps appear here as soon as the first task starts."));
    if (stick) term.scrollTop = term.scrollHeight;
    if (path && !details.firstChild) fill(details, await moreDetails(path));
  }, () => (now().status === "running" ? 2500 : 20000));
}

// ---------- where the time went, how full the context is, what changed ----------
watchStyles();
export function dur(ms) {
  const n = Math.max(0, Math.round(Number(ms) || 0));
  if (n < 1000) return "under a second";
  const sec = Math.round(n / 1000);
  if (sec < 60) return `${sec}s`;
  const m = Math.floor(sec / 60), hr = Math.floor(m / 60);
  return hr ? `${hr}h ${m % 60}m` : `${m}m ${sec % 60 ? `${sec % 60}s` : ""}`.trim();
}
const PART_TIP = {
  first: "Waiting for the model's first word after the harness sent it the work",
  writing: "The model writing its answer",
  model: "The model thinking and writing (this model doesn't say when its first word came)",
  tools: "Reading, writing and running things in the project",
  you: "Waiting for your answer to an Ask me first card",
  other: "The harness's own work between the steps: saving, checking, plugins",
};
// the bar: only time that was recorded; nothing recorded, no bar (never a bar of zeros)
export function timeBar(time) {
  if (!time || !(time.parts || []).length) return null;
  const total = time.total_ms || time.parts.reduce((a, p) => a + p.ms, 0);
  return h("span", { class: "tw-time", title: time.parts.map((p) => `${p.label}: ${dur(p.ms)}`).join("\n") + (time.unrecorded ? "\nSome earlier steps weren't timed." : "") },
    h("span", { class: "tw-bar", role: "img", "aria-label": "Where the time went: " + time.parts.map((p) => `${p.label} ${dur(p.ms)}`).join(", ") },
      time.parts.map((p) => h("span", { class: "tw-seg tw-" + p.key, style: `flex-grow:${Math.max(p.ms, total / 100)}` }))),
    h("span", { class: "tw-total" }, dur(total)));
}
const pct = (x) => `${Math.round(x * 100)}%`;
const tokens = (n) => (n >= 10000 ? `${Math.round(n / 1000)}k` : Number(n).toLocaleString("en-GB"));
// the gauge: tokens of the newest model call against the model's window (no window known: the tokens alone)
export function gauge(ctx) {
  if (!ctx) return null;
  const tip = ctx.share != null ? `The newest model call used ${Number(ctx.used).toLocaleString("en-GB")} of ${Number(ctx.window).toLocaleString("en-GB")} tokens it can hold.`
    : `The newest model call used ${Number(ctx.used).toLocaleString("en-GB")} tokens. How much this model can hold isn't known.`;
  const level = ctx.share == null ? "" : ctx.share >= 0.85 ? " full" : ctx.share >= 0.6 ? " high" : "";
  return h("span", { class: "tw-gauge" + level, title: tip + (ctx.cache_hit != null ? ` ${pct(ctx.cache_hit)} of what it read came from the cache (cheaper).` : "") },
    ctx.share != null ? h("span", { class: "tw-meter" }, h("span", { style: `width:${Math.max(2, ctx.share * 100)}%` })) : null,
    ctx.share != null ? wt("{v1} full", { v1: pct(ctx.share) }) : wt("{v1} tokens", { v1: tokens(ctx.used) }));
}
function taskSummary(t, key, open) {
  const bar = timeBar(t.time), g = gauge(t.context);
  if (!bar && !g) return null;
  const rows = [
    ...(t.time ? t.time.parts.map((p) => h("li", {}, h("span", { class: "tw-key tw-" + p.key }), `${p.label}: ${dur(p.ms)}`)) : []),
    t.time && t.time.unrecorded ? h("li", { class: "t-meta" }, "Some earlier steps weren't timed, so they're left out.") : null,
    t.context ? h("li", {}, `Context: ${Number(t.context.used).toLocaleString("en-GB")} tokens` + (t.context.window ? ` of ${Number(t.context.window).toLocaleString("en-GB")}` : "") + ` (${modelName(t.context.model)})`) : null,
    t.context && t.context.cache_hit != null ? h("li", {}, wt("From the cache: {v1} of what the models read", { v1: pct(t.context.cache_hit) })) : null,
  ];
  const det = h("details", { class: "tw-sum", open: open.has(key) }, h("summary", { title: "Where this task's time went – click for the details" }, bar, g), h("ul", { class: "tw-list" }, rows));
  det.addEventListener("toggle", () => (det.open ? open.add(key) : open.delete(key)));
  return det;
}
export function changedFiles(t, key, open) {
  const list = t.changes || [];
  if (!list.length) return null;
  const add = list.reduce((a, c) => a + c.added, 0), del = list.reduce((a, c) => a + c.removed, 0);
  const det = h("details", { class: "t-tool tw-files", open: open.has(key) },
    h("summary", { title: "The files this task changed" }, h("span", { class: "t-dot" }, "●"), h("b", {}, wt("Changed {length} file{v1}", { length: list.length, v1: list.length > 1 ? "s" : "" })),
      h("span", { class: "t-detail" }, ` · +${add} −${del}`)),
    h("ul", { class: "tw-list" }, list.map((c) => h("li", {}, c.path, h("span", { class: "t-detail" }, ` ${c.new ? "new · " : ""}+${c.added} −${c.removed}`)))));
  det.addEventListener("toggle", () => (det.open ? open.add(key) : open.delete(key)));
  return det;
}
// the tasks still going, side by side: one row each
export function workingNow(tasks, running) {
  const last = new Map(tasks.map((t) => [t.id, t]));
  const live = (running || []).map((id) => last.get(id)).filter(Boolean);
  if (!live.length) return null;
  return h("section", { class: "card tw-now" }, h("div", { class: "card-head" }, h("h2", {}, live.length > 1 ? wt("Working on {length} tasks at once", { length: live.length }) : "Working on")),
    h("div", { class: "tw-rows" }, live.map((t) => h("div", { class: "tw-row" },
      h("div", { class: "tw-title" }, h("b", {}, t.title || t.id), h("span", { class: "muted small" }, ` ${t.id} · ${jobName(t.role)}`), h("span", { class: "spacer" }), taskPill(t.status)),
      h("div", { class: "tw-doing muted small", title: t.now || "" }, t.now || "Starting"),
      h("div", { class: "tw-line" }, timeBar(t.time) || h("span", { class: "muted small" }, "No times yet"), gauge(t.context))))));
}
function watchStyles() {
  if (typeof document === "undefined" || document.getElementById("tw-style")) return;
  document.head.append(h("style", { id: "tw-style" }, `
.tw-now .tw-rows { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 10px; }
.tw-row { border: 1px solid var(--color-line); border-radius: var(--radius-small); padding: 10px 12px; background: var(--color-sunken); min-width: 0; }
.tw-title { display: flex; align-items: baseline; gap: 6px; } .tw-title .spacer { flex: 1; } .tw-title b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.tw-doing { margin: 4px 0 8px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.tw-line, .tw-sum > summary { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.tw-sum { margin: 2px 0 8px 18px; } .tw-sum > summary { list-style: none; cursor: pointer; } .tw-sum > summary::-webkit-details-marker { display: none; }
.tw-time { display: inline-flex; align-items: center; gap: 8px; font-size: 12px; }
.tw-bar { display: inline-flex; width: 180px; height: 8px; border-radius: 4px; overflow: hidden; background: color-mix(in srgb, currentColor 15%, transparent); gap: 1px; }
.tw-seg { display: block; height: 100%; flex-basis: 0; }
.tw-first { background: var(--color-muted); } .tw-writing, .tw-model { background: var(--color-accent); } .tw-tools { background: var(--color-good); } .tw-you { background: var(--color-flare); } .tw-other { background: var(--color-line-strong); }
.tw-gauge { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; }
.tw-meter { display: inline-block; width: 56px; height: 6px; border-radius: 3px; background: color-mix(in srgb, currentColor 18%, transparent); overflow: hidden; }
.tw-meter > span { display: block; height: 100%; background: var(--color-good); } .tw-gauge.high .tw-meter > span { background: var(--color-warn); } .tw-gauge.full .tw-meter > span { background: var(--color-bad); }
.tw-list { margin: 6px 0 4px; padding-inline-start: 18px; font-size: 12px; list-style: none; } .tw-list li { margin: 2px 0; }
.tw-key { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-inline-end: 6px; vertical-align: -1px; }
`));
}

// a build on another machine, line by line as it shares them (sync.py's session lines)
const REMOTE_CLASS = { review: (e) => "t-review " + (e.approved ? "ok" : "no"), error: () => "t-review no", change: () => "t-tool", tool: (e) => "t-tool" + (e.error ? " bad" : ""),
  turn: () => "t-say", cost: () => "t-meta", note: () => "t-meta", status: () => "t-meta", run_started: () => "t-meta", run_done: () => "t-meta", shots: () => "t-meta", task_done: () => "t-meta" };
function remoteSteps(events) {
  const out = [], byTask = new Map();  // several tasks at once: a line carrying a task id goes to that task
  let box = null;
  for (const e of events) {
    if (e.kind === "task_started") {
      box = h("div", { class: "t-task" }, h("div", { class: "t-head" }, h("span", { class: "t-prompt" }, "▶"), h("b", {}, e.title || e.task || "A task"),
        e.role ? h("span", { class: "t-meta" }, ` · ${jobName(e.role)}`) : null, e.index && e.total ? h("span", { class: "t-meta" }, wt(" · {index} of {total}", { index: e.index, total: e.total })) : null));
      out.push(box);
      if (e.task) byTask.set(e.task, box);
      continue;
    }
    if (e.kind === "cost") continue;  // shown with the turn it paid for
    if (!e.line) continue;  // a line that only carries times (where the time went)
    const line = e.kind === "turn" && e.model && /^Attempt \d+ on /.test(e.line) ? `Working with ${modelName(e.model)}` : e.line;
    const el = h("div", { class: "t-line " + (REMOTE_CLASS[e.kind] || (() => "t-meta"))(e) }, h("span", {}, line), e.at ? h("span", { class: "t-cost" }, clock(e.at)) : null);
    const into = (e.task && byTask.get(e.task)) || box || (box = (out.push(h("div", { class: "t-task" })), out[out.length - 1]));
    into.append(el);
  }
  return out;
}

export function stepNode(path, s, key, open) {
  const cost = s.cost ? h("span", { class: "t-cost", title: "What this model turn cost" }, money(s.cost)) : null;
  if (s.kind === "say") return h("div", { class: "t-say" + (s.who === "reviewer" ? " rev" : "") }, h("span", { class: "t-dot" }, "⏺"),
    readIn(h("div", {}, s.who === "reviewer" ? h("b", {}, "Reviewer  ") : null, LINK(s.text)), s.text, s.who === "reviewer" ? "a reviewer's reasons" : "a builder's thinking", path), cost);
  if (s.kind === "attempt") { const n = (String(s.text).match(/Attempt (\d+)/) || [])[1]; return h("div", { class: "t-meta" }, n && n !== "1" ? wt("Try {n}, with {v1}", { n, v1: modelName(s.model) }) : wt("Working with {v1}", { v1: modelName(s.model) })); }
  if (s.kind === "review") return h("div", { class: "t-review " + (s.approved ? "ok" : "no") }, s.approved ? "✓ Approved" : "✗ Sent back", h("span", {}, "  " + (s.text || "")));
  if (s.kind === "finish") return h("div", { class: "t-meta" }, "✓ Finished: ", s.text);
  if (s.kind === "error") return h("div", { class: "t-review no" }, "! A model didn't answer: ", String(s.text).replace(/^[^:]+\/[^:]+:\s*/, ""));
  if (s.kind === "shots") {
    const rec = { dir: s.dir || s.task, task: s.task, pictures: {} };
    return h("div", { class: "t-shots" }, h("div", { class: "t-meta" }, s.pictures.length ? wt("Pictures of the app{v1}", { v1: s.errors ? ` · the page reported ${s.errors} error${s.errors > 1 ? "s" : ""}` : "" }) : wt("No pictures: {note}", { note: s.note })),
      s.pictures.length && path ? h("div", { class: "strip" }, s.pictures.map((k) => picture(shotUrl(path, rec, k), `${SHOT_NAMES[k] || k} · after this task`))) : null);
  }
  const body = s.diff ? diffView(s.diff) : s.output ? h("pre", { class: "t-out" }, LINK(s.output)) : null;
  const line = [h("span", { class: "t-dot" + (s.error ? " bad" : "") }, "●"), h("b", {}, s.label), s.detail ? h("span", { class: "t-detail" + (s.error ? " bad" : "") }, " · " + s.detail) : null, cost];
  if (!body) return h("div", { class: "t-tool" }, line);
  const det = h("details", { class: "t-tool", open: open.has(key) }, h("summary", { title: "Show what it did" }, line), body);
  det.addEventListener("toggle", () => (det.open ? open.add(key) : open.delete(key)));
  return det;
}
function diffView(text) {
  return h("pre", { class: "diff" }, String(text || "").split("\n").map((ln) => h("span", { class:
    ln.startsWith("+++") || ln.startsWith("---") ? "dh" : ln.startsWith("@@") ? "dk" : ln.startsWith("+") ? "da" : ln.startsWith("-") ? "dd" : "" }, ln + "\n")));
}
function outputList(path, outs) {
  if (!path) return null;
  const pics = outs.filter((o) => o.kind === "image"), files = outs.filter((o) => o.kind !== "image");
  return [pics.length ? h("div", { class: "strip outs" }, pics.slice(0, 24).map((o) => h("figure", {}, picture(rawUrl("file", path, o.path), o.path), h("figcaption", {}, o.path.split("/").pop())))) : null,
    files.length ? h("ul", { class: "files" }, files.map((o) => h("li", {}, h("a", { href: rawUrl("file", path, o.path), download: o.path.split("/").pop(), title: "Save this file" }, "⤓ ", o.path),
      h("span", { class: "muted small" }, ` ${fileSize(o.size)}`)))) : null];
}
async function moreDetails(path) {
  let d;
  try { d = await get(`/api/project?${q({ path })}`); } catch { return null; }
  return h("details", { class: "card fold" }, h("summary", { title: "The full record, for when you want every detail" }, "Every detail"),
    h("h3", {}, "The full log"), h("pre", { class: "log" }, d.events.map((e) => `${(e.at || "").slice(11, 16)}  ${e.text}`).join("\n") || "Empty"),
    h("h3", {}, wt("Its files ({length})", { length: d.files.length })), h("pre", { class: "log short" }, d.files.join("\n") || "None yet"),
    tracesFold(path));
}

// ---------- the live view on Watch (1.6.1) ----------
// A web-style project: its page from the preview server (another origin), reloaded 1.5 s after the last step that
// wrote or edited a file it shows. Otherwise the newest picture the builders took, with "Take a new picture". A
// project built on another computer: the picture it published to the hub ("Live view from …"), a data: picture only.
const SHOWN = /\.(html?|css|m?js|jsx|tsx?|vue|svelte|svg|png|jpe?g|webp|gd|tscn|tres|kt|xml|dart|json)$/i;
function liveView(seat) {
  const path = seat.path;
  const pic = h("div", { class: "lv-pic" });
  const line = h("p", { class: "muted small lv-line" }, "Loading the live view…");
  const more = h("details", { class: "lv-more" }, h("summary", { title: "Where the live view comes from" }, "More"), h("p", { class: "small" }));
  let paused = false, lastSeen = "", timer = null, frame = null, url = "", started = false;
  const pause = h("button", { class: "btn small", type: "button", title: "Stop the live view reloading while you look" }, "Pause");
  pause.addEventListener("click", () => { paused = !paused; pause.textContent = paused ? "Carry on" : "Pause"; });
  const take = h("button", { class: "btn small", type: "button", title: "Opens the app as it is now and takes its picture (no AI, no cost)", hidden: true }, "Take a new picture");
  take.addEventListener("click", () => act(take, () => post("/api/project", { path, action: "show_it" }), "Taking a picture: it shows here in a minute"));
  const el = h("section", { class: "card lv-card" }, h("div", { class: "card-head" }, h("h2", { title: "The app itself, as it is being built" }, "Live view"),
    h("div", { class: "row" }, path ? pause : null, path ? take : null)), pic, line, more);
  const stamp = (at) => { const d = at ? new Date(at) : new Date(); return isNaN(d) ? "" : d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }); };
  async function start() {
    if (started || !path) return;
    started = true;
    let L;
    try { L = await get(`/api/project/live?${q({ path })}`); } catch { fill(line, "The live view isn't available for this project."); return; }
    if (L.preview) {
      url = L.preview;
      frame = h("iframe", { class: "lv-frame", src: url, title: "The app as it is being built", sandbox: "allow-scripts allow-forms allow-same-origin", loading: "lazy" });
      fill(pic, frame);
      fill(line, "The app's page, as it is now.");
      fill(more.querySelector("p"), wt("Served from {url} (its own address, so it can't reach the harness). It reloads by itself shortly after a step changes a file it uses.", { url }));
    } else {
      take.hidden = false;
      const rec = L.latest;
      const kind = rec && rec.pictures ? (rec.pictures.desktop ? "desktop" : Object.keys(rec.pictures)[0]) : "";
      fill(pic, kind ? h("img", { src: shotUrl(path, rec, kind), alt: "The newest picture of the app" }) : h("p", { class: "muted small" }, "No picture yet: the builders take one after each finished task."));
      fill(line, kind ? wt("The newest picture, {at}.", { at: stamp(rec.at) }) : "");
      fill(more.querySelector("p"), "This project has no page to show as it is built, so the newest picture the builders took shows here.");
    }
  }
  function steps(tasks) {
    start();
    if (!frame) return;
    let newest = null;
    for (const t of tasks) for (const st of t.steps || []) if ((st.tool === "write_file" || st.tool === "edit_file") && SHOWN.test(st.path || "") && (!newest || (st.at || "") > (newest.at || ""))) newest = st;
    if (!newest || (newest.at || "") <= lastSeen) return;
    const first = !lastSeen;
    lastSeen = newest.at || "";
    if (first) return;  // what was there when the tab opened is already showing
    clearTimeout(timer);
    timer = setTimeout(() => {
      if (paused || !frame) return;
      frame.src = url + (url.includes("?") ? "&" : "?") + "_=" + Date.now();
      fill(line, wt("Updated {at} after {step}", { at: stamp(), step: newest.label || "a change" }));
    }, 1500);
  }
  async function remote(s) {
    if (!s.hub_name) { fill(line, ""); el.hidden = true; return; }
    let r;
    try { r = await get(`/api/hub/live?${q({ name: s.hub_name })}`); } catch { return; }
    const lv = r.live;
    if (lv && String(lv.picture || "").startsWith("data:image/")) {
      fill(pic, h("img", { src: lv.picture, alt: "The app on the other computer", title: "Tap to see it bigger", onclick: () => window.open(lv.picture, "_blank", "noopener") }));
      const who = lv.machine_name || "the other computer";
      fill(line, lv.step ? wt("Live view from {who}, {at} · {step}", { who, at: stamp(lv.at), step: lv.step }) : wt("Live view from {who}, {at}", { who, at: stamp(lv.at) }));
      fill(more.querySelector("p"), "A picture the other computer took after a step changed what the app shows. Only the picture comes here: nothing from that computer runs on this one.");
    } else {
      fill(pic, h("p", { class: "muted small" }, "No live picture yet. The computer that builds it sends one after a step changes what the app shows."));
      fill(line, "");
    }
  }
  if (path) start();
  return { el, steps, remote };
}

// ---------- App: the real app running, and its pictures ----------
export async function appTab(seat, now) {
  if (!seat.path) return hubApp(seat, now);
  const box = h("div", { class: "stack" }, h("p", { class: "muted" }, "Loading…"));
  const start = h("div");  // "This app starts with a command. Start it", then the app in a frame (appstart.js)
  let sig = "";
  if (await has("/api/app")) appStartCard(seat).then((el) => fill(start, el)).catch(() => {});
  const holder = h("div", { class: "stack" }, start, box);
  every(box, async () => {
    const s = now();
    const L = await get(`/api/project/live?${q({ path: seat.path })}`);
    const sg = JSON.stringify([L.latest && L.latest.at, L.history.length, L.preview, L.entry, s.status]);
    if (sg !== sig) { sig = sg; fill(box, liveApp(L), livePictures(seat.path, L, s.status === "done", seat)); }
  }, () => (now().status === "running" ? 4000 : 15000));
  return holder;
}

// "Take pictures now": for a finished project built before the harness took pictures
function takeButton(fn) {
  return h("div", { class: "row" }, h("button", { class: "primary", title: "Opens the app as it is now and takes its pictures (no AI, no cost)",
    onclick: (ev) => act(ev.currentTarget, fn, "Taking the pictures: they show here in a minute", () => refreshHall()) }, "Take pictures now"));
}

// a project another computer builds: the pictures and steps it published to the hub
async function hubApp(seat, now) {
  const box = h("div", { class: "stack" }, h("p", { class: "muted" }, "Loading…"));
  let sig = "";
  return every(box, async () => {
    const s = now();
    const L = await get(`/api/hub/live?${q({ name: seat.hub_name })}`);
    const sg = JSON.stringify([L.latest && L.latest.at, Object.keys(L.pictures), s.status]);
    if (sg === sig) return;
    sig = sg;
    const kinds = Object.keys(L.pictures || {}), rec = L.latest || {}, finished = s.status === "done";
    fill(box, card(h("div", { class: "card-head" }, h("h2", {}, finished && kinds.length ? "Final pictures" : "Pictures"),
      rec.at && kinds.length ? h("span", { class: "muted small" }, finished ? day(rec.at) : ago(rec.at)) : null),
    kinds.length ? h("div", { class: "shots" }, kinds.map((k) => h("figure", { class: "shot " + k }, picture(L.pictures[k], SHOT_NAMES[k] || k), h("figcaption", {}, SHOT_NAMES[k] || k))))
      : [h("p", { class: "muted" }, finished ? "No pictures of this project yet." : "The computer that builds it takes pictures after every finished task. None yet."),
        finished ? takeButton(() => hubCommand(s, "show_it")) : null]));
  }, () => (now().status === "running" ? 6000 : 30000));
}
const day = (iso) => { try { return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }); } catch { return String(iso).slice(0, 10); } };
function liveApp(L) {
  if (!L.preview) {
    return card("The app", h("p", { class: "muted" }, L.entry ? wt("The app opens here in the {name} desktop app.", { name: BRAND.name })
      : L.start_command ? "It starts with a command: start it above." : "Nothing to open yet: the app's first page hasn't been made."));
  }
  const frame = h("iframe", { class: "live-frame", src: L.preview, title: "The app, live", sandbox: "allow-scripts allow-same-origin allow-forms" });
  const wrap = h("div", { class: "live-wrap" }, frame);
  const size = (phone) => { wrap.classList.toggle("phone", phone); sizes.querySelectorAll("button").forEach((b) => { const on = (b.dataset.k === "phone") === phone; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }); };
  const sizes = h("div", { class: "seg", role: "group", "aria-label": "Screen size" },
    h("button", { type: "button", class: "on", "aria-pressed": "true", "data-k": "desktop", title: "As wide as this window", onclick: () => size(false) }, "Computer"),
    h("button", { type: "button", "aria-pressed": "false", "data-k": "phone", title: "As wide as a phone", onclick: () => size(true) }, "Phone"));
  return card(h("div", { class: "card-head" }, h("h2", {}, "The app, live"),
    h("div", { class: "row" }, sizes,
      h("button", { class: "small", title: "Load the app again (after a task changed it)", onclick: () => { frame.src = L.preview; } }, "Reload"),
      h("a", { class: "btn small", href: L.preview, target: "_blank", rel: "noopener", title: "Open the app in its own window" }, "Open in a window"))),
  h("p", { class: "small muted" }, "The real app, running from its folder. It can't reach the internet or the harness itself."),
  wrap);
}
function livePictures(path, L, finished = false, seat = null) {
  const rec = L.latest;
  if (!rec && finished) return card("Pictures", h("p", { class: "muted" }, "No pictures of this project yet."),
    takeButton(() => post("/api/project", { path, action: "show_it" })));
  if (!rec) return card("Pictures", h("p", { class: "muted" }, "The harness takes pictures of the app after every finished task. None yet."));
  const kinds = Object.keys(rec.pictures || {}), errs = rec.errors || [];
  const earlier = (L.history || []).filter((r) => Object.keys(r.pictures || {}).length);
  return card(h("div", { class: "card-head" }, h("h2", {}, finished ? "Final pictures" : "Pictures"),
    h("span", { class: "muted small" }, finished ? day(rec.at) : [rec.title ? wt("after “{title}”", { title: rec.title }) : "after the newest task", ` · ${ago(rec.at)}`])),
    kinds.length ? h("div", { class: "shots" }, kinds.map((k) => h("figure", { class: "shot " + k }, picture(shotUrl(path, rec, k), SHOT_NAMES[k] || k), h("figcaption", {}, SHOT_NAMES[k] || k))))
      : h("p", { class: "muted" }, rec.failed || rec.note || "No pictures this time."),
    kinds.length && rec.note ? h("p", { class: "small muted" }, rec.note) : null,
    rec.task && path ? proofCard(path, rec.task) : null,  // before and after that task, and what a model that can see said
    errs.length ? h("details", {}, h("summary", { title: "Errors the page wrote while the pictures were taken" }, wt("The page reported {length} error{v1}", { length: errs.length, v1: errs.length > 1 ? "s" : "" })), h("pre", { class: "log short" }, errs.join("\n"))) : null,
    earlier.length > 1 ? h("details", {}, h("summary", {}, wt("Earlier pictures ({v1})", { v1: earlier.length - 1 })), h("div", { class: "strip" }, earlier.map((r) => h("figure", {}, picture(shotUrl(path, r, "desktop"), r.title || "An earlier picture"),
      h("figcaption", {}, r.title || "", h("span", { class: "muted" }, " " + ago(r.at))))))) : null);
}

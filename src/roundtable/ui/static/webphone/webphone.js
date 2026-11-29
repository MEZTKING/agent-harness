// The page for an iPhone on your Wi-Fi (webphone.py): to look at only. Plans, progress, the feed and the chat.
// Pairing is a one-time code from the PC; the sign-in is a cookie the page can't read (HttpOnly). Every call goes to
// /m/api/…, where the PC refuses anything but reading: answering, approving and spending stay on the PC and the
// Android app (Safari can't check it is really talking to your PC). Off unless switched on in Settings.
import { h, fill, toast, ago } from "../core.js";
import { t } from "../words.js";

// the desktop's modules call fetch("/api/…"): read through /m/api/… with the cookie; nothing is ever sent
const plainFetch = window.fetch.bind(window);
window.fetch = (input, opts = {}) => {
  const url = typeof input === "string" ? input : input.url;
  if (url.startsWith("/api/")) {
    if ((opts.method || "GET").toUpperCase() !== "GET") return Promise.resolve(new Response(JSON.stringify({ error: t(READ_ONLY) }), { status: 403, headers: { "Content-Type": "application/json" } }));
    return plainFetch("/m" + url, { ...opts, credentials: "same-origin" });
  }
  return plainFetch(input, opts);
};
const READ_ONLY = "The iPhone page only shows things: answer, approve and spend on the PC or in the Android app.";

async function read(path, q = {}) {
  const qs = new URLSearchParams(q).toString();
  const res = await plainFetch(`/m${path}${qs ? "?" + qs : ""}`, { credentials: "same-origin" }).catch(() => null);
  if (!res) throw new Error(t("The PC isn't answering. Check this iPhone is on the same Wi-Fi, then reload."));
  const data = await res.json().catch(() => ({}));
  if (res.status === 401) { const e = new Error(data.error || ""); e.signedOut = true; throw e; }
  if (!res.ok) throw new Error(data.error || t("The PC said no ({n}). Try again.", { n: res.status }));
  return data;
}

const main = () => document.getElementById("main");
const card = (title, ...kids) => h("section", { class: "card" }, title ? h("h2", {}, title) : null, ...kids);
const when = (at) => { try { return at ? ago(typeof at === "number" ? new Date(at).toISOString() : at) : ""; } catch { return ""; } };

function pairing(error = "") {
  document.getElementById("rooms").hidden = true;
  const code = h("input", { type: "text", inputmode: "numeric", autocomplete: "one-time-code", maxlength: "8", "aria-label": "The code on the PC", placeholder: "Code" });
  const out = h("p", { class: "small", "aria-live": "polite" }, error);
  const go = async (ev) => {
    ev.preventDefault();
    fill(out, "Checking…");
    try {
      const res = await plainFetch("/m/pair", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: code.value.trim() }) });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.error || t("The PC said no ({n}). Try again.", { n: res.status }));
      start();
    } catch (e) { fill(out, e.message); }
  };
  fill(main(), h("div", { class: "page" }, h("section", { class: "card wp-pair" },
    h("h2", {}, "Look at your projects on this iPhone"),
    h("p", {}, "On the PC: Settings → Your phone → Make a code. Type it here within two minutes."),
    h("form", { class: "stack", onsubmit: go }, code, h("button", { class: "primary", type: "submit" }, "Pair")),
    out,
    h("details", {}, h("summary", { title: "Why this page only shows things" }, "More"),
      h("p", { class: "small" }, "Safari can't check this page is really talking to your PC, so it only shows plans, progress, the feed and the chat. Answering, approving and spending stay on the PC and the Android app. You stay signed in for 7 days; the PC can remove this iPhone at any time.")))));
  code.focus();
}

// -- the rooms ---------------------------------------------------------------------------------------------------
async function home() {
  const rt = await read("/api/roundtable");
  const seats = (rt.seats || []).filter((s) => s.kind !== "notes");
  const waiting = (rt.needs_you || []).length;
  return h("div", { class: "page" },
    waiting ? h("p", { class: "wp-note", title: "Answer these on the PC or in the Android app" }, waiting === 1 ? t("One thing waits for you – answer it on the PC or the Android app.") : t("{n} things wait for you – answer them on the PC or the Android app.", { n: waiting })) : null,
    card("Your projects", seats.length ? h("ul", { class: "wp-list" }, seats.map((s) => h("li", {},
      h("a", { href: "#/p/" + encodeURIComponent(s.path || s.id) }, h("b", { raw: true }, s.name || s.id)),
      h("span", { class: "small muted" }, s.state || s.detail || ""),
      s.progress && s.progress.total ? h("progress", { max: s.progress.total, value: s.progress.done, title: t("{done} of {total} tasks done", s.progress) }) : null))) : h("p", { class: "muted" }, "No projects yet.")));
}

async function project(path) {
  const [plan, feed] = await Promise.all([read("/api/plan", { path }), read("/api/activity", { limit: 200 }).catch(() => [])]);
  const words = plan.words || {};
  const mine = (Array.isArray(feed) ? feed : []).filter((x) => x.project === plan.name).slice(0, 30);
  return h("div", { class: "page" },
    card(null, h("h2", { raw: true }, words.title || plan.name), h("p", {}, words.state || plan.line || ""),
      words.estimate ? h("p", { class: "small muted" }, words.estimate) : null),
    card("Tasks", (plan.tasks || []).length ? h("ul", { class: "wp-list" }, plan.tasks.map((x) => h("li", {},
      h("span", { class: "wp-tick " + (x.status || ""), title: x.status || "" }, x.status === "done" ? "✓" : x.status === "failed" ? "✗" : "•"),
      h("span", { raw: true }, x.title)))) : h("p", { class: "muted" }, "No tasks yet.")),
    card("What happened", feedList(mine)));
}

function feedList(items) {
  if (!items.length) return h("p", { class: "muted" }, "Nothing yet.");
  return h("ul", { class: "wp-feed" }, items.map((x) => h("li", {},
    h("span", { class: "small muted" }, when(x.at)), " ", h("span", { raw: true }, x.text))));
}

async function feed() {
  const items = await read("/api/activity", { limit: 80 });
  return h("div", { class: "page" }, card("What happened", h("ul", { class: "wp-feed" }, (items || []).map((x) => h("li", {},
    h("span", { class: "small muted" }, when(x.at)), " ", h("b", { raw: true }, x.project || ""), " ", h("span", { raw: true }, x.text))))));
}

async function chats(id) {
  if (!id) {
    const { chats: list } = await read("/api/chats");
    return h("div", { class: "page" }, card("Chat", h("ul", { class: "wp-list" }, (list || []).map((c) => h("li", {},
      h("a", { href: "#/chat/" + encodeURIComponent(c.id) }, h("b", { raw: true }, c.name)), h("span", { class: "small muted", raw: true }, c.last || ""))))));
  }
  const got = await read("/api/chats/read", { chat: id });
  const lines = [...(got.earlier || []), ...(got.lines || [])].slice(-80);
  return h("div", { class: "page" }, card(null,
    h("p", {}, h("a", { href: "#/chat" }, "← Every chat")),
    h("ul", { class: "wp-chat" }, lines.map((x) => h("li", { class: "wp-" + (x.who || "app") },
      h("span", { class: "small muted" }, when(x.at)), h("p", { raw: true }, x.text || "")))),
    h("p", { class: "small muted" }, "To write in the chat, use the PC or the Android app.")));
}

const ROOMS = { hall: home, p: project, feed, chat: chats };
const ROOM_OF = { p: "hall" };

let generation = 0;
async function render() {
  const gen = ++generation;
  const [room, ...args] = (location.hash || "#/").slice(2).split("?")[0].split("/").map(decodeURIComponent);
  const name = ROOMS[room] ? room : "hall";
  document.querySelectorAll("[data-room]").forEach((a) => a.classList.toggle("on", a.dataset.room === (ROOM_OF[name] || name)));
  try {
    const node = await ROOMS[name](...args.filter((x) => x !== undefined && x !== ""));
    if (gen === generation) fill(main(), node);
  } catch (e) {
    if (gen !== generation) return;
    if (e.signedOut) { pairing(t("This iPhone was signed out. Make a new code on the PC and type it here.")); return; }
    fill(main(), h("div", { class: "page" }, card("This page couldn't open", h("p", {}, e.message),
      h("button", { class: "primary", onclick: () => render() }, "Try again"))));
  }
}

let started = false;
async function start() {
  const res = await plainFetch("/m/me", { credentials: "same-origin" }).catch(() => null);
  if (!res) { fill(main(), h("p", {}, "The PC isn't answering. Check this iPhone is on the same Wi-Fi, then reload.")); return; }
  if (res.status === 401) return pairing();
  document.getElementById("rooms").hidden = false;
  if (!started) {
    started = true;
    window.addEventListener("hashchange", render);
    setInterval(() => { if (!document.hidden && !document.getElementById("rooms").hidden) render(); }, 15000);
  }
  await render();
  toast("Connected to the PC – to look only");
}
document.getElementById("signout")?.addEventListener("click", async () => {
  await plainFetch("/m/signout", { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" }, body: "{}" }).catch(() => null);
  pairing("Signed out.");
});
start();

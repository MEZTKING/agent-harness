// The prompt caches still open (1.7.3, harness/cachebook.py): one small "Cache" line per open session on a
// project's Overview and Watch and in the chat, counting down gently; the details behind More. Nothing shows when
// no cache is open. cacheSavedToday() is the Home total.
import { h, fill, get, every, money, q } from "./core.js";
import { t } from "./words.js";

const POLL_MS = 20000;

function mins(s) {
  const n = Math.max(0, Math.round(Number(s) || 0));
  if (n < 60) return t("under a minute");
  const m = Math.round(n / 60);
  return m < 90 ? t("{m} min", { m }) : t("{h} hours", { h: Math.round(n / 3600) });
}

/** "Cache warm – 54 min left" (and its kin) from the seconds left; "" once it has gone cold. */
export function cacheWords(sure, maybe) {
  if (sure > 0 && maybe > sure) return t("Cache warm – {a} at the cheapest, then perhaps kept for {b}", { a: mins(sure), b: mins(maybe) });
  if (sure > 0) return t("Cache warm – {a} left", { a: mins(sure) });
  if (maybe > 0) return t("Cache may still be warm – up to {a}", { a: mins(maybe) });
  return "";
}

function styles() {
  if (typeof document === "undefined" || document.getElementById("cache-style")) return;
  document.head.append(h("style", { id: "cache-style" }, `
.cache-line { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 10px; margin: 6px 0; font-size: 0.92em; }
.cache-line .cache-dot { color: var(--color-ok, #6fcf97); }
.cache-line .cache-saved { color: var(--color-ok, #6fcf97); }
.cache-line details:not([open]) summary { font-weight: normal; color: var(--color-muted, inherit); font-size: 0.92em; }
.cache-line details[open] { flex-basis: 100%; } .cache-line details ul { margin: 4px 0 0 18px; padding: 0; }
.cache-box:empty { display: none; }`));
}

function row(c, left) {
  const sure = Math.max(0, c.sure_left_s - left), maybe = Math.max(0, c.maybe_left_s - left);
  const words = cacheWords(sure, maybe);
  if (!words) return null;
  return h("div", { class: "cache-line", title: t("Text the model has read already is kept for a while, so the next step reads it for much less. This is how long it stays cheap.") },
    h("span", { class: "cache-dot", "aria-hidden": "true" }, "●"),
    h("b", {}, words),
    h("span", { class: "muted" }, t("{who} · {model} {route}", { who: c.who, model: c.model, route: c.route })),
    h("span", { class: "cache-saved" }, c.saved_usd > 0 ? t("Saved so far: {v}", { v: money(c.saved_usd) }) : t("Saved so far: nothing yet")),
    h("details", { class: "fold" }, h("summary", { title: t("Tokens, lifetime and calls") }, t("More")),
      h("ul", { class: "small" },
        h("li", {}, ({ "5m": t("Kept 5 minutes after each use"), "1h": t("Kept an hour after each use"), auto: t("Kept by the service itself") })[c.ttl] || ""),
        h("li", {}, t("Read from the cache: {n} tokens", { n: Number(c.read_tokens || 0).toLocaleString() })),
        h("li", {}, t("Written to the cache: {n} tokens", { n: Number(c.write_tokens || 0).toLocaleString() })),
        h("li", {}, t("Model calls: {n}", { n: c.calls })),
        c.saved_usd > 0 ? null : h("li", {}, t("The first write costs a little more than normal; the next reads pay it back.")),
        c.verified ? null : h("li", {}, t("How long this service keeps it isn't published: the time is a best guess.")))));
}

/** The Cache line(s) for a project ({path}) or a chat ({chat}). Empty when nothing is open. */
export function cacheLine(where) {
  styles();
  const box = h("div", { class: "cache-box", "aria-live": "off" });
  let data = { open: [] }, fetched = Date.now();
  const draw = () => {
    const left = (Date.now() - fetched) / 1000;
    fill(box, ...(data.open || []).map((c) => row(c, left)));
    return (data.open || []).length > 0;
  };
  every(box, async () => {
    data = await get(`/api/cache?${q(where)}`);
    fetched = Date.now();
    draw();
  }, POLL_MS);
  let seen = false, waits = 0;
  const tick = () => {  // a gentle countdown between fetches; stops once the page has moved on
    if (!box.isConnected) { if (seen || ++waits > 8) return; } else { seen = true; draw(); }
    setTimeout(tick, 15000);
  };
  setTimeout(tick, 15000);
  return box;
}

/** "Cache saved today: $0.42" for Home; nothing when it saved nothing yet. */
export function cacheSavedToday() {
  styles();
  const box = h("span", { class: "cache-today muted small", title: t("What the prompt caches saved today, next to sending everything as new text") });
  every(box, async () => {
    const d = await get("/api/cache");
    fill(box, d.saved_today > 0 ? t("Cache saved today: {v}", { v: money(d.saved_today) }) : null);
  }, 60000);
  return box;
}

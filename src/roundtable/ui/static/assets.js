// Ready-made assets (1.6; ui/assetsapi.py, harness/assetstage.py). Two cards and the chat card's face:
//   assetsCard(path)     a project's "Ready-made assets": one line (how many, credits), each asset with where it came
//                        from and free or paid; what waits for a tap (Use it, Not this one); details behind More.
//   assetSettingsCard()  Settings → Services → "Ready-made assets": which sources are on, the size, "Add free CC0
//                        assets without asking" (off), Git LFS, and the Sketchfab and Freesound key forms.
//   assetFace(card)      the picture, price, licence and saving of an asset card in the chat (chatcard.js).
//   findAssetsCard()     the Tools page's "Ready-made assets" (1.6.1): search Fab, Sketchfab, Freesound, OpenGameArt,
//                        Kenney, Poly Haven and the rest at once; thumbnail cards; a store's page only opens for you.
// Short first, details behind More. Nothing shows on an older PC that hasn't the routes. Theme tokens only.
import { h, fill, get, post, has, act, dialog, q } from "./core.js";
import { t, keep } from "./words.js";

const STYLE = `
.as-list { display: grid; gap: 6px; margin: 6px 0; }
.as-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 6px 10px; border: 1px solid var(--color-line);
  border-radius: var(--radius-small); background: var(--color-surface); }
.as-row .grow { flex: 1 1 160px; min-width: 0; }
.as-row.waiting { border-style: dashed; border-color: var(--color-accent); }
.as-acts { display: flex; gap: 8px; flex-wrap: wrap; margin: 6px 0 2px; }
.as-more { margin-top: 6px; border: 1px solid var(--color-line); border-radius: var(--radius-small); background: var(--color-sunken); padding: 4px 10px; }
.as-more > summary { cursor: pointer; padding: 2px 0; }
.as-more p { margin: 3px 0; overflow-wrap: anywhere; }
.as-bad { color: var(--color-bad); }
.as-face { display: flex; gap: 10px; align-items: flex-start; }
.as-thumb { inline-size: 72px; block-size: 72px; padding: 0; object-fit: cover; border-radius: var(--radius-small); border: 1px solid var(--color-line);
  background: var(--color-sunken); flex: none; cursor: zoom-in; overflow: hidden; display: grid; place-items: center; }
.as-thumb img { inline-size: 100%; block-size: 100%; object-fit: cover; display: block; }
.as-thumb.small { inline-size: 44px; block-size: 44px; }
.as-letters { font-weight: 700; font-size: 20px; color: var(--color-muted); letter-spacing: 1px; }
.as-thumb.small .as-letters { font-size: 14px; }
.as-pics { display: flex; gap: 8px; overflow-x: auto; padding-block: 4px; }
.as-pics img { block-size: 220px; max-inline-size: 100%; border-radius: var(--radius-small); border: 1px solid var(--color-line); background: var(--color-sunken); }
.as-facts { display: grid; grid-template-columns: max-content 1fr; gap: 3px 12px; margin: 8px 0; font-size: 13px; }
.as-facts dt { color: var(--color-muted); }
.as-facts dd { margin: 0; overflow-wrap: anywhere; }
.as-face .as-words { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.as-price { font-size: 13px; color: var(--color-text); font-weight: 600; }
.as-lic, .as-why, .as-works { font-size: 12.5px; color: var(--color-muted); margin: 0; }
.as-save { font-size: 12.5px; color: var(--color-good); margin: 0; }
.as-src { display: grid; gap: 6px; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); margin: 6px 0; }
.as-src label { display: flex; gap: 8px; align-items: flex-start; padding: 6px 10px; border: 1px solid var(--color-line);
  border-radius: var(--radius-small); background: var(--color-surface); }
`;
let styled = false;
export const style = () => { if (!styled && typeof document !== "undefined") { document.head.append(h("style", { id: "as-style" }, STYLE)); styled = true; } };

/** A link the app may open: https on the address the PC already checked (allowed_link), else "". */
export function safeLink(url) {
  try { const u = new URL(String(url || "")); return u.protocol === "https:" ? u.href : ""; } catch (e) { return ""; }
}

// -- the chat card's face --------------------------------------------------------------------------------------------
/** The picture an asset card shows: the PC's kept thumbnail (a data: address, never a remote picture), or a plain
 *  placeholder with its initials. Tapping it opens the bigger view. */
export function thumbOf(a, title, path, size = "") {
  const pic = String(a.thumb || "").startsWith("data:image/") ? a.thumb : "";
  const b = h("button", { type: "button", class: "as-thumb" + (size ? " " + size : ""), title: t("See bigger pictures and more details"),
    "aria-label": t("More about {name}", { name: keep(title || "") }) },
    pic ? h("img", { src: pic, alt: "" }) : h("span", { class: "as-letters", "aria-hidden": "true" }, keep(a.initials || "?")));
  b.addEventListener("click", (ev) => { ev.stopPropagation(); bigView(a, title, path); });
  return b;
}

/** The bigger view: the source's own pictures (fetched once by the PC, as data: addresses) and the facts. */
export async function bigView(a, title, path) {
  const pics = h("div", { class: "as-pics" }, a.thumb ? h("img", { src: a.thumb, alt: "" }) : null);
  const facts = (rows) => h("dl", { class: "as-facts" }, ...(rows || []).flatMap((r) => [h("dt", {}, t(r.label)), h("dd", {}, keep(r.text))]));
  const factsBox = h("div", {}, facts(a.details));
  const note = h("p", { class: "muted small" }, a.see_on ? keep(t(a.see_on)) : "");
  const moreBox = h("details", { class: "as-more", hidden: true }, h("summary", {}, t("More")), h("p", { class: "small pre-line" }));
  const body = h("div", {}, pics, note, factsBox, moreBox);
  if (path && a.offer && (await has("/api/assets/preview"))) {
    get("/api/assets/preview?path=" + encodeURIComponent(path) + "&offer=" + encodeURIComponent(a.offer)).then((v) => {
      const got = (v.pictures || []).filter((u) => String(u).startsWith("data:image/"));
      if (got.length) fill(pics, ...got.map((u) => h("img", { src: u, alt: "" })));
      if (v.details) fill(factsBox, facts(v.details));
      if (v.see_on) note.textContent = t(v.see_on);
      if (v.more) { moreBox.hidden = false; moreBox.querySelector("p").textContent = v.more; }
    }).catch(() => {});
  }
  if (!a.thumb && !a.see_on) note.textContent = t("No pictures for this one.");
  await dialog({ title: keep(title || t("Ready-made asset")), body, yes: t("Close"), no: null, wide: true });
}

export function assetFace(card, path = "") {
  style();
  const a = card.asset || {};
  const stars = typeof a.stars === "number" && a.stars > 0 ? t("{n} stars", { n: a.stars.toFixed(1).replace(/\.0$/, "") }) : "";
  return h("div", { class: "as-face" },
    thumbOf(a, card.title, path),
    h("div", { class: "as-words" },
      a.price ? h("span", { class: "as-price", title: t("What it costs. Paid ones are bought by you on its own site, never in the app.") }, keep(a.price)) : null,
      a.licence ? h("p", { class: "as-lic", title: t("What its licence lets you do") }, keep(a.licence)) : null,
      a.saving ? h("p", { class: "as-save", title: t("The plan's own estimate of the work it replaces, less fitting it in") }, keep(a.saving)) : null,
      a.why ? h("p", { class: "as-why" }, keep(a.why)) : null,
      a.works_with || stars ? h("p", { class: "as-works" }, keep([a.works_with, stars].filter(Boolean).join(" · "))) : null,
      safeLink(a.listen) ? h("audio", { controls: true, preload: "none", src: safeLink(a.listen), title: t("Listen to it before you choose") }) : null));
}

// -- a project's ready-made assets ----------------------------------------------------------------------------------------
export function assetsCard(path) {
  style();
  const box = h("section", { class: "card" },
    h("div", { class: "card-head" }, h("h2", { title: t("Art, sounds, fonts and add-ons made by others that this project uses, and their licences") }, t("Ready-made assets"))));
  const body = h("div", {}, h("p", { class: "muted small" }, t("Looking…")));
  box.append(body);
  const load = async () => {
    if (!(await has("/api/assets"))) { box.remove(); return; }
    try {
      const v = await get(`/api/assets?${q({ path })}`);
      fill(body, ...parts(path, v, load), lookRow(path, v, body, load));  // 1.6.1: always here, with Look for some
    } catch (e) { fill(body, h("p", { class: "muted" }, t("Couldn't read this project's ready-made assets. Open it again to retry."))); }
  };
  load();
  return box;
}

// "Look for ready-made assets" for this project now (POST /api/assets/look), with optional words.
function lookRow(path, v, body, reload) {
  const words = h("input", { type: "search", class: "grow", "aria-label": t("What to look for"), placeholder: t("What to look for (optional)") });
  const go = h("button", { class: "btn small" + (v.assets.length || v.offers.length ? "" : " primary"), type: "submit",
    title: t("Looks in Fab, Sketchfab, Freesound, OpenGameArt, Kenney, Poly Haven and more. Free: no AI is used. Nothing is added until you tap.") },
  t("Look for ready-made assets"));
  const form = h("form", { class: "as-acts" }, words, go);
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    act(go, async () => { const r = await post("/api/assets/look", { path, words: words.value }); fill(body, ...parts(path, r, reload), lookRow(path, r, body, reload)); },
      () => t("Looked."));
  });
  return form;
}

function parts(path, v, reload) {
  const bad = v.check && !v.check.ok;
  const rows = v.assets.map((a) => assetRow(path, a, reload));
  const offers = v.offers.map((o) => offerRow(path, o, reload));
  const problems = bad ? h("div", { class: "as-list" }, v.check.problems.map((p) => h("p", { class: "small as-bad" }, keep(p.text)))) : null;
  const more = h("details", { class: "as-more" }, h("summary", { title: t("The release check and this project's switches") }, t("More")),
    v.check ? h("p", { class: "small" }, keep(v.check.headline)) : null,
    ...(v.check && v.check.warnings || []).map((w) => h("p", { class: "small muted" }, keep(w))),
    projectActs(path, v, reload));
  return [h("p", { class: bad ? "as-bad" : "" }, h("b", {}, keep(v.headline)), " · ", keep(v.line)), problems,
    offers.length ? h("div", { class: "as-list" }, offers) : null, rows.length ? h("div", { class: "as-list" }, rows) : null, more];
}

function assetRow(path, a, reload) {
  const free = a.free ? t("Free") : t("Paid by you");
  const credit = a.credit ? t("Credit needed") : t("No credit needed");
  const link = safeLink(a.link);
  const remove = h("button", { class: "btn small", title: t("Take it and its files out of this project. Asks first.") }, t("Remove"));
  remove.addEventListener("click", () => act(remove, async () => {
    const ask = await post("/api/assets/remove", { path, id: a.id });
    if (ask && ask.confirm && !(await dialog({ title: t("Remove it?"), text: ask.question, yes: t("Remove"), danger: true }))) return;
    await post("/api/assets/remove", { path, id: a.id, confirmed: true });
    await reload();
  }));
  const m = a.more || {};
  const more = h("details", { class: "as-more" }, h("summary", { title: t("Its licence, where its files are and what may not be done with it") }, t("More")),
    h("p", { class: "small" }, keep(a.licence)),
    h("p", { class: "small muted" }, t("Licence: {name}", { name: keep(m.licence_name || "") })),
    m.author ? h("p", { class: "small muted" }, t("By {who}", { who: keep(m.author) })) : null,
    h("p", { class: "small muted" }, t("{n} files, {mb} MB, in {where}", { n: a.files, mb: a.mb, where: keep(a.folder || "") })),
    m.credit_line ? h("p", { class: "small" }, t("Credit: {line}", { line: keep(m.credit_line) })) : null,
    ...(m.rules || []).map((r) => h("p", { class: "small" }, keep(t(r)))),
    link ? h("p", { class: "small" }, h("a", { href: link, target: "_blank", rel: "noopener noreferrer", title: t("Opens its page in your browser") }, t("Its page"))) : null,
    h("div", { class: "as-acts" }, remove));
  return h("div", { class: "as-row" }, thumbOf({ thumb: a.thumb, initials: a.initials, details: [
      { label: "Licence", text: a.licence }, { label: "From", text: a.from }] }, a.name, "", "small"),
    h("div", { class: "grow" }, h("div", {}, keep(a.name)), h("span", { class: "muted small" }, [keep(a.from), free, credit].join(" · "))), more);
}

function offerRow(path, o, reload) {
  const acts = (o.buttons || []).map((b) => {
    if (b.id === "open") {
      const link = safeLink(o.link);
      return link ? h("a", { class: "btn small", href: link, target: "_blank", rel: "noopener noreferrer",
        title: t("Opens its page in your browser: get or buy it there, then tap Already have it") }, keep(b.words)) : null;
    }
    const btn = h("button", { class: "btn small" + (b.primary ? " primary" : ""), title: TIPS[b.id] ? TIPS[b.id]() : "" }, keep(b.words));
    btn.addEventListener("click", () => answer(path, o, b.id, btn, reload));
    return btn;
  });
  const waiting = o.state === "waiting_pc" || o.state === "have_it";
  return h("div", { class: "as-row waiting" }, thumbOf({ ...o, offer: o.id }, o.title, path, "small"),
    h("div", { class: "grow" }, h("div", {}, keep(o.title)),
      h("span", { class: "muted small" }, waiting ? t("Waiting for your PC to add it") : keep([o.price, o.saving].filter(Boolean).join(" · ")))),
    h("div", { class: "as-acts" }, acts));
}

const TIPS = { use: () => t("An agent fetches it into the project and tells the builders"), not_this: () => t("It won't be used; nothing is fetched"),
  have_it: () => t("You've got it on its site: your PC adds it to the project") };

async function answer(path, o, button, btn, reload) {
  await act(btn, async () => {
    let confirmed = false;
    if (button === "use" && o.confirm) {
      if (!(await dialog({ title: t("Are you sure?"), text: keep(o.confirm), yes: t("Use it"), no: t("Not now") }))) return;
      confirmed = true;
    }
    let r = await post("/api/assets/answer", { path, offer: o.id, button, confirmed });
    if (r.confirm && !confirmed) {
      if (!(await dialog({ title: t("Are you sure?"), text: keep(r.confirm), yes: t("Use it"), no: t("Not now") }))) return;
      r = await post("/api/assets/answer", { path, offer: o.id, button, confirmed: true });
    }
    if (!r.ok && r.reply) throw new Error(r.reply);
    await reload();
    return r.reply;
  }, (r) => r || t("Done."));
}

function projectActs(path, v, reload) {
  const p = v.project || {};
  const priv = h("label", { class: "small", title: t("A private repository may keep shop-bought assets in it; a public one never does") },
    h("input", { type: "checkbox", checked: p.public_repo === false }), " ", t("This project's repository is private"));
  priv.querySelector("input").addEventListener("change", (e) =>
    act(null, () => post("/api/assets/project", { path, public_repo: e.target.checked ? false : true }), t("Saved."), reload));
  const lfs = h("label", { class: "small", title: t("Big files go in Git LFS storage, only in a private repository") },
    h("input", { type: "checkbox", checked: !!p.lfs_ok }), " ", t("Keep big files in the project's history"));
  lfs.querySelector("input").addEventListener("change", (e) =>
    act(null, () => post("/api/assets/project", { path, lfs_ok: e.target.checked }), t("Saved."), reload));
  const again = h("button", { class: "btn small", title: t("Check every borrowed asset is recorded and allowed") }, t("Check now"));
  again.addEventListener("click", () => act(again, () => post("/api/assets/check", { path }), (r) => (r.check ? r.check.headline : t("Checked.")), reload));
  return h("div", { class: "as-acts" }, again, priv, lfs);
}

// -- Settings → Assets -------------------------------------------------------------------------------------------------
export function assetSettingsCard() {
  style();
  const box = h("section", { class: "card", id: "settings-assets" },
    h("div", { class: "card-head" }, h("h2", { title: t("Where ready-made art, sounds and fonts come from, and what may be added without asking you") }, t("Ready-made assets"))));
  const body = h("div", {}, h("p", { class: "muted small" }, t("Looking…")));
  box.append(body);
  const load = async () => {
    if (!(await has("/api/assets/settings"))) { box.remove(); return; }
    try { fill(body, ...settingsParts(await get("/api/assets/settings"), load)); }
    catch (e) { fill(body, h("p", { class: "muted" }, t("Couldn't read the asset settings. Open this page again to retry."))); }
  };
  load();
  return box;
}

// The key a source needs, saved in this computer's key store (POST /api/setup/keys, as under Settings → Keys).
function keyForm(x, reload) {
  const input = h("input", { type: "password", class: "grow", autocomplete: "off", "aria-label": t("{name} key", { name: x.name }),
    placeholder: x.has_key ? t("Saved. Paste a new key to replace it") : t("Paste your {name} key", { name: x.name }) });
  const saveKey = (ev) => {
    const value = input.value.trim();
    if (!value) { input.focus(); return; }
    act(ev.currentTarget, () => post("/api/setup/keys", { keys: { [x.key_env]: value } }), t("Key saved."), () => { input.value = ""; reload(); });
  };
  return h("div", { class: "as-key" },
    x.key_words ? h("p", { class: "muted small" }, t(x.key_words)) : null,
    h("div", { class: "as-acts" }, input,
      h("button", { class: "small", title: t("Kept in this computer's safe key store, never in a file you can read"), onclick: saveKey }, x.has_key ? t("Replace") : t("Save"))));
}

function settingsParts(v, reload) {
  const s = v.settings || {};
  const on = (v.sources || []).filter((x) => x.on).length;
  const save = (changes) => act(null, () => post("/api/assets/settings", changes), t("Saved."), reload);
  const toggle = (key, words, tip) => {
    const l = h("label", { class: "small", title: tip }, h("input", { type: "checkbox", checked: !!s[key] }), " ", words);
    l.querySelector("input").addEventListener("change", (e) => save({ [key]: e.target.checked }));
    return l;
  };
  const head = h("p", {}, s.suggest ? t("The plan looks for ready-made assets in {n} places. Nothing is added until you tap.", { n: on })
    : t("The plan doesn't look for ready-made assets."));
  const sources = h("div", { class: "as-src" }, (v.sources || []).map((x) => {
    const l = h("label", { title: x.how ? t(x.how) : "" }, h("input", { type: "checkbox", checked: !!x.on, disabled: !x.terms_checked }),
      h("span", {}, h("b", {}, keep(x.name)), h("br"), h("span", { class: "muted small" },
        !x.terms_checked ? t("Off until its terms are read") : x.needs_key && !x.has_key ? t("Needs your account: add its key below") : t(x.how || ""))));
    l.querySelector("input").addEventListener("change", (e) => save({ sources: { [x.id]: e.target.checked } }));
    return x.needs_key && x.terms_checked ? h("div", {}, l, keyForm(x, reload)) : l;
  }));
  const size = h("select", { "aria-label": t("Picture size"), title: t("How big the textures and skies are when they're fetched") },
    ["1k", "2k", "4k"].map((r) => h("option", { value: r, selected: s.resolution === r }, r.toUpperCase())));
  size.addEventListener("change", () => save({ resolution: size.value }));
  const more = h("details", { class: "as-more" }, h("summary", { title: t("Each source, the size of what is fetched, and Git LFS") }, t("More")),
    sources, h("div", { class: "as-acts" }, h("label", { class: "small" }, t("Picture size"), " ", size),
      toggle("lfs", t("Big files may go in Git LFS (private repositories only)"), t("Only for a private repository, and only once you say yes for that project"))));
  return [head, h("div", { class: "as-acts" },
    toggle("suggest", t("Look for ready-made assets before each plan"), t("A quick search, no AI cost: the planner sees what could save work")),
    toggle("add_cc0_without_asking", t("Add free CC0 assets without asking"), t("Only free ones anyone may use for anything; you see them in the list afterwards"))),
  more];
}

// -- the Tools page: search everywhere (1.6.1) ----------------------------------------------------------------------------
const FIND_WHAT = [["other", "Anything"], ["model", "3D models"], ["texture", "Textures"], ["sprite", "2D art"], ["sound", "Sounds"],
  ["music", "Music"], ["font", "Fonts"], ["add-on", "Add-ons"]];
export function findAssetsCard() {
  style();
  const words = h("input", { type: "search", class: "grow", "aria-label": t("What you're looking for"), placeholder: t("Like “low-poly trees” or “door creak”") });
  const what = h("select", { "aria-label": t("What kind"), title: t("What kind of thing to look for") }, FIND_WHAT.map(([id, w]) => h("option", { value: id }, t(w))));
  const out = h("div", { class: "as-list", "aria-live": "polite" });
  const go = h("button", { class: "primary small", type: "submit", title: t("Looks in every place at once. Free: no AI is used.") }, t("Search"));
  const form = h("form", { class: "as-acts" }, words, what, go);
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    if (!words.value.trim()) { words.focus(); return; }
    act(go, async () => {
      fill(out, h("p", { class: "muted small" }, t("Looking…")));
      const r = await post("/api/assets/search", { words: words.value, what: what.value });
      fill(out, ...findResults(r));
    });
  });
  const box = h("section", { class: "card", id: "tools-assets" },
    h("div", { class: "card-head" }, h("h2", { title: t("Art, models, sounds and fonts others made, free or paid") }, t("Ready-made assets"))),
    h("p", {}, t("Look in Fab, Sketchfab, Freesound, OpenGameArt, Kenney, Poly Haven and more at once.")),
    form, out,
    h("details", { class: "as-more" }, h("summary", { title: t("Where it looks and what it may do") }, t("More")),
      h("p", { class: "small" }, t("A paid one is bought by you on its own site, never in the app. For Fab, its page opens and you press Add to Project there.")),
      h("p", { class: "small" }, t("New projects look for these by themselves when you say yes in the wizard; the project's page lists what it found.")),
      h("p", { class: "small" }, h("a", { href: "#/settings/services", title: t("Which places are searched, and the keys some need") }, t("Choose the places to look in")))));
  has("/api/assets/search").then((ok) => { if (!ok) box.remove(); }).catch(() => {});
  return box;
}

function findResults(r) {
  const rows = (r.results || []).map((x) => {
    const link = safeLink(x.link);
    return h("div", { class: "as-row" },
      thumbOf({ thumb: x.thumb, initials: x.initials, details: [{ label: "Licence", text: x.licence }, { label: "From", text: x.site }] }, x.title, "", "small"),
      h("div", { class: "grow" }, h("div", {}, keep(x.title)),
        h("span", { class: "muted small" }, keep([x.site, x.price].filter(Boolean).join(" · "))),
        x.why ? h("p", { class: "as-why" }, keep(x.why)) : null),
      link ? h("a", { class: "btn small", href: link, target: "_blank", rel: "noopener noreferrer", title: t(x.open_tip || "") }, keep(t(x.open_words || "Open"))) : null);
  });
  const head = rows.length ? h("p", { class: "small muted" }, t("{n} found in {where}.", { n: rows.length, where: keep((r.searched || []).join(", ")) }))
    : h("p", {}, t("Nothing found. Try other words."));
  const notes = (r.notes || []).length ? h("details", { class: "as-more" }, h("summary", {}, t("Some places didn't answer")),
    ...(r.notes || []).map((n) => h("p", { class: "small muted" }, keep(n)))) : null;
  return [head, ...rows, notes];
}

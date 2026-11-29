// Your own GitHub projects (1.7.4; ghrepos.py, ui/reposapi.py). In New project: "Work on something I already have"
// – from GitHub (your repositories through your GitHub key; tap one and it's fetched with a bar) or a folder on this
// PC (the window's folder picker, or the address typed). On a project's Overview: its repository behind More, Send to
// GitHub (a pull request, asked first the first time) and Get the latest from GitHub (a clash is a plain card).
import { h, fill, get, post, q, toast, dialog, ago, card, plural } from "./core.js";
import { installBar } from "./installbar.js";
import { t } from "./words.js";

const KEY_NAME = "ROUNDTABLE_GITHUB_TOKEN";

async function follow(job, bar) {
  for (;;) {
    let j;
    try { j = await get(`/api/jobs/${encodeURIComponent(job.id)}`); } catch (e) { if (bar) bar.show({ phase: "failed", words: e.message }); return { status: "failed", error: e.message }; }
    if (bar) bar.show(j.progress);
    if (j.status !== "running") {
      if (j.status === "failed" && bar) bar.show({ phase: "failed", words: j.error || "It stopped." });
      return j;
    }
    await new Promise((res) => setTimeout(res, 600));
  }
}

// ---------- New project: the two ways ----------
export function existingChooser(onPicked, onBack) {
  const body = h("div", { class: "stack" });
  const ways = () => fill(body,
    h("article", { class: "ask" },
      h("div", { class: "ask-head" }, h("span", { class: "chip" }, "Yours")),
      h("h3", { class: "ask-q" }, "Where is it?"),
      h("p", { class: "ask-detail" }, "The harness works on its own branch and never changes your main one. Nothing goes to GitHub until you say so."),
      h("div", { class: "ask-opts" },
        h("button", { class: "ask-opt rec", type: "button", onclick: () => fromGitHub(body, onPicked, ways) },
          h("b", {}, h("kbd", {}, 1), h("span", { class: "grow" }, "From GitHub"), h("span", { class: "rec-mark" }, "Recommended")),
          h("span", {}, "Choose one of your repositories; it's fetched onto this PC.")),
        h("button", { class: "ask-opt", type: "button", onclick: () => fromFolder(body, onPicked, ways) },
          h("b", {}, h("kbd", {}, 2), "A folder on this PC"), h("span", {}, "One you've already got here, with git in it.")),
        h("button", { class: "ask-opt", type: "button", onclick: onBack }, h("b", {}, h("kbd", {}, 3), "Go back"), h("span", {}, "Make something new instead.")))));
  ways();
  return body;
}

// the inline key card: the app's own key form (Settings → Keys uses the same call)
function keyCard(v, after) {
  const input = h("input", { type: "password", class: "grow", autocomplete: "off", "aria-label": "GitHub key", placeholder: "Paste your GitHub key" });
  return card("Add your GitHub key first",
    h("p", {}, "The harness lists your repositories with it, and uses it only for GitHub."),
    h("details", {}, h("summary", { class: "small muted" }, "How to make one"), h("p", { class: "small" }, v.help),
      h("a", { class: "btn small", href: v.token_page, target: "_blank", rel: "noopener", title: "GitHub's page for a new fine-grained token" }, "Make a key on GitHub")),
    v.can_save_key ? h("div", { class: "row" }, input, h("button", { class: "primary", onclick: async (ev) => {
      if (!input.value.trim()) return toast("Paste the key first.", true);
      ev.currentTarget.disabled = true;
      try { await post("/api/setup/keys", { keys: { [KEY_NAME]: input.value.trim() } }); input.value = ""; toast("GitHub key saved"); after(); }
      catch (e) { toast(e.message, true); ev.currentTarget.disabled = false; }
    } }, "Save")) : h("p", { class: "muted small" }, "Open the desktop app to save your GitHub key."));
}

export function repoRow(r, onTap) {
  return h("button", { class: "repo-row", type: "button", title: r.description || r.full_name, onclick: onTap },
    h("span", { class: "grow" }, h("b", {}, r.name), " ", h("span", { class: "pill" + (r.private ? "" : " info"), title: r.private ? "Only you (and people you let in) can see it" : "Anyone can see it" }, r.private ? "Private" : "Public"),
      r.description ? h("span", { class: "muted small repo-desc" }, r.description) : null),
    h("span", { class: "muted small repo-meta" }, r.language || "", r.language && r.pushed_at ? " · " : "", r.pushed_at ? t("changed {v1}", { v1: ago(r.pushed_at) }) : ""));
}

async function fromGitHub(body, onPicked, back) {
  fill(body, h("p", { class: "muted" }, "Looking at your GitHub…"));
  let v;
  try { v = await get("/api/repos"); } catch (e) { fill(body, card("GitHub didn't answer", h("p", {}, e.message), h("div", { class: "row" }, h("button", { onclick: () => fromGitHub(body, onPicked, back) }, "Try again"), h("button", { onclick: back }, "Go back")))); return; }
  if (!v.key) { fill(body, keyCard(v, () => fromGitHub(body, onPicked, back)), h("button", { onclick: back }, "Go back")); return; }
  const list = h("div", { class: "repo-list" });
  const bar = installBar();
  const search = h("input", { class: "grow", type: "search", placeholder: "Search your repositories", "aria-label": "Search your repositories" });
  const draw = () => {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = v.repos.filter((r) => words.every((w) => `${r.full_name} ${r.description} ${r.language}`.toLowerCase().includes(w)));
    fill(list, shown.length ? shown.map((r) => repoRow(r, () => fetchIt(r))) : h("p", { class: "muted" }, v.repos.length ? "None like that." : "No repositories on GitHub yet, or your key can't see them. Give the key the repositories you want on GitHub."));
  };
  const fetchIt = async (r) => {
    for (const b of list.querySelectorAll("button")) b.disabled = true;
    try {
      const res = await post("/api/repos", { action: "clone", repo: r.full_name });
      if (res.job) {
        const j = await follow(res.job, bar);
        if (j.status !== "done") { for (const b of list.querySelectorAll("button")) b.disabled = false; return; }
      } else toast(res.reply);
      onPicked({ repo: r.full_name, path: res.path, name: r.name });
    } catch (e) { bar.show({ phase: "failed", words: e.message }); for (const b of list.querySelectorAll("button")) b.disabled = false; }
  };
  search.addEventListener("input", draw);
  draw();
  fill(body, card(h("div", { class: "card-head" }, h("h2", {}, "Your GitHub repositories"), h("span", { class: "muted" }, plural(v.repos.length, "repository", "repositories"))),
    h("p", { class: "muted small" }, "Tap one: it's fetched into your projects folder."), h("div", { class: "row" }, search), bar, list),
  h("button", { onclick: back }, "Go back"));
  search.focus();
}

function fromFolder(body, onPicked, back) {
  const typed = h("input", { class: "grow", placeholder: "Where it is, e.g. C:\\Users\\you\\my-app", "aria-label": "The folder's address" });
  const typedRow = h("div", { class: "row", hidden: true }, typed, h("button", { class: "primary", onclick: () => use(typed.value) }, "Use this folder"));
  const out = h("p", { class: "small", "aria-live": "polite" });
  const use = async (path) => {
    try { const r = await post("/api/repos", { action: "check", path }); onPicked({ path: r.path, name: r.name, github: r.github }); }
    catch (e) { out.className = "small bad"; out.textContent = e.message; typedRow.hidden = false; }
  };
  fill(body, card("A folder on this PC",
    h("p", { class: "muted small" }, "Choose the app's folder: the one with its .git folder in it."),
    h("div", { class: "row" }, h("button", { class: "primary", onclick: async () => {
      try { const r = await post("/api/repos", { action: "pick" }); if (r.folder) use(r.folder); }
      catch (e) { out.className = "small muted"; out.textContent = e.message; typedRow.hidden = false; typed.focus(); }
    } }, "Choose a folder…"), h("button", { class: "small", title: "Type or paste the folder's address instead", onclick: () => { typedRow.hidden = false; typed.focus(); } }, "Type it instead")),
    typedRow, out), h("button", { onclick: back }, "Go back"));
}

// ---------- a project's Overview: its repository ----------
export function repoCard(path) {
  const box = h("div");
  draw(box, path);
  return box;
}

async function draw(box, path) {
  let v;
  try { v = (await get(`/api/repos/project?${q({ path })}`)).repo; } catch { return; }
  if (!v || !v.github) return;
  const out = h("div", { "aria-live": "polite" });
  const pr = v.pull_request;
  const line = pr && pr.url ? "Your changes are a pull request on GitHub." : v.ahead ? "Changes are ready on their own branch, not sent yet." : "Changes stay on their own branch until you send them.";
  const send = h("button", { class: v.ahead ? "primary" : "", disabled: !v.can_send, title: "Puts the harness's branch on GitHub and opens a pull request for you to look at. Your main branch isn't touched.",
    onclick: (ev) => sendIt(ev.currentTarget, path, out, () => draw(box, path)) }, "Send to GitHub");
  const latest = h("button", { disabled: !v.can_update, title: t("Fetches GitHub's newest {v1} and brings it into the work here (never a rebase)", { v1: v.base || "main" }),
    onclick: (ev) => latestIt(ev.currentTarget, path, out, () => draw(box, path)) }, "Get the latest from GitHub");
  fill(box, card("On GitHub", h("p", {}, line),
    pr && pr.url ? h("p", {}, h("a", { href: pr.url, target: "_blank", rel: "noopener", title: "Opens the pull request on GitHub" }, t("Pull request #{number}", { number: pr.number }))) : null,
    h("div", { class: "row" }, send, latest), out,
    h("details", {}, h("summary", { class: "small muted" }, "More"),
      h("p", { class: "small" }, v.address), h("p", { class: "small muted" }, t("Branch {v1} · from {v2}", { v1: v.branch || "not made yet", v2: v.base || "?" }), v.ahead ? t(" · {v1} not on {base}", { v1: plural(v.ahead, "change"), base: v.base }) : ""))));
}

async function sendIt(btn, path, out, after) {
  btn.disabled = true;
  try {
    let r = await post("/api/repos/project", { path, action: "send" });
    if (r.confirm) {
      const yes = await dialog({ title: r.confirm, text: r.detail, yes: r.yes || "Send them", no: r.no || "Not now" });
      if (!yes) return;
      r = await post("/api/repos/project", { path, action: "send", confirmed: true });
    }
    const j = r.job ? await follow(r.job) : { status: "done", result: r };
    if (j.status !== "done") { fill(out, h("p", { class: "bad small" }, j.error || "It didn't send.")); return; }
    toast(j.result.reply || "Sent");
    await after();
  } catch (e) { fill(out, h("p", { class: "bad small" }, e.message)); }
  finally { if (btn.isConnected) btn.disabled = false; }
}

async function latestIt(btn, path, out, after) {
  btn.disabled = true;
  try {
    const r = await post("/api/repos/project", { path, action: "latest" });
    const j = await follow(r.job);
    if (j.status !== "done") { fill(out, h("p", { class: "bad small" }, j.error || "It didn't work.")); return; }
    const res = j.result || {};
    if (res.ok) { toast(res.reply); await after(); return; }
    fill(out, h("article", { class: "ask" },
      h("div", { class: "ask-head" }, h("span", { class: "chip warn" }, "Clash")),
      h("h3", { class: "ask-q" }, res.title || "Nothing was brought in"),
      h("p", { class: "ask-detail" }, res.reply),
      res.conflict ? h("details", {}, h("summary", { class: "small muted" }, "More"), h("p", { class: "small" }, res.conflict.join(", "))) : null,
      res.conflict ? h("div", { class: "ask-opts" },
        h("button", { class: "ask-opt rec", type: "button", title: "A new goal for the builders: bring it in and sort the clash. It costs a little, like any task.",
          onclick: async (ev) => { ev.currentTarget.disabled = true; try { await post("/api/repos/project", { path, action: "sort_clash", files: res.conflict }); toast("The builders are on it"); fill(out); } catch (e) { toast(e.message, true); } } },
          h("b", {}, h("kbd", {}, 1), "Ask the builders to sort it"), h("span", {}, "They bring it in and fix the clash, then you look.")),
        h("button", { class: "ask-opt", type: "button", onclick: () => fill(out) }, h("b", {}, h("kbd", {}, 2), "Not now"), h("span", {}, "Nothing changes."))) : null));
  } catch (e) { fill(out, h("p", { class: "bad small" }, e.message)); }
  finally { if (btn.isConnected) btn.disabled = false; }
}

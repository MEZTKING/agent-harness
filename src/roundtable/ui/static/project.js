// A project's page: its name, state and the one button that moves it on, then Overview, Plan, Watch, App, Journal
// and Settings. Works for projects on this computer, projects another computer builds (through the hub) and hub
// projects that keep only a journal.
import { h, fill, get, post, S, onHall, every, patch, refreshHall, seatOf, projectHref, projectName, money, ago, plural, page, tabs, card, empty,
  taskPill, jobName, modelName, act, toast, dialog, prose, picture, q, dot, features } from "./core.js";
import { needCard, runButtons } from "./needs.js";
import { hubCommand } from "./asks.js";
import { whereWords, builtBy, loadMachines } from "./machines.js";
import { planTab } from "./plan.js";
import { watchTab, appTab } from "./watch.js";
import { journalTab, notesPage } from "./journal.js";
import { filesTab } from "./files.js";
import { composer } from "./compose.js";
import { historyCard } from "./rewind.js";
import { terminalTab } from "./terminal.js";
import { poundsTag } from "./pounds.js";
import { doneLine } from "./donelist.js";
import { stagesStrip } from "./stages.js";
import { tandemFor, tandemRow } from "./tandem.js";
import { seenList } from "./usage.js";
import { boardTab } from "./board.js";
import { worktreesPanel } from "./worktrees.js";
import { chatIdOf, chatView } from "./chat.js";
import { projectPermsBox, fullPermBadge } from "./perms.js";
import { ciChip } from "./ci.js";
import { soundsCard } from "./sounds.js";
import { assetsCard } from "./assets.js";
import { listeningLine } from "./hubseat.js";
import { t as wt } from "./words.js";
import { cacheLine } from "./cache.js";
import { repoCard } from "./repos.js";
import { moveCard, movedHereCard } from "./move.js";

const TABS = [["overview", "Overview", "What waits for you, the tasks, the money and the planner"],
  ["plan", "Plan", "The plan: what it will build, its choices and its tasks"],
  ["board", "Board", "Every task as a card: move one by hand"],
  ["watch", "Watch", "Every step the models take, as it happens"],
  ["app", "App", "The app itself, running, and pictures after each task"],
  ["files", "Files", "The project's folder: open any file, and every command its tasks ran"],
  ["journal", "Journal", "Notes, to-dos, plans and decisions about this project"],
  ["terminal", "Command line", "Type commands in this project's folder"],
  ["settings", "Settings", "How the harness works on this project"]];

export async function viewProject(id, tab = "overview") {
  await refreshHall();
  if (S.rt.notes && S.rt.notes.id === id) return notesPage(S.rt.notes);
  let seat = seatOf(id);
  if (!seat) return waitingFor(id);
  await loadMachines();
  FEAT = await features();
  const local = !!seat.path;
  const hubAgent = (S.ov.agents || []).some((a) => a.id === seat.id);
  const shown = TABS.filter(([k]) => k === "overview" || (k === "plan" && (local || seat.hub_name)) || (k === "watch" && (local || seat.hub_name))
    || (k === "app" && (local || seat.hub_name)) || (k === "files" && (local || seat.hub_name)) || (k === "journal" && (hubAgent || seat.brief)) || (k === "settings" && local) || (k === "board" && local)
    || (k === "terminal" && local && FEAT.has("/api/terminal/open")));
  if (!shown.some(([k]) => k === tab)) tab = "overview";
  const head = h("header", { class: "project-head" });
  const drawHead = (s) => patch(head, JSON.stringify([s.state, s.status, s.actions, s.goal, s.where, s.waiting_for_you, s.spent_usd, s.progress, s.building_on]), () => {
    const goal = s.goal || s.description;
    return [
      h("a", { class: "back", href: "#/projects" }, "← Projects"),
      h("div", { class: "ph-top" },
        s.shot ? picture(s.shot.url, `${s.name}: the newest picture`, "ph-shot") : null,
        h("div", { class: "grow" },
          h("h1", {}, dot(s.id), s.name, s.path ? ciChip(s.path) : null),
          h("p", { class: "ph-state" }, h("span", { class: "state " + s.status }, h("i", { class: "sdot" }), builtBy(s) || s.state || "No news yet"),
            builtBy(s) ? null : h("span", { class: "muted" }, " · ", whereWords(s)), s.spent_usd ? h("span", { class: "muted", title: "Spent on this project so far" }, " · ", money(s.spent_usd), " spent") : null),
          goal ? h("p", { class: "ph-goal" }, goal) : null),
        h("div", { class: "ph-acts" }, moveOn(s)))];
  });
  drawHead(seat);
  const body = h("div", { class: "project-body" });
  const root = h("div", { class: "page project" }, head,
    tabs(shown.map(([k, label, tip]) => [k, label, tip, k === "watch" && seat.status === "running" ? h("i", { class: "pulse-dot", title: "Working now" }) : null]), tab, (k) => projectHref(seat.id, k === "overview" ? "" : k)),
    body);
  onHall(root, (rt) => { const s = rt.seats.find((x) => x.id === id); if (s) { seat = s; drawHead(s); } });
  const views = { overview: overview, plan: planTab, watch: watchTab, app: appTab, files: filesTab, journal: journalTab, settings: settingsTab, terminal: terminalTab, board: boardTab };
  fill(body, await views[tab](seat, () => seatOf(id) || seat));
  return root;
}

async function waitingFor(id) {
  const box = page(projectName(id), null, h("a", { class: "back", href: "#/projects" }, "← Projects"),
    card("Getting it ready", h("p", {}, "This project isn't at the table yet. A new project appears within a few seconds while the planner starts."),
      h("div", { class: "row" }, h("a", { class: "btn", href: "#/projects" }, "Back to Projects"))));
  every(box, async () => { await refreshHall(); if (seatOf(id)) { window.dispatchEvent(new HashChangeEvent("hashchange")); return false; } }, 2500);
  return box;
}

// the one button (or two) that moves the project on
let FEAT = new Set();
function moveOn(s) {
  if (s.path) {
    const out = runButtons({ path: s.path, actions: s.actions || [], task: s.failed_task }, () => refreshHall());
    if ((s.actions || []).includes("resume")) out.push(h("button", { title: "Builds just the next task, then stops so you can look",
      onclick: (ev) => act(ev.currentTarget, () => post("/api/project", { path: s.path, action: "run", max_tasks: 1 }), "Building the next task", () => refreshHall()) }, "Just the next task"));
    if (s.status === "running") out.push(h("a", { class: "btn primary", href: projectHref(s.id, "watch") }, h("i", { class: "pulse-dot" }), "Watch it work"));
    if (["done", "idle"].includes(s.status) && !(s.actions || []).length) out.push(h("button", { class: s.status === "done" ? "primary" : "", title: "Give it a new goal: the planner adds tasks for it, then builds them",
      onclick: async (ev) => {
        const box = composer({ key: `goal:${s.path}`, project: s.path, rows: 4, label: "What it should do next",
          placeholder: "e.g. add a page with the opening hours. Add a sketch or a file if it helps." });
        const yes = await dialog({ title: "Add to this project", text: "What should it do next? The planner adds tasks for it, then builds them.", yes: "Add and build", body: box, wide: true });
        const goal = box.composer.text().trim();
        if (yes && goal) act(ev.currentTarget, async () => { await box.composer.saveNow(); return post("/api/attach/send", { key: box.composer.key, path: s.path, as: "goal", text: goal }); },
          "Added: the planner is on it", () => { location.hash = projectHref(s.id, "watch"); });
      } }, "Add to it"));
    return out;
  }
  if (s.hub_name && FEAT.has("/api/hub/carry_on") && s.status === "idle" && !/^planned$/i.test(s.state || "")) return [
    h("button", { class: "primary", title: "Picks up where it stopped, on the machine that has its files", onclick: (ev) => act(ev.currentTarget, () => post("/api/hub/carry_on", { name: s.hub_name }), (r) => r.reply, () => refreshHall()) }, "Carry on")];
  if (s.hub_name && s.status === "waiting") return [
    h("button", { class: "primary", title: "Sends your approval to the computer that builds it; it starts there", onclick: (ev) => act(ev.currentTarget, () => hubCommand(s, "approve")) }, "Approve and start"),
    h("a", { class: "btn", href: projectHref(s.id, "plan") }, "Read the plan")];
  return [];
}

// ---------- Overview ----------
async function overview(seat, now) {
  const waits = h("div", { class: "stack" }), tasksBox = h("div"), money_ = h("div"), chat = h("div"), report = h("div"), brief = h("div");
  const history = h("div");  // what each task changed, Undo and Try another way (rewind.js)
  const doneBox = h("div"), stagesBox = h("div");  // the done list's one line, the stages' strip
  const fullBox = h("div");  // "Allow everything" on this project and what ran without asking (perms.js)
  const grid = h("div", { class: "overview" },
    h("div", { class: "ov-main" }, seat.path ? movedHereCard(seat) : moveCard(seat), waits, seat.path ? cacheLine({ path: seat.path }) : null, chat, doneBox, stagesBox, tasksBox, history, report, brief),
    h("div", { class: "ov-side" }, money_, seat.path ? repoCard(seat.path) : null, seat.path ? fullBox : null, seat.path ? soundsCard(seat.path) : null, seat.path ? assetsCard(seat.path) : null));
  if (seat.path) fullPermBadge(seat.path).then((el) => fill(fullBox, el)).catch(() => {});  // "Allow everything" (1.6.1)
  // the project's chat (chat.js), its id by the one rule everywhere: chatstore.chat_id of its hub name
  const chatOf = () => chatView(seat.chat || chatIdOf(seat.hub_name || seat.id), { project: seat.path || "", name: seat.name });
  if (!seat.path) {  // another computer's project, or a hub project: what the hub knows
    const items = (S.rt.needs_you || []).filter((n) => n.project === seat.id);
    const { gather } = await import("./needs.js");
    const its = (await gather({ ...S.rt, needs_you: items }, true)).filter((i) => i.project === seat.id);
    fill(waits, its.length ? [h("h2", { class: "section-title" }, "Waiting for you"), its.map((i) => needCard(i, () => refreshHall(), { showProject: false }))] : null);
    fill(brief, briefCard(seat));
    fill(chat, chatOf());
    const heard = listeningLine(seat);  // whether the computer that builds it is listening (hubseat.js)
    const away = seat.away ? h("p", { class: "plan-away", title: "Your answers wait in the hub until that computer is on" }, seat.away) : null;  // 1.6.1
    fill(money_, seat.spent_usd || seat.detail || heard || away ? card("Where it stands", away, seat.detail ? h("p", {}, seat.detail) : null, heard, seat.spent_usd ? h("p", {}, wt("{v1} spent so far", { v1: money(seat.spent_usd) })) : null) : null);
    return grid;
  }
  const path = seat.path, qp = q({ path });
  let lastSig = "";
  every(grid, async () => {
    const s = now();
    const [d, asks, plan, tq] = await Promise.all([get(`/api/project?${qp}`), get(`/api/asks?${qp}`).catch(() => ({ asks: [] })), get(`/api/plan?${qp}`).catch(() => null), tandemFor(path)]);
    const sig = JSON.stringify([d.meta.status, d.meta.spent_usd, d.tasks.map((t) => [t.status, t.attempts.length]), (asks.asks || []).map((a) => a.stamp), d.summary.length]);
    if (sig === lastSig) return;
    lastSig = sig;
    const items = (asks.asks || []).map((a) => ({ project: seat.id, rank: a.kind === "money" || a.kind === "failed" ? 1 : 0, kind: "local-ask", ask: a, busy: a.busy }));
    items.sort((a, b) => a.rank - b.rank);
    patch(waits, JSON.stringify(items.map((i) => [i.ask.id, i.ask.stamp, i.busy])), () => items.length ? [h("h2", { class: "section-title" }, "Waiting for you"),
      items.map((i) => needCard(i, () => { lastSig = ""; }, { showProject: false }))] : null);
    fill(tasksBox, tasksCard(seat, d, tq));
    doneLine(path).then((el) => fill(doneBox, el)).catch(() => {});  // "Done when: 5 of 7 ✓" (donelist.js)
    fill(stagesBox, stagesStrip(seat));  // nothing shows for a plan without stages (stages.js)
    fill(money_, moneyCard(d, plan));
    if (FEAT.has("/api/rewind") && d.tasks.some((t) => t.status === "done")) {
      try { fill(history, await historyCard(seat)); } catch { /* the history is a help: the rest still shows */ }
    }
    fill(report, d.summary ? card("The final report", prose(d.summary)) : null);
    if (!chat.firstChild) fill(chat, chatOf());
  }, () => (now().status === "running" ? 3000 : 15000));
  const lanes = await worktreesPanel(seat).catch(() => null);  // what each worktree lane is doing (worktrees.js)
  if (lanes) grid.querySelector(".ov-main").append(lanes);
  return grid;
}

function tasksCard(seat, d, tq = null) {
  const tasks = d.tasks;
  if (!tasks.length) return card("Tasks", h("p", { class: "muted" }, d.meta.status === "planning" ? "The planner is making the plan: the tasks appear here when it's done." : "No tasks yet: the planner makes them first."));
  const done = tasks.filter((t) => t.status === "done").length;
  const post_ = (body, ok) => (ev) => act(ev.currentTarget, () => post("/api/project", { path: seat.path, ...body }), ok, () => refreshHall());
  const busy = seat.status === "running";
  return card(h("div", { class: "card-head" }, h("h2", {}, "Tasks"), h("span", { class: "muted" }, wt("{done} of {length} done", { done, length: tasks.length })),
    h("a", { class: "spacer-left", href: projectHref(seat.id, "watch") }, "Watch the steps")),
  h("ol", { class: "tasks" }, tasks.map((t) => {
    const last = t.attempts[t.attempts.length - 1];
    const model = last ? last.model : "";
    const why = t.status === "failed" && last ? last.review || last.error || "" : "";
    return h("li", { class: "task " + t.status },
      h("div", { class: "task-top" }, h("b", {}, t.title), taskPill(t.status)),
      h("div", { class: "task-meta" }, jobName(t.role), model ? [" · ", h("span", { title: modelName(model) }, modelName(model, true))] : null,
        t.attempts.length > 1 ? wt(" · {length} tries", { length: t.attempts.length }) : "", t.depends_on.length ? h("span", { title: "It waits for these tasks to finish first" }, wt(" · after {v1}", { v1: t.depends_on.map((x) => titleOf(tasks, x)).join(", ") })) : null),
      tandemRow(tq && (tq.tasks || {})[t.id]),  // "Built by … · checked by … · they disagreed" (tandem.js)
      t.summary && t.status === "done" ? h("p", { class: "task-sum" }, t.summary.slice(0, 280)) : null,
      why ? h("p", { class: "task-why" }, "Why it stopped: ", why.slice(0, 300)) : null,
      busy ? null : h("div", { class: "row task-acts" },
        t.status === "failed" ? [h("button", { class: "small primary", title: "Try this task once more", onclick: post_({ action: "retry", task: t.id }, "It will be tried again: press Carry on to start") }, "Try again"),
          h("button", { class: "small", title: "Leave this task out", onclick: post_({ action: "skip", task: t.id }, "Left out") }, "Leave it out")] : null,
        t.status === "done" ? [h("button", { class: "small", title: "Tell the harness this was good work: it learns which models do well", onclick: post_({ action: "feedback", task: t.id, rating: "good" }, "Thanks: noted as good work") }, "Good work"),
          h("button", { class: "small", title: "Tell the harness what was wrong: it learns from it", onclick: async (ev) => {
            const note = await dialog({ title: "What wasn't right?", text: wt("About “{title}”. The harness uses this to choose better models next time.", { title: t.title }), yes: "Send", input: { rows: 3, placeholder: "What was wrong?" } });
            if (note !== null) post_({ action: "feedback", task: t.id, rating: "bad", note })(ev);
          } }, "Not right"),
          h("button", { class: "small", title: "Do this task again from the start", onclick: post_({ action: "retry", task: t.id }, "It will be done again: press Carry on to start") }, "Do it again")] : null));
  })));
}
const titleOf = (tasks, id) => (tasks.find((t) => t.id === id) || {}).title || id;

function moneyCard(d, plan) {
  const spent = d.meta.spent_usd || 0;
  const est = plan && plan.doc && plan.doc.estimate ? plan.doc.estimate.cost_usd || 0 : 0;
  const unpriced = d.meta.unpriced_calls || 0;
  const pct = est ? Math.min(100, (100 * spent) / est) : 0;
  return card("Money", h("p", { class: "big" }, money(spent), spent > 0 ? poundsTag(spent) : null, h("span", { class: "muted" }, est ? wt(" of about {v1}", { v1: money(est) }) : " spent")),
    est ? h("div", { class: "bar wide" + (spent > est * 1.2 ? " over" : ""), title: wt("{v1}% of the estimate", { v1: Math.round((100 * spent) / est) }) }, h("i", { style: `width:${pct}%` })) : null,
    spent > est * 1.2 && est ? h("p", { class: "warn small" }, "It has gone past the estimate. It stops at the project's limit and asks you before spending more.") : null,
    unpriced ? h("p", { class: "muted small", title: "Add their price in Settings → AI services so they count towards the limit" }, wt("{v1} to models with no price yet aren't counted.", { v1: plural(unpriced, "call") })) : null,
    d.metrics.length ? h("details", {}, h("summary", {}, "Who did the work"), h("table", { class: "plain-table" },
      h("tr", {}, h("th", {}, "Job and model"), h("th", { class: "num" }, "Tries"), h("th", { class: "num" }, "Approved"), h("th", { class: "num" }, "Cost")),
      d.metrics.map((m) => { const [role, model] = m.key.split(" · "); return h("tr", {}, h("td", {}, jobName(role), h("div", { class: "muted small" }, modelName(model))),
        h("td", { class: "num" }, m.attempts), h("td", { class: "num" }, m.approved), h("td", { class: "num" }, money(m.cost))); }))) : null);
}

function briefCard(seat) {
  const b = seat.brief;
  if (!b) return null;
  const s = b.last_session;
  return card("Latest news",
    s ? h("div", { class: "session-note" }, h("p", {}, h("b", {}, "Last session "), h("span", { class: "muted small" }, ago(s.created_at))), h("p", {}, s.text),
      (s.next || []).length ? [h("p", { class: "muted small" }, "Next:"), h("ul", {}, s.next.map((n) => h("li", {}, n)))] : null) : null,
    (b.recent_done || []).length ? [h("h3", { class: "label" }, "Done lately"), h("ul", {}, b.recent_done.slice(-5).reverse().map((e) => h("li", {}, e.text, h("span", { class: "muted small" }, ` · ${ago(e.created_at)}`))))] : null,
    (b.open_plans || []).length ? [h("h3", { class: "label" }, "Plans"), h("ul", {}, b.open_plans.map((e) => h("li", {}, e.text)))] : null,
    !s && !(b.recent_done || []).length && !(b.open_plans || []).length ? h("p", { class: "muted" }, "No news yet. When a session works on this project, what it did shows up here.") : null,
    h("a", { href: projectHref(seat.id, "journal") }, "The whole journal"));
}

// ---------- Settings ----------
const ABOUT = { test: "The command that checks the app after each task. A task that breaks a check that passed before is sent back.",
  env: "Settings that command needs, one a line, like NAME=value. Never keys or passwords.", setup: "A command run once before the first task, to get the app ready.",
  timeout: "How long the check or set-up may take.", branch: "Where the harness's work goes in an existing app; never its main line.",
  rules_files: "The app's own rule files, which every model follows.", rules_budget: "At most this much of those rules goes to the models.",
  providers_allowed: "Only these AI services may see this project. None ticked: any of them.",
  makers_allowed: "Only models made by these companies may see this project, whichever service they come through (for example anthropic, openai, deepseek). Empty: any.",
  checking: "How much extra checking it gets. Lean: one builder and one checker. Balanced: a second builder and checker on hard or risky tasks. Maximum: several on every task, and rival planners.",
  agent_memory: "Whether your named agents use and add to what they learned on other projects. The app's choice: yes, except for projects kept to some services or makers and your own repositories.", profile: "Which set of models builds it: Budget, Balanced or Quality.",
  limits: "Money and effort limits for this project only. Empty: the app's own.", look: "Offer looks to choose from before building.",
  show_it: "Take pictures of the app's screens after each task.", visual_review: "A model that can see looks at the pictures after each task and turns anything wrong into a fix task. Costs a few cents a task.", notes: "Anything the planner should know about this project, in your own words.",
  models_allowed: "Only the ticked models work on this project: planning, building, checking and its chat. None ticked: any of your models. A job none of them can do, such as pictures or sound, asks you first.",
  models_extra: "Exceptions, one a job, like image=skip or image=openrouter/some-image-model. The card a job without a model shows fills this in." };
const LABELS = { test: ["Check command", "How the app is checked after each task"], env: ["Settings for the check", ""], setup: ["Set-up command", ""],
  timeout: ["Time allowed for the check (seconds)", ""], branch: ["Where the work goes", ""], rules_files: ["The app's own rules", ""],
  rules_budget: ["How much of those rules the models read (characters)", ""], providers_allowed: ["Only these AI services may see it", ""], makers_allowed: ["Only models made by these companies may see it", ""],
  checking: ["Checking", ""], agent_memory: ["Agents remember across projects", ""], profile: ["Set of models", ""], limits: ["Limits", ""], look: ["Choose a look first", ""], show_it: ["Pictures after each task", ""], visual_review: ["Art checker", ""], notes: ["Notes for the planner", ""],
  models_allowed: ["Only these models", ""], models_extra: ["Exceptions for one job", ""] };
const CHOICE_WORDS = { "": "The app's choice", auto: "When it makes sense", on: "Always", off: "Never", lean: "Lean", balanced: "Balanced", maximum: "Maximum" };
const LIMIT_WORDS = { max_real_usd_per_run: "Most it may spend in one go ($)", max_cost_usd: "Most it may spend in all ($)", max_attempts_per_task: "Tries per task", max_steps_per_task: "Steps per try" };
const MODELS_GROUP = "Which AI models";
const GROUPS = [["What it costs and who builds it", ["profile", "checking", "limits"]], [MODELS_GROUP, ["models_allowed", "models_extra"]], ["Who may see it", ["providers_allowed", "makers_allowed", "agent_memory"]],
  ["What you see", ["look", "show_it", "visual_review", "notes"]],
  ["How it's checked (for an existing app)", ["test", "setup", "env", "timeout", "branch", "rules_files", "rules_budget"]]];

async function settingsTab(seat) {
  if (!S.routing) { try { S.routing = await get("/api/routing"); } catch { /* the service names fall back to their ids */ } }
  const box = h("div", { class: "stack" });
  const load = async () => {
    let st;
    try { st = await get(`/api/project/settings?${q({ project: seat.path })}`); } catch (e) { fill(box, card("Settings", h("p", {}, e.message))); return; }
    const by = Object.fromEntries(st.settings.map((x) => [x.key, x]));
    const inputs = {};
    const field = (it) => {
      const [label] = LABELS[it.key] || [it.key];
      let el;
      if (it.type === "choice") {
        el = h("select", { title: ABOUT[it.key] || it.description }, it.choices.map((c) => h("option", { value: c, selected: c === (it.value ?? "") }, it.key === "profile" ? (c ? setWord(c) : "The app's choice") : CHOICE_WORDS[c] || c)));
      } else if (it.type === "number-map") {
        el = h("div", { class: "limits" }, (it.keys || Object.keys(LIMIT_WORDS)).map((k) => h("label", { class: "field small" }, h("span", { class: "label" }, LIMIT_WORDS[k] || k),
          h("input", { type: "number", step: "any", min: "0", "data-k": k, value: (it.value || {})[k] ?? "", placeholder: "default" }))));
      } else if (it.type === "map") {
        el = h("textarea", { rows: 2, title: ABOUT[it.key] || it.description, placeholder: "NAME=value, one a line" }, Object.entries(it.value || {}).map(([k, x]) => `${k}=${x}`).join("\n"));
      } else if (it.key === "notes") el = h("textarea", { rows: 3, title: ABOUT[it.key] || it.description }, it.value || "");
      else if (it.key === "providers_allowed") {
        const on = new Set(it.value || []);
        el = h("div", { class: "to-list" }, Object.entries((S.routing || {}).providers || {}).map(([pid, p]) =>
          h("label", { class: "check" }, h("input", { type: "checkbox", value: pid, checked: on.has(pid) }), p.name)));
      } else if (it.key === "models_allowed") {
        const on = new Set((it.value || []).map((x) => String(x).toLowerCase()));
        el = h("div", { class: "to-list" }, ((st.models || {}).choices || []).map((c) =>
          h("label", { class: "check", title: c.ref }, h("input", { type: "checkbox", value: c.ref, checked: on.has(c.ref.toLowerCase()) }),
            c.label, h("span", { class: "muted small" }, wt(" · {price}", { price: priceWords(c) })))));
      } else if (it.type === "lines") el = h("input", { title: ABOUT[it.key] || it.description, value: (it.value || []).join(", "), placeholder: "separate with commas" });
      else el = h("input", { title: ABOUT[it.key] || it.description, value: it.value ?? "", type: it.type === "int" ? "number" : "text" });
      inputs[it.key] = el;
      return h("div", { class: "setting" }, h("label", { class: "label", title: ABOUT[it.key] || it.description }, label,
        it.source !== "default" ? h("span", { class: "muted small", title: it.source === "roundtable.yaml" ? "From the app's own folder: the default for everyone who builds it" : "Set for this project" }, it.source === "roundtable.yaml" ? " · from the app" : " · set here") : null),
      el, h("p", { class: "muted small" }, ABOUT[it.key] || it.description));
    };
    const value = (it) => {
      const el = inputs[it.key];
      if (it.type === "number-map") { const out = {}; el.querySelectorAll("input").forEach((i) => { if (i.value !== "") out[i.dataset.k] = Number(i.value); }); return out; }
      if (it.type === "map") return el.value.replace(/\n/g, ",");
      if (it.key === "providers_allowed" || it.key === "models_allowed") return [...el.querySelectorAll("input:checked")].map((i) => i.value).join(", ");
      return el.value;
    };
    const shown = (it) => it.type === "number-map" ? Object.fromEntries(Object.entries(it.value || {})) : it.type === "map" ? Object.entries(it.value || {}).map(([k, x]) => `${k}=${x}`).join(",")
      : it.type === "lines" ? (it.value || []).join(", ") : String(it.value ?? "");
    const save = async (ev) => {
      const changes = {};
      for (const it of st.settings) {
        if (!inputs[it.key]) continue;
        const v = value(it);
        if (JSON.stringify(v) !== JSON.stringify(shown(it))) changes[it.key] = it.type === "number-map" && !Object.keys(v).length ? null : v;
      }
      if (!Object.keys(changes).length) return toast("Nothing changed");
      await act(ev.currentTarget, () => post("/api/project/settings", { project: seat.path, changes }), "Saved", load);
    };
    const never = ((S.rt.autopilot || {}).never || []).includes(seat.id);
    const perms = await projectPermsBox(seat.path).catch(() => null);  // this project's own choices (perms.js)
    fill(box, (st.warnings || []).concat(st.errors || []).map((w) => h("p", { class: "warn" }, w)),
      GROUPS.map(([title, keys], i) => {
        const fields = keys.filter((k) => by[k]).map((k) => field(by[k]));
        if (title === "Who may see it") fields.push(seenList(seat.path));  // which makers have had this project (usage.js)
        if (title === MODELS_GROUP) return card(title, modelsFirst(st.models || {}, seat.path, load), h("details", {}, h("summary", {}, "More"), fields));
        const c = card(title, fields);
        return i === GROUPS.length - 1 ? h("details", { class: "card fold" }, h("summary", {}, title), fields) : c;
      }),
      perms ? card("What each job may do", perms) : null,
      card("Autopilot", h("label", { class: "check", title: "When on, every question on this project waits for you, even while autopilot is on" },
        h("input", { type: "checkbox", checked: never, onchange: (ev) => act(null, () => post("/api/autopilot", { action: "never", project: seat.id, never: ev.target.checked }),
          ev.target.checked ? "Autopilot leaves this project to you" : "Autopilot may answer here again", () => refreshHall()) }),
        "Never on autopilot: every question here waits for me")),
      h("div", { class: "row sticky-save" }, h("button", { class: "primary", onclick: save }, "Save"), h("span", { class: "muted small" }, "Leave a box empty to use the app's choice.")));
  };
  await load();
  return box;
}
// "Which AI models": where it stands in one sentence, then "Only this model for the whole project" in one tap
const priceWords = (c) => c.input_per_m == null || c.output_per_m == null ? wt("price not known yet")
  : wt("{in} to read, {out} to write a million tokens", { in: money(c.input_per_m), out: money(c.output_per_m) });
function modelsFirst(m, path, reload) {
  const chat = (m.choices || []).filter((c) => c.kind === "chat");
  const pick = h("select", { title: "The one model that does every job on this project" },
    chat.map((c) => h("option", { value: c.ref, selected: (m.chosen || []).length === 1 && m.chosen[0].toLowerCase() === c.ref.toLowerCase() }, wt("{label} · {price}", { label: c.label, price: priceWords(c) }))));
  const save = (btn, changes, said) => act(btn, () => post("/api/project/settings", { project: path, changes }), said, reload);
  return [h("p", {}, m.words || ""),
    chat.length ? h("div", { class: "row" }, pick,
      h("button", { title: "Every job on this project uses only this model. Pictures and sound ask you first.", onclick: (ev) => save(ev.currentTarget, { models_allowed: pick.value }, "Only that model works on it now") }, "Use only this model"),
      (m.chosen || []).length ? h("button", { title: "Let any of your models work on this project again", onclick: (ev) => save(ev.currentTarget, { models_allowed: null, models_extra: null }, "Any model may work on it again") }, "Any model") : null) : null];
}
const setWord = (s) => ({ budget: "Budget", balanced: "Balanced", quality: "Quality" }[s] || s);

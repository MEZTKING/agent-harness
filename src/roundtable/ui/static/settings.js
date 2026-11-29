// Settings: keys (by maker, with Test), AI services, the recommended setup, the hub, backups, plugins, your phone,
// updates, the look and an Advanced part. And the first-run set-up. Everything is done here: nothing to type
// elsewhere, no file to edit.
import { BRAND, h, fill, get, post, S, act, card, page, ago, empty, seg, toast, dialog, fileSize, plural, jobName, modelName, every, has } from "./core.js";
import { notifySettings } from "./notify.js";
import { tidyCard } from "./tidy.js";
import { poundsSettings } from "./pounds.js";
import { usageCard } from "./usage.js";
import { walletCard } from "./wallet.js";
import { houseStyleBox } from "./housestyle.js";
import { buildersCard } from "./builders.js";
import { permsDefaultBox } from "./perms.js";
import { makeCard, installJob } from "./market.js";
import { dataMoveCard } from "./datamove.js";
import { languageCard } from "./language.js";
import { soundServiceCard } from "./sounds.js";
import { assetSettingsCard } from "./assets.js";
import { countsCard } from "./counts.js";
import { tracesCard } from "./traces.js";
import { webPhoneCard } from "./webphonecard.js";
import { proofRunCard } from "./proofrun.js";
import { backupsBrowse } from "./todo.js";
import { t as wt } from "./words.js";

const SECTIONS = [["keys", "Keys", "The keys that let the harness use each AI maker"], ["services", "AI services", "Which AI services the harness can use, and adding more"],
  ["recommended", "Recommended setup", "Who plans, codes and checks, in one click"], ["spending", "Spending", "How much may be spent, on every machine"], ["writing", "How agents write", "The house style: how the agents write for you"],
  ["builders", "Builders", "What the builders may do without asking you, and how they work"], ["hub", "Hub", "Where your projects, journal and chats are kept and shared"],
  ["phone", "Your phone", "Use the harness from your phone"], ["backups", "Backups", "Copies of your settings and plans"],
  ["notifications", "Notifications", "Which news pops up on this computer"], ["plugins", "Plugins", "Extra abilities for the harness"], ["updates", "Updates", `The newest ${BRAND.name}`], ["look", "Look", "Eclipse, Pitch (true black) or Ash (light)"], ["language", "Language", "The language the app is written in"],
  ["advanced", "Advanced", "Folders, set-up and the settings files"]];

export async function viewSettings(section = "keys") {
  if (!SECTIONS.some(([k]) => k === section)) section = "keys";
  const st = S.setup = await get("/api/setup");
  const nav = h("nav", { class: "side-nav", "aria-label": "Settings" }, SECTIONS.map(([k, t, tip]) =>
    h("a", { href: `#/settings/${k}`, class: k === section ? "on" : "", "aria-current": k === section ? "page" : null, title: tip }, t)),
    h("a", { href: "#/automations", title: "Work that starts by itself: schedules, GitHub issues, failed checks" }, "Automations"));
  const views = { spending: spendingPart, keys: keysPart, services: servicesPart, recommended: recommendedPart, writing: writingPart, builders: buildersPart, hub: hubPart, phone: phonePart, backups: backupsPart,
    notifications: notifySettings, plugins: pluginsPart, updates: updatesPart, look: lookPart, language: () => [languageCard()], advanced: advancedPart };
  const body = await views[section](st);
  return page("Settings", `${BRAND.name} ${st.version}`, h("div", { class: "settings" }, nav, h("div", { class: "settings-body" }, body)));
}

// ---------- keys ----------
async function keysPart(st) {
  let presets = {};
  if (S.ov.harness) { try { presets = (await get("/api/providers")).presets || {}; } catch { presets = {}; } }
  const docsFor = (name) => (Object.values(presets).find((p) => p.api_key_env === name) || {}).docs;
  const result = {};
  const rows = st.keys.map((k) => {
    const input = h("input", { type: "password", class: "grow", autocomplete: "off", disabled: !st.desktop, "aria-label": wt("{label} key", { label: k.label }),
      oninput: (ev) => ev.target.parentNode.querySelector(".save-key")?.classList.toggle("primary", !!ev.target.value.trim()),
      placeholder: k.set ? "Saved. Paste a new key to replace it" : wt("Paste your {label} key", { label: k.label }) });
    const out = h("p", { class: "key-result small", "aria-live": "polite" });
    const pill = k.set ? h("span", { class: "pill good" }, "saved") : h("span", { class: "pill" }, "no key yet");
    result[k.name] = out;
    const test = async (btn) => {
      const pid = (k.providers || [])[0];
      if (!pid) { out.textContent = "Nothing uses this key yet, so there's nothing to test."; return; }
      out.textContent = "Testing…"; out.className = "key-result small";
      await act(btn, () => post("/api/providers", { action: "test", id: pid }), null, (r) => {
        out.className = "key-result small " + (r.ok ? "good" : "bad");
        out.textContent = r.ok ? (r.message || "It works.") : (r.missing_key ? "There's no key yet: paste it above and press Save." : `It didn't work: ${r.error || r.message}. Check the key was copied whole, then Save it again.`);
      });
    };
    const docs = docsFor(k.name);
    return h("div", { class: "key-row", id: `key-${k.name}` },
      h("div", { class: "key-name" }, h("b", {}, k.label), pill),
      h("div", { class: "row" }, input,
        st.desktop ? h("button", { class: "small save-key", onclick: (ev) => {
          if (!input.value.trim()) return toast("Paste the key first.", true);
          act(ev.currentTarget, () => post("/api/setup/keys", { keys: { [k.name]: input.value.trim() } }), wt("{label} key saved", { label: k.label }), async (r) => { S.setup = r; input.value = ""; pill.className = "pill good"; pill.textContent = "saved"; await test(null); });
        } }, "Save") : null,
        h("button", { class: "small", title: "Checks the key works, with a tiny request", onclick: (ev) => test(ev.currentTarget) }, "Test"),
        k.set && st.desktop ? h("button", { class: "small danger", onclick: async (ev) => {
          if (await dialog({ title: wt("Remove the {label} key?", { label: k.label }), text: "Models from this maker stop working until you add a key again.", yes: "Remove", danger: true }))
            act(ev.currentTarget, () => post("/api/setup/keys", { keys: { [k.name]: "" } }), "Key removed", () => location.reload());
        } }, "Remove") : null,
        !k.set && docs ? h("a", { class: "btn small", href: docs, target: "_blank", rel: "noopener", title: "Opens the maker's page where you make a key; copy it and paste it here" }, "Get a key") : null),
      out);
  });
  return [card("Keys", h("p", { class: "muted small" }, "Only the makers you use need a key. ",
    st.desktop ? (st.secure_keys ? "Keys are kept in Windows' own safe store, never in a plain file." : "Keys are kept in a private file in the harness's folder.")
      : "This copy reads keys from the computer's own settings; the desktop app can save them here."), rows),
  card("Not sure which keys?", h("p", {}, "A DeepSeek key alone is enough to start: every job falls back to it. For the full recommended setup add Openference and OpenRouter too, and Claude for the coder."),
    h("a", { class: "btn", href: "#/settings/recommended" }, "See the recommended setup"))];
}

// ---------- AI services ----------
async function servicesPart(st) {
  if (!S.ov.harness) return needsSetup();
  const data = await get("/api/providers");
  const out = h("div", { class: "small", "aria-live": "polite" });
  const say = (pid, r) => fill(out, h("p", { class: r.ok ? "good" : "bad" }, r.ok ? (r.message || `${pid}: it works`) : r.missing_key ? "There's no key yet: add it under Keys." : wt("It didn't work: {error}", { error: r.error })));
  const rows = data.providers.map((p) => h("div", { class: "svc-row" },
    h("div", { class: "grow" }, h("b", {}, (p.name || p.id).split(" (")[0]), h("small", { class: "muted" }, p.source === "custom.yaml" ? " · added by you" : " · built in")),
    !p.needs_key ? h("span", { class: "pill" }, "no key needed") : p.key_set ? h("span", { class: "pill good" }, "key saved") : h("a", { class: "pill warn", href: "#/settings/keys", title: "Add its key under Keys" }, "no key yet"),
    h("button", { class: "small", title: "Checks it answers", onclick: (ev) => { fill(out, "Testing…"); act(ev.currentTarget, () => post("/api/providers", { action: "test", id: p.id }), null, (r) => say(p.id, r)); } }, "Test"),
    h("button", { class: "small", title: "Lists the models it has (they can then be chosen in Models)", onclick: (ev) => act(ev.currentTarget, () => post("/api/providers", { action: "models", id: p.id }), null,
      (r) => fill(out, h("details", { open: true }, h("summary", {}, wt("{v1} at {v2}", { v1: plural(r.models.length, "model"), v2: (p.name || p.id).split(" (")[0] })), h("ul", { class: "plain cols" }, r.models.slice(0, 300).map((m) => h("li", {}, modelName(`${p.id}/${m}`, true))))))) }, "Its models"),
    p.source === "custom.yaml" ? h("button", { class: "small danger", onclick: async (ev) => {
      if (await dialog({ title: wt("Remove {v1}?", { v1: p.name || p.id }), text: "Jobs that use its models fall back to their backups.", yes: "Remove", danger: true }))
        act(ev.currentTarget, () => post("/api/providers", { action: "remove", id: p.id }), "Removed", () => location.reload());
    } }, "Remove") : null));
  const ids = Object.keys(data.presets);
  const preset = h("select", { "aria-label": "Service" }, ids.map((id) => h("option", { value: id, selected: id === "openrouter" }, data.presets[id].name)));
  const name = h("input", { placeholder: "Its name here (optional)", "aria-label": "Name", title: "A short name of your own, if you add the same service twice" });
  const url = h("input", { class: "grow", placeholder: "Its web address (only for your own service)", "aria-label": "Web address" });
  const key = h("input", { type: "password", class: "grow", autocomplete: "off", placeholder: "Its key", "aria-label": "Key", disabled: !data.desktop });
  const hdr = h("input", { placeholder: "Key header, e.g. api-key", "aria-label": "Key header" });
  const qry = h("input", { class: "grow", placeholder: "Extra settings, e.g. api-version=2025-01-01", "aria-label": "Extra settings" });
  const docs = h("a", { class: "btn small", target: "_blank", rel: "noopener", title: "Opens the service's page where you make a key" }, "Get a key");
  const sync = () => { const p = data.presets[preset.value]; url.value = p.base_url || ""; url.hidden = !p.custom; docs.href = p.docs || "#"; docs.hidden = !p.docs; key.disabled = !data.desktop || (!p.api_key_env && !p.custom); key.hidden = !p.api_key_env && !p.custom; docs.textContent = key.hidden ? "How it works" : "Get a key"; };
  preset.addEventListener("change", sync); sync();
  const add = h("button", { class: "primary", onclick: (ev) => {
    const query = {};
    qry.value.split(/[,&]/).map((x) => x.trim()).filter(Boolean).forEach((kv) => { const [k, ...v] = kv.split("="); query[k.trim()] = v.join("=").trim(); });
    act(ev.currentTarget, () => post("/api/providers", { action: "add", preset: preset.value, id: name.value, base_url: url.value, key: key.value, auth_header: hdr.value, query }),
      (r) => wt("Added {v1}", { v1: data.presets[preset.value].name.split(" (")[0] }), (r) => { say(r.added.id, r.test); key.value = ""; });
  } }, "Add it");
  return [card("AI services", h("p", { class: "muted small" }, "The services the harness can use. Their models can then be chosen for any job in Models."), rows, out),
    card("Add a service", h("p", { class: "muted small" }, "Pick one from the list; it's tested straight away. Anything not listed: choose the custom one (any service that works like OpenAI's)."),
      h("div", { class: "row" }, preset, docs), h("div", { class: "row" }, name, url), h("div", { class: "row" }, key),
      h("details", {}, h("summary", { class: "small" }, "For unusual services (Azure and gateways)"), h("div", { class: "row" }, hdr, qry)),
      h("div", { class: "row" }, add)),
    soundServiceCard(), assetSettingsCard()];
}

// ---------- recommended setup ----------
async function recommendedPart(st) {
  if (!S.ov.harness || !(st.config_exists || {}).harness) return needsSetup();
  const r = await get("/api/setup/recommended");
  const models = (ms) => ms.length ? h("span", { title: ms.length > 1 ? wt("If it can't answer: {v1}", { v1: ms.slice(1).map((m) => modelName(m)).join(", then ") }) : "" },
    modelName(ms[0]), ms.length > 1 ? h("span", { class: "muted small" }, ` + ${plural(ms.length - 1, "backup")}`) : null) : h("span", { class: "muted" }, "nobody");
  return card("Recommended setup", h("p", {}, r.summary),
    h("p", { class: "muted small" }, "Three sets of models, chosen per project: ", r.profiles.map((p, i) => [i ? ", " : "", h("b", { title: p.description }, p.name[0].toUpperCase() + p.name.slice(1)),
      p.name === r.default_profile ? " (used unless a project picks another)" : ""])),
    h("table", { class: "plain-table" }, h("tr", {}, h("th", {}, "Job"), h("th", {}, "Now"), h("th", {}, "With the recommended setup")),
      r.rows.map((x) => h("tr", {}, h("td", {}, jobName(x.role)), h("td", { class: "small" }, models(x.before)), h("td", { class: "small" }, x.same ? h("span", { class: "muted" }, "the same") : models(x.after))))),
    h("div", { class: "row" },
      h("button", { class: r.in_use ? "" : "primary", disabled: r.in_use, title: "Your hub, limits, plugins and keys stay as they are; the old settings are kept so you can go back", onclick: async (ev) => {
        if (await dialog({ title: "Use the recommended setup?", text: "Who does each job changes to the table above. Your old settings are kept as a copy, so you can go back.", yes: "Use it" }))
          act(ev.currentTarget, () => post("/api/setup/recommended", {}), "Done: you're using the recommended setup", () => location.reload());
      } }, r.in_use ? "You're using the recommended setup" : "Use the recommended setup"),
      h("a", { class: "btn", href: "#/models" }, "Choose each job yourself")));
}

// ---------- spending (shared by every machine through the hub) ----------
const LIMITS = [["max_usd_per_day", "Most for one day, on every project", "When the day's spending reaches this, building stops until tomorrow (or until you raise it)."],
  ["max_cost_usd", "Most for one project", "A project stops at this and asks you before spending more."],
  ["max_real_usd_per_run", "Most for one go at building", "One build stops at this, even if the project could spend more."],
  ["chat_usd_per_day", "Chat, most for one day", "What the chat may spend in a day on every device together; at the limit it says so and offers to raise it for today."]];
// What each service has used against your limits comes first (usage.js), then the shared limits.
// learning's own weekly allowance (improve/wallet.py) sits with the rest of the money
async function spendingPart() { return [usageCard(), ...[await sharedSpending()].flat(), walletCard(), proofRunCard()]; }

// ---------- how agents write (the house style, harness/housestyle.py) ----------
async function writingPart() {
  const box = await houseStyleBox();
  return box ? card(null, box) : card("How agents write", h("p", { class: "muted" }, "The house style can't be read right now."));
}

async function buildersPart() {  // what jobs may do (perms.js) and how the builders work (builders.js)
  const [perms, builders] = await Promise.all([permsDefaultBox().catch(() => null), buildersCard().catch(() => null)]);
  const out = [perms ? card(null, perms) : null, builders].filter(Boolean);
  return out.length ? out : card("Builders", h("p", { class: "muted" }, "These settings can't be read right now. Restart the app, then look again."));
}

async function sharedSpending() {
  const gbp = await poundsSettings().catch(() => null);  // dollars only, or pounds beside them (pounds.js)
  if (!S.ov.hub || !(await has("/api/settings/shared"))) {
    return [card("Spending", h("p", {}, "Each project has its own limit (on its Settings tab). Connect the hub to set limits every machine shares, your phone included."),
      h("a", { class: "btn", href: "#/settings/hub" }, "Connect the hub")), gbp ? h("section", { class: "card" }, gbp) : null];
  }
  let st;
  try { st = await get("/api/settings/shared"); } catch (e) { return card("Spending", h("p", {}, e.message)); }
  const inputs = {};
  const rows = LIMITS.map(([k, label, tip]) => {
    inputs[k] = h("input", { type: "number", min: "0", step: "0.5", class: "narrow wide-num", value: st.limits[k] ?? "", placeholder: "no limit", "aria-label": label });
    return h("div", { class: "setting" }, h("label", { class: "label", title: tip }, label), h("span", { class: "row" }, h("b", {}, "$"), inputs[k]), h("p", { class: "muted small" }, tip));
  });
  return card("Spending", h("p", { class: "muted small" }, "Real money from your AI services. These limits are shared: your other computers and your phone follow them too."),
    rows,
    st.updated_at ? h("p", { class: "muted small" }, wt("Last changed {v1}{v2}.", { v1: ago(st.updated_at), v2: st.updated_by ? ` on ${st.updated_by}` : "" })) : null,
    h("div", { class: "row" }, h("button", { class: "primary", onclick: (ev) => {
      const limits = {};
      for (const [k] of LIMITS) { const v = inputs[k].value.trim(); if (v !== "" && Number(v) !== Number(st.limits[k])) limits[k] = Number(v); }
      if (!Object.keys(limits).length) return toast("Nothing changed");
      act(ev.currentTarget, () => post("/api/settings/shared", { changes: { limits } }), "Saved, for every machine", (r) => { st = r; });
    } }, "Save")), gbp);
}

// ---------- hub ----------
async function hubPart(st) {
  const mode = st.hub.mode;
  const url = h("input", { class: "grow", placeholder: "Your hub's GitHub address, e.g. https://github.com/you/agent-hub-data", "aria-label": "GitHub address" });
  return card("Your hub", h("p", {}, "The hub keeps your projects' journals and chats, and shares them with your other computers, your phone and every Claude session."),
    h("p", {}, "Now: ", mode === "git" ? h("span", { class: "pill good" }, "Shared through GitHub") : mode === "file" ? h("span", { class: "pill info" }, "On this computer only") : h("span", { class: "pill bad" }, "Not set up"),
      S.ov.agents ? h("span", { class: "muted small" }, ` · ${plural(S.ov.agents.length, "project")}`) : null),
    st.hub.error ? h("p", { class: "bad small" }, "It didn't open: ", st.hub.error) : null,
    st.desktop ? [
      st.git ? [h("p", { class: "muted small" }, "To share it, connect a private GitHub repository: the app copies it here and keeps both in step."),
        h("div", { class: "row" }, url, h("button", { class: "primary", onclick: (ev) => act(ev.currentTarget, () => post("/api/setup/hub", { mode: "github", url: url.value.trim() }), "Connecting…",
          (j) => { if (j && j.id) location.hash = `#/activity/work/${j.id}`; }) }, mode === "git" ? "Connect another" : "Connect"))]
        : h("div", {}, h("p", {}, "Sharing through GitHub needs Git on this computer. Until then everything works on this computer only."),
          h("a", { class: "btn", href: "https://git-scm.com/download/win", target: "_blank", rel: "noopener", title: wt("Opens Git's download page; install it, then open {name} again", { name: BRAND.name }) }, "Get Git for Windows")),
      mode === "git" ? h("div", { class: "row" }, h("button", { onclick: async (ev) => {
        if (await dialog({ title: "Keep the hub on this computer only?", text: "It stops sharing with your other computers and your phone. Nothing is deleted.", yes: "This computer only" }))
          act(ev.currentTarget, () => post("/api/setup/hub", { mode: "local" }), "The hub is on this computer only now", () => location.reload());
      } }, "Use this computer only")) : null,
      mode === "none" ? h("button", { onclick: (ev) => act(ev.currentTarget, () => post("/api/setup/hub", { mode: "local" }), "Hub made on this computer", () => location.reload()) }, "Start a hub on this computer") : null]
      : h("p", { class: "muted small" }, "This copy was started with its own hub settings."));
}

// ---------- your phone ----------
async function phonePart() {
  let st;
  try { st = await get("/api/phone"); } catch (e) { return card("Your phone", h("p", {}, e.message)); }
  const box = h("div");
  const call = async (btn, body, ok) => act(btn, () => post("/api/phone", body), ok, (r) => draw(r));
  function draw(s) {
    const pairing = s.pairing ? h("div", { class: "pairing" },
      h("img", { src: s.pairing.qr, alt: "The pairing code as a square picture", width: 220, height: 220 }),
      h("div", { class: "stack" }, h("p", {}, wt("In the {short} app on your phone, tap ", { short: BRAND.short }), h("b", {}, "Pair with a PC"), " and point the camera at this square."),
        h("p", {}, "Or type this code: ", h("b", { class: "code" }, s.pairing.code)),
        h("p", { class: "muted small" }, wt("It works once, for {v1} more minute{v2}.", { v1: Math.max(1, Math.ceil(s.pairing.expires_in / 60)), v2: s.pairing.expires_in > 60 ? "s" : "" })))) : null;
    fill(box,
      h("p", {}, "Now: ", s.running ? h("span", { class: "pill good" }, "On") : s.enabled ? h("span", { class: "pill bad", title: s.error || "" }, "On, but not working") : h("span", { class: "pill" }, "Off")),
      s.error ? h("p", { class: "bad small" }, s.error, " Turn it off and on again; if it still fails, restart the app.") : null,
      s.running && s.pc_main ? h("p", { class: "pc-main", title: "While this PC is on, your phone talks straight to it and every tap is done at once. GitHub keeps a copy in the background, and your phone uses it when this PC is off. Nothing is lost either way." },
        h("span", { class: "pill good" }, "Main hub"), " Your phone talks straight to this PC. ", h("span", { class: "muted small" }, s.pc_main.words || "")) : null,
      !s.enabled && s.firewall ? h("p", { class: "warn small", title: "This happens once. If you pressed Block by mistake, turn phone access off and on again, or allow it in Windows Security → Firewall." }, s.firewall) : null,
      h("p", { class: "muted small" }, "A paired phone sees every project, answers what waits, approves, tries again, and chats with the Hall and every project. Keys, settings and updates stay on this computer. The connection is private; away from home it works through Tailscale."),
      h("div", { class: "row" },
        s.running ? h("button", { class: "primary", onclick: (ev) => call(ev.currentTarget, { action: "pair" }) }, "Pair a phone")
          : h("button", { class: "primary", onclick: (ev) => call(ev.currentTarget, { action: "enable" }, "Your phone can connect now") }, "Let my phone connect"),
        s.enabled ? h("button", { onclick: async (ev) => { if (await dialog({ title: "Stop phone access?", text: "Paired phones stay paired and connect again when you turn it back on.", yes: "Turn off" })) call(ev.currentTarget, { action: "disable" }, "Phone access is off"); } }, "Turn off") : null),
      pairing,
      h("h3", {}, "Paired phones"),
      s.devices.length ? h("ul", { class: "plain devices" }, s.devices.map((d) => h("li", {}, h("b", {}, d.name), h("span", { class: "muted small" }, wt(" · paired {v1} · last seen {v2}", { v1: ago(d.paired_at), v2: ago(d.last_seen) || "not yet" })),
        h("button", { class: "small danger", onclick: async (ev) => { if (await dialog({ title: wt("Remove {name}?", { name: d.name }), text: "It will need to pair again.", yes: "Remove", danger: true })) call(ev.currentTarget, { action: "revoke", device_id: d.id }, "Phone removed"); } }, "Remove"))))
        : h("p", { class: "muted small" }, "None yet."));
  }
  draw(st);
  every(box, async () => { if (st.pairing || box.querySelector(".pairing")) { st = await get("/api/phone"); draw(st); } }, 4000);
  const machines = (await has("/api/machines")) ? (await import("./machines.js")).machinesStrip() : null;
  return [card("Your phone", box), await webPhoneCard(), machines ? card("Your computers", machines) : null];
}

// ---------- backups ----------
async function backupsPart() {
  let st;
  try { st = await get("/api/backup"); } catch (e) { return card("Backups", h("p", {}, e.message)); }
  const box = h("div", { class: "stack" });
  const save = (btn, body, ok) => act(btn, () => post("/api/backup", { action: "settings", ...body }), ok, (r) => draw(r));
  function draw(s) {
    const set = s.settings;
    const folder = h("input", { class: "grow", value: set.to === "auto" ? "" : set.to, placeholder: "A folder, e.g. your OneDrive folder or a USB stick", "aria-label": "Backup folder",
      title: "Leave empty to use Google Drive. Any folder works: OneDrive, a USB stick, another disk." });
    const phrase = h("input", { type: "password", class: "grow", autocomplete: "off", "aria-label": "Passphrase",
      placeholder: s.passphrase_remembered ? "Remembered until you close the app" : "Passphrase (optional, recommended)",
      title: "Locks the backup so only someone with the passphrase can open it. It's never saved: if you forget it, the backup can't be opened." });
    const remember = h("input", { type: "checkbox", checked: s.passphrase_remembered, onchange: async (ev) => {
      if (ev.target.checked && !phrase.value) { ev.target.checked = false; return toast("Type the passphrase first.", true); }
      act(null, () => post("/api/backup", { action: "passphrase", passphrase: phrase.value, remember: ev.target.checked }), ev.target.checked ? "Remembered until you close the app" : "Forgotten", (r) => draw(r));
    } });
    const pick = h("select", { class: "grow", "aria-label": "Which backup" }, s.backups.map((b) => h("option", { value: b.path }, `${new Date(b.at).toLocaleString()} · ${fileSize(b.size)}${b.locked ? " · locked" : ""}${b.this_pc ? "" : " · another computer"}`)));
    const last = s.last.last_at ? `${ago(s.last.last_at)}${s.last.last_size ? ` · ${fileSize(s.last.last_size)}` : ""}` : "None yet";
    const noDrive = String(s.no_drive || "").replace(/\s*\(https?:[^)]*\)/, "");
    fill(box,
      card("Backups", h("p", { class: "muted small" }, "A backup holds your settings, what the harness has learned, and every project's plan and history. It never holds your keys."),
        s.destination ? h("p", {}, "They go to: ", h("b", { title: s.destination }, s.destination.split(/[\\/]/).slice(-2).join(" › ")))
          : h("p", { class: "warn", title: noDrive }, "There's no Google Drive folder on this computer. Choose a folder below, or ",
            h("a", { href: "https://www.google.com/drive/download/", target: "_blank", rel: "noopener", title: "Opens Google's download page; install it and sign in, then come back" }, "get Google Drive"), "."),
        h("div", { class: "row" }, folder, backupsBrowse(folder), h("button", { class: "small", onclick: (ev) => save(ev.currentTarget, { to: folder.value.trim() || "auto" }, "Saved") }, "Use this folder"),
          set.to !== "auto" ? h("button", { class: "small", onclick: (ev) => save(ev.currentTarget, { to: "auto" }, "Backups go to Google Drive") }, "Use Google Drive") : null),
        h("p", {}, "Last backup: ", last, s.last.last_error ? h("span", { class: "pill warn" }, "it had a problem") : null),
        s.last.last_error ? h("p", { class: "bad small" }, String(s.last.last_error).replace(/https?:\/\/\S+/g, "").trim()) : null,
        h("div", { class: "row wrap" },
          h("label", { class: "check", title: wt("Once a day while {name} is open, never while a project is being built", { name: BRAND.name }) },
            h("input", { type: "checkbox", checked: set.daily, onchange: (ev) => save(null, { daily: ev.target.checked }, ev.target.checked ? "Daily backups on" : "Daily backups off") }), "Back up every day"),
          h("label", { class: "check", title: "Older backups from this computer are deleted; nothing else in the folder is touched" }, "Keep the newest ",
            h("input", { type: "number", min: 1, max: 100, value: set.keep, class: "narrow", "aria-label": "How many to keep", onchange: (ev) => save(null, { keep: Number(ev.target.value) }, "Saved") })),
          h("label", { class: "check", title: "Recommended: a backup holds your plans. The daily backup needs the passphrase typed once each time the app opens." },
            h("input", { type: "checkbox", checked: set.encrypt, onchange: (ev) => save(null, { encrypt: ev.target.checked }, "Saved") }), "Lock with a passphrase")),
        h("div", { class: "row" }, phrase, h("label", { class: "check small", title: "Kept in memory only, until you close the app, so the daily backup can be locked" }, remember, "Remember until I close the app")),
        h("div", { class: "row" }, h("button", { class: "primary", onclick: (ev) => {
          if (set.encrypt && !phrase.value && !s.passphrase_remembered) return toast("Type the passphrase first: backups are set to be locked.", true);
          act(ev.currentTarget, () => post("/api/backup", { action: "now", passphrase: phrase.value, remember: remember.checked }), "Backing up…", (j) => { if (j && j.id) location.hash = `#/activity/work/${j.id}`; });
        } }, "Back up now"))),
      card("Put a backup back", h("p", { class: "muted small" }, "Brings back a backup's settings, plans and history. A copy of what's here now is made first. Projects whose folders are gone are made again."),
        s.backups.length ? h("div", { class: "row" }, pick, h("button", { class: "danger", title: "Shows what it would replace and asks first", onclick: async (ev) => {
          const file = pick.value;
          try {
            const info = await post("/api/backup", { action: "inspect", file, passphrase: phrase.value });
            if (!(await dialog({ title: "Put this backup back?", text: info.lines.join("\n") + "\n\nAfterwards, add your keys again and pair your phone again.", yes: "Put it back", danger: true, wide: true }))) return;
            act(ev.currentTarget, () => post("/api/backup", { action: "restore", file, passphrase: phrase.value, confirm: true }), "Putting it back…", (j) => { location.hash = `#/activity/work/${j.id}`; });
          } catch (e) { toast(e.message, true); }
        } }, "Put it back…")) : h("p", { class: "muted" }, "No backups in that folder yet.")));
  }
  draw(st);
  return box;
}

// ---------- plugins ----------
async function pluginsPart() {
  let st;
  try { st = await get("/api/plugins"); } catch (e) { return card("Plugins", h("p", {}, e.message)); }
  const trust = "Each plugin you add runs in its own box: it may only do what it asked for. Still, only add plugins from people you trust.";
  const send = async (btn, body, ok) => {
    try {
      if (btn) btn.disabled = true;
      const r = await post("/api/plugins", body);
      if (r && r.needs_ok) {
        const perms = (r.needs_ok.permissions || []).map((p) => `• ${p.words}`).join("\n");
        if (!(await dialog({ title: wt("Add {v1}?", { v1: r.needs_ok.name || "this plugin" }), text: wt("It asks to:\n{v1}\n\n{trust}", { v1: perms || "• nothing special", trust }), yes: "Add it" }))) return;
        return send(btn, { ...body, confirmed: (r.needs_ok.permissions || []).map((p) => p.id) }, ok);
      }
      if (r && r.needs_sure) {
        if (!(await dialog({ title: wt("Trust {name}?", { name: r.needs_sure.name }), text: r.needs_sure.warning, yes: "Trust it", danger: true }))) return location.reload();
        return send(btn, { ...body, sure: true }, ok);
      }
      if (ok) toast(ok);
      location.reload();
    } catch (e) { toast(e.message, true); } finally { if (btn && btn.isConnected) btn.disabled = false; }
  };
  const rows = st.plugins.map((p) => {
    const fields = (p.settings || []).map((f) => {
      const input = f.type === "boolean" ? h("input", { type: "checkbox", checked: !!f.value }) : h("input", { class: "grow", value: f.value ?? "", placeholder: String(f.default ?? "") });
      input.dataset.key = f.key;
      return h("label", { class: "field", title: f.description }, h("span", { class: "label" }, f.description || f.key), input);
    });
    return h("article", { class: "plugin" },
      h("div", { class: "row" }, h("b", { class: "grow" }, p.name || p.id, h("span", { class: "muted small" }, p.builtin ? " · comes with the harness" : "")),
        h("label", { class: "switch", title: p.enabled ? "Switch it off" : "Switch it on" }, h("input", { type: "checkbox", checked: p.enabled, onchange: (ev) => send(null, { action: ev.target.checked ? "enable" : "disable", id: p.id }, ev.target.checked ? "Switched on" : "Switched off") }), p.enabled ? "On" : "Off")),
      h("p", { class: "small" }, p.description || ""),
      p.problem ? h("p", { class: "warn small" }, p.problem) : null,
      p.builtin ? null : h("div", { class: "row" }, h("span", { class: "muted small grow", title: p.box_words }, p.trusted ? "Trusted (runs as the app)" : "In its box"),
        h("label", { class: "switch", title: p.trusted ? "Put it back in its box" : "Let it run as the app itself, outside its box: only for a plugin you wrote or have read" },
          h("input", { type: "checkbox", checked: !!p.trusted, onchange: (ev) => send(null, { action: "trust", id: p.id, trusted: ev.target.checked }, ev.target.checked ? "Trusted: it runs as the app" : "Back in its box") }), "Trusted")),
      (p.permissions || []).length ? h("p", { class: "muted small", title: trust }, "It may: " + p.permissions.map((x) => x.words).join("; ")) : null,
      fields.length ? h("details", {}, h("summary", { class: "small" }, "Its settings"), fields, h("button", { class: "small", onclick: (ev) => {
        const values = {};
        fields.forEach((l) => { const el = l.querySelector("input"); values[el.dataset.key] = el.type === "checkbox" ? el.checked : el.value; });
        send(ev.currentTarget, { action: "settings", id: p.id, values }, "Saved");
      } }, "Save its settings")) : null,
      p.builtin ? null : h("button", { class: "small danger", onclick: async (ev) => { if (await dialog({ title: wt("Remove {v1}?", { v1: p.name || p.id }), yes: "Remove", danger: true })) send(ev.currentTarget, { action: "remove", id: p.id }, "Removed"); } }, "Remove"));
  });
  const source = h("input", { class: "grow", placeholder: "Where it comes from: a GitHub link, a folder, a zip file or a package name", "aria-label": "Where the plugin comes from", title: "You'll see what it may do before anything is added. Quotes around a pasted folder path are fine." });
  const progress = h("div", { "aria-live": "polite" });
  // 1.6.3: the add runs as a job with its bar; a failure says what to do next (Git's or pip's own words under More)
  const add = async (ev) => {
    if (!source.value.trim()) return toast("Say where the plugin comes from first: a GitHub link, a folder or a zip file.", true);
    const r = await installJob(ev.currentTarget, "/api/plugins", { action: "add", source: source.value.trim() }, progress);
    if (r.ok) { toast(r.warning || "Plugin added", !!r.warning); setTimeout(() => location.reload(), r.warning ? 2500 : 300); }
  };
  return [makeCard(() => location.reload()),
    card("Plugins", h("p", { class: "muted small" }, "Extra abilities for the harness, like the token saver. ", h("span", { title: trust }, "Only add plugins from people you trust.")),
      rows.length ? rows : h("p", { class: "muted" }, "None yet."),
      h("div", { class: "row" }, source, h("button", { onclick: add }, "Add a plugin")), progress)];
}

// ---------- updates ----------
async function updatesPart(st) {
  const box = h("div", {}, h("p", { class: "muted" }, "Checking…"));
  (async () => {
    let u;
    try { u = await get("/api/update"); } catch (e) { u = { error: e.message }; }
    const kind = (u.install || {}).kind;
    const words = u.error && !u.available ? "Couldn't check for updates just now (no internet?). Try again later."
      : u.available ? (kind === "app" && u.latest ? `${BRAND.name} ${u.latest} is ready (you have ${st.version}).` : `A newer ${BRAND.name} is ready.`)
        : kind === "other" ? `This copy can't update itself. Install the newest ${BRAND.name} from its releases page.` : `You have the newest ${BRAND.name} (${st.version}).`;
    fill(box, h("p", {}, words),
      (u.changes || []).length && kind === "app" ? h("details", {}, h("summary", {}, "What's new"), h("ul", {}, u.changes.slice(0, 20).map((c) => h("li", {}, c.replace(/^[-*]\s*/, ""))))) : null,
      h("div", { class: "row" },
        h("button", { class: u.available ? "primary" : "", disabled: !u.available, title: "Backs up your settings first, then updates", onclick: (ev) => act(ev.currentTarget, () => post("/api/update", {}), "Updating…",
          (j) => { if (j && j.id) location.hash = `#/activity/work/${j.id}`; }) }, u.available ? "Update now" : "Up to date"),
        h("button", { onclick: () => updatesPart(st).then((n) => box.replaceWith(n)) }, "Check again")));
  })();
  return card("Updates", box);
}

// ---------- look ----------
function lookPart() {
  let now = "eclipse";
  try { now = { dark: "eclipse", light: "ash", system: "eclipse" }[localStorage.getItem("rt-theme")] || localStorage.getItem("rt-theme") || "eclipse"; } catch { /* storage unavailable */ }
  if (!["eclipse", "pitch", "ash"].includes(now)) now = "eclipse";
  const pick = (v) => {
    try { localStorage.setItem("rt-theme", v); } catch { /* storage unavailable */ }
    document.documentElement.dataset.theme = v;
  };
  return card("Look", h("p", { class: "muted small" }, "How the harness looks on this computer."),
    seg([["eclipse", "Eclipse", "Black with a thin ring of light: the usual look"],
      ["pitch", "Pitch", "True black: easiest on the eyes in the dark, and saves power on OLED screens"],
      ["ash", "Ash", "Light: for bright rooms and sunlight"]], now, pick, "Eclipse, Pitch or Ash"));
}

// ---------- advanced ----------
async function advancedPart(st) {
  const parts = [];
  parts.push(card("Folders", h("p", {}, "New projects are made in: ", h("b", { title: st.projects_dir }, st.projects_dir.split(/[\\/]/).slice(-2).join(" › "))),
    st.desktop ? h("div", { class: "row" }, h("a", { class: "btn", href: "#/setup" }, "Run the set-up again")) : null));
  const editor = async (which, label, about) => {
    if (!(st.config_exists || {})[which]) return h("details", { class: "fold" }, h("summary", {}, label, h("span", { class: "muted small" }, " · not set up yet")),
      h("p", { class: "muted small" }, which === "hub" ? "There's no hub yet: set it up under Hub." : "Run the set-up again to make it."));
    const box = h("div");
    const d = h("details", { class: "fold", ontoggle: async () => {
      if (!d.open || box.firstChild) return;
      try {
        const c = await get(`/api/config?which=${which}`);
        const ta = h("textarea", { class: "code", rows: 24, spellcheck: "false", "aria-label": label }, c.text);
        fill(box, h("p", { class: "muted small" }, about), ta, h("div", { class: "row" },
          h("button", { class: "primary", onclick: (ev) => act(ev.currentTarget, () => post("/api/config", { which, text: ta.value }), "Saved: the old one is kept as a copy") }, "Save"),
          h("span", { class: "muted small" }, "It's checked before it's saved, and the old one is kept.")));
      } catch (e) { fill(box, h("p", {}, e.message)); }
    } }, h("summary", {}, label), box);
    return d;
  };
  parts.push(card("Settings files", h("p", { class: "muted small" }, "Everything here can be changed on the other pages. These are the files behind them, for when you're asked to look."),
    await editor("harness", "The harness's settings", "AI services, who does each job, prices and limits."),
    await editor("hub", "The hub's settings", "The projects in the hub, and who may read or write to whom.")));
  if (await has("/api/counts")) parts.push(await countsCard());
  if (await has("/api/otel")) parts.push(await tracesCard());
  if (await has("/api/tidy")) parts.push(await tidyCard());
  if (await has("/api/datamove")) parts.push(dataMoveCard());  // the hub or projects to a new place
  return parts;
}

function needsSetup() {
  return card("The harness can't build on this computer yet", h("p", {}, "Its settings are missing or have a problem. Run the set-up to make them."),
    S.setup && S.setup.desktop ? h("a", { class: "btn primary", href: "#/setup" }, "Run the set-up") : null);
}

// ---------- first run ----------
export async function viewSetup() {
  const st = S.setup = await get("/api/setup");
  const folder = h("input", { class: "grow", value: st.projects_dir, "aria-label": "Projects folder", title: "Where new projects are made" });
  const me = st.agents.length > 1 ? h("select", { "aria-label": "You are" }, st.agents.map((a) => h("option", { value: a, selected: a === (st.agent || st.agents[0]) }, (S.ov.agents || []).find((x) => x.id === a)?.name || a))) : null;
  return page(wt("Welcome to {name}", { name: BRAND.name }), "Three quick steps: your keys, your hub, and where projects go. You can change all of it later in Settings.",
    h("h2", { class: "step" }, "1. Your keys"), ...(await keysPart(st)).slice(0, 1),
    h("h2", { class: "step" }, "2. Your hub"), await hubPart(st),
    h("h2", { class: "step" }, "3. Where projects go"),
    card(null, h("label", { class: "field" }, h("span", { class: "label" }, "Projects folder"), folder),
      me ? h("label", { class: "field", title: "Your own name in the hub: your notes and messages" }, h("span", { class: "label" }, "You are"), me) : null,
      h("div", { class: "row" },
        h("button", { class: "primary", onclick: (ev) => act(ev.currentTarget, () => post("/api/setup/done", { projects_dir: folder.value, agent: me ? me.value : null }), "All set", () => { location.hash = "#/"; location.reload(); }) }, wt("Start using {name}", { name: BRAND.name })),
        h("button", { title: "A short check that each model answers (a few cents)", onclick: (ev) => act(ev.currentTarget, () => post("/api/probes", {}), "Checking your models…", (j) => { if (j && j.id) location.hash = `#/activity/work/${j.id}`; }) }, "Check my models first"))));
}

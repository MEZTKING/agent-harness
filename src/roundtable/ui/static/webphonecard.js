// Settings → Your phone: "The page for an iPhone" (ui/webphoneapi.py, webphone.py). Off by default; switched on it
// only shows things (the PC refuses every change from it). A one-time code pairs an iPhone; each signed-in iPhone is
// listed here with Remove.
import { h, fill, get, post, act, ago } from "./core.js";
import { t } from "./words.js";

export async function webPhoneCard() {
  let st;
  try { st = await get("/api/webphone"); } catch { return null; }  // an older PC: nothing shows
  const box = h("div", { "aria-live": "polite" });
  const set = (s) => { st = s; draw(); };
  const draw = () => fill(box,
    h("label", { class: "check", title: "Serves a page an iPhone on this Wi-Fi can open to look at plans and progress. Nothing can be changed from it." },
      h("input", { type: "checkbox", checked: st.enabled,
        onchange: (ev) => act(null, () => post("/api/webphone", { enabled: ev.target.checked }), ev.target.checked ? "The iPhone page is on, to look only" : "The iPhone page is off", set) }),
      "Let an iPhone look at your projects"),
    h("p", { class: "small" }, st.switch_words),
    st.enabled ? h("p", {}, st.words) : null,
    st.links.length ? h("ul", { class: "small" }, st.links.map((l) => h("li", {}, h("code", { raw: true }, l)))) : null,
    st.enabled && st.phone_on ? h("div", { class: "row" },
      h("button", { title: "A code to type on the iPhone. It works once, for two minutes.",
        onclick: (ev) => act(ev.target, () => post("/api/webphone/code", {}), "", set) }, "Make a code"),
      st.code ? h("b", { class: "wp-words", raw: true, title: t("Type this on the iPhone within {n} seconds", { n: st.code.expires_in }) }, st.code.code) : null) : null,
    st.sessions.length ? h("ul", { class: "small" }, st.sessions.map((x) => h("li", { class: "row" },
      h("span", { class: "grow" }, t("iPhone, signed in {when}", { when: ago(x.made_at) })),
      h("button", { class: "small", title: "Sign this iPhone out now",
        onclick: (ev) => act(ev.target, () => post("/api/webphone/remove", { id: x.id }), "Removed", set) }, "Remove")))) : null,
    st.enabled ? h("details", {}, h("summary", { title: "What Safari will say, and the PC's certificate" }, "More"),
      h("p", { class: "small" }, st.warning),
      st.fingerprint ? h("p", { class: "small" }, "SHA-256: ", h("code", { class: "wp-words", raw: true }, st.fingerprint)) : null,
      st.fingerprint_words.length ? h("p", { class: "small" }, "The same as words: ", h("b", { raw: true }, st.fingerprint_words.join(" "))) : null) : null);
  draw();
  return h("section", { class: "card" }, h("h2", {}, "The page for an iPhone"), box);
}

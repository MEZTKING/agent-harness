// The install bar (1.6.2): how far an install has got, from installprogress.Tracker.view() on the server –
// {phase, done, total, pct, words}. A real bar while it downloads ("Downloading 132 MB of 340 MB (39 %)"),
// a moving bar while the installer itself runs, and the step in plain words. Used by the Tools page and the
// picture maker's card.
import { h } from "./core.js";

const TIPS = {
  download: "The installer is being downloaded from its maker",
  check: "The download is checked against its maker's checksum, so nothing was changed on the way",
  install: "The installer is running; this bar moves until it finishes",
  wait_yes: "Windows shows a box asking whether to allow the install: press Yes there",
  retry: "The download broke off; it starts again by itself once",
  done: "Installed",
  failed: "It didn't install: the words say what to do next",
};

export function installBar() {
  const words = h("span", { class: "small" });
  const bar = h("progress", { max: "100", style: "width: 100%; height: 8px; accent-color: var(--color-accent)", "aria-label": "How far the install has got" });
  const el = h("div", { class: "install-bar", hidden: true, style: "margin: 6px 0" }, words, bar);
  el.show = (p) => {
    if (!p) { el.hidden = true; return; }
    el.hidden = false;
    words.textContent = p.words || "";
    el.title = TIPS[p.phase] || "";
    const sure = p.phase === "download" && typeof p.pct === "number";
    if (sure) bar.value = p.pct; else bar.removeAttribute("value");  // no value: the moving bar
    if (p.phase === "done") bar.value = 100;
    bar.hidden = p.phase === "failed";
    words.style.color = p.phase === "wait_yes" ? "var(--color-flare)" : p.phase === "failed" ? "var(--color-bad)" : "";
  };
  return el;
}

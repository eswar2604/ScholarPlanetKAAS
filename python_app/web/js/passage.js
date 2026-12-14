// Page references: a chip that opens the source at the passage a fact came from.
import { h, fill } from "./dom.js";
import { icon } from "./art.js";
import { get } from "./store.js";
import { pagesOf } from "./studio.js";

const texts = new Map();
let opener = null;

export function chip(ref, showTitle = false) {
  if (!ref) return null;
  const button = h("button", { type: "button", class: "chip", "aria-label": `Show page ${ref.page} of ${ref.source_title}`,
    onclick: (event) => { event.stopPropagation(); openPassage(ref, button); } },
  showTitle ? `${ref.source_title}, page ${ref.page}` : `Page ${ref.page}`);
  return button;
}

export function closePassage(returnFocus = true) {
  const box = document.getElementById("passage");
  if (box.hidden) return;
  box.hidden = true;
  opener?.classList.remove("on");
  if (returnFocus && opener?.isConnected) opener.focus();
  opener = null;
}

async function openPassage(ref, button) {
  opener?.classList.remove("on");
  opener = button;
  button.classList.add("on");
  const box = document.getElementById("passage");
  const title = h("h2", { id: "passage-title", tabindex: "-1" }, ref.source_title);
  const body = h("div", { class: "passage-body" });
  fill(box, h("div", { class: "passage-head" }, h("div", {}, title, h("p", {}, `Page ${ref.page}`)),
    h("button", { class: "icon-button", type: "button", "aria-label": "Close source", onclick: () => closePassage() }, icon("close"))), body);
  box.hidden = false;
  title.focus({ preventScroll: true });
  if (!texts.has(ref.source_id)) texts.set(ref.source_id, get(`/sources/${ref.source_id}`).then((s) => s.content).catch(() => null));
  const content = await texts.get(ref.source_id);
  texts.delete(ref.source_id); // it may be edited before the next look
  if (opener !== button) return;
  const page = content && pagesOf(content).find((p) => p.page === ref.page);
  const spot = page && locate(page.text, ref.quote);
  if (!spot) {
    fill(body, h("p", {}, h("mark", {}, ref.quote)),
      h("p", { class: "fine" }, content ? "The source has been edited since this was made." : "The source has since been deleted."));
    return;
  }
  const mark = h("mark", {}, page.text.slice(spot[0], spot[1]));
  fill(body, h("p", {}, page.text.slice(0, spot[0]), mark, page.text.slice(spot[1])));
  mark.scrollIntoView({ block: "center" });
}

/** Where a quote sits in the page, ignoring how the lines were wrapped. */
function locate(text, quote) {
  const words = quote.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  const match = words.length && text.match(new RegExp(words.join("\\s+")));
  return match && [match.index, match.index + match[0].length];
}

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !document.querySelector("dialog[open]") && !document.fullscreenElement) closePassage();
});

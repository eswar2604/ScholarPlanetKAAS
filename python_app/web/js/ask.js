// Ask: questions answered only from the chosen sources.
import { h, fill, plural } from "./dom.js";
import { icon } from "./art.js";
import { post, state } from "./store.js";
import { chip } from "./passage.js";
import { loadStudio, picked } from "./studio.js";

const STARTERS = ["Summarise this for me", "What are the key points?"];

export async function askPage({ signal }) {
  const view = await loadStudio(signal);
  const store = `ask-${state.user.user_id}`;
  let talk = JSON.parse(sessionStorage.getItem(store) || "[]");
  const heading = h("h1", { tabindex: "-1" }, "Ask your sources");
  if (!view.sources.length) {
    return { title: "Ask", heading, node: h("div", { class: "page ask" }, heading,
      h("p", {}, "Ask anything about your material and get an answer with the page it came from."),
      h("a", { class: "button", href: "/" }, "Add a source first")) };
  }

  const names = () => {
    const titles = view.sources.filter((s) => view.chosen.has(s.id)).map((s) => s.title);
    return titles.length === 1 ? titles[0] : plural(titles.length, "source");
  };
  const using = h("summary", {});
  const label = () => fill(using, "Answering from ", h("strong", {}, names()));
  const chooser = h("details", { class: "chooser" }, using, h("ul", { class: "plain" }, view.sources.map((s) => h("li", {}, h("label", {},
    h("input", { type: "checkbox", checked: view.chosen.has(s.id), onchange: (event) => {
      if (event.target.checked) view.chosen.add(s.id);
      else if (view.chosen.size === 1) event.target.checked = true; // always keep one
      else view.chosen.delete(s.id);
      picked.write(view.chosen);
      label();
    } }), s.title)))));
  label();

  const log = h("div", { class: "log", role: "log", "aria-live": "polite" });
  const input = h("textarea", { id: "question", rows: "1", maxlength: "600", placeholder: "Ask a question about your material", "aria-label": "Your question", required: true });
  const send = h("button", { class: "send", type: "submit", "aria-label": "Ask" }, icon("send"));
  const form = h("form", { class: "composer", onsubmit: (event) => { event.preventDefault(); ask(input.value); } }, input, send);
  input.addEventListener("keydown", (event) => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); form.requestSubmit(); } });
  input.addEventListener("input", grow);
  function grow() {
    input.style.setProperty("height", "auto");
    input.style.setProperty("height", `${Math.min(160, input.scrollHeight)}px`);
  }

  const exchange = (t) => h("div", { class: "exchange" }, h("p", { class: "question" }, t.question),
    t.waiting ? h("p", { class: "waiting" }, `Reading ${names()}`)
      : t.error ? h("div", { class: "answer" }, h("p", { class: "error" }, t.error), h("button", { class: "link", type: "button", onclick: () => { talk = talk.filter((x) => x !== t); ask(t.question); } }, "Ask again"))
        : t.answer ? h("div", { class: "answer" }, h("p", {}, t.answer), h("div", { class: "chips" }, t.refs.map((ref) => chip(ref, true))))
          : h("div", { class: "answer" }, h("p", {}, "That isn't in the material you chose, so there's no answer to give. Try another question, or add a source that covers it.")));

  function draw() {
    fill(log, talk.length ? talk.map(exchange)
      : h("div", { class: "starters" }, h("p", {}, "Answers come only from your sources, with the page they came from. If it isn't in there, you'll be told."),
        STARTERS.map((q) => h("button", { class: "button quiet", type: "button", onclick: () => ask(q) }, q))));
    clear.hidden = !talk.length;
  }

  async function ask(text) {
    const question = text.trim();
    if (question.length < 2 || talk.some((t) => t.waiting)) return;
    const history = talk.filter((t) => t.answer).slice(-4).map(({ question: q, answer }) => ({ question: q, answer: answer.slice(0, 2900) }));
    const entry = { question, waiting: true };
    talk.push(entry);
    input.value = "";
    grow();
    draw();
    log.lastElementChild.scrollIntoView({ block: "end", behavior: "smooth" });
    try {
      Object.assign(entry, await post("/ask", { question, source_ids: [...view.chosen].slice(0, 10), history }, signal));
    } catch (error) {
      if (error.name === "AbortError") return;
      entry.error = error.message;
    }
    delete entry.waiting;
    sessionStorage.setItem(store, JSON.stringify(talk.filter((t) => !t.error && !t.waiting).slice(-30)));
    draw();
    log.lastElementChild.scrollIntoView({ block: "end", behavior: "smooth" });
  }

  const clear = h("button", { class: "link", type: "button", onclick: () => { talk = []; sessionStorage.removeItem(store); draw(); input.focus(); } }, "Clear chat");
  draw();
  return { title: "Ask", heading, node: h("div", { class: "page ask" }, h("div", { class: "ask-head" }, heading, clear), chooser, log, form) };
}

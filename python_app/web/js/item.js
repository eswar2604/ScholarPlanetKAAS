// Finished work: notes, slides, quiz, video and podcast.
import { h, fill, plural, whenInline, clock } from "./dom.js";
import { icon, sticker } from "./art.js";
import { get, KINDS } from "./store.js";
import { chip } from "./passage.js";
import { deleteItem } from "./studio.js";

const FILE_LABEL = { notes: "Download notes", keynotes: "Download PowerPoint", video: "Download video", podcast: "Download audio" };
const VIEWS = { notes, keynotes: slides, mcqs: quiz, video, podcast };

export async function itemPage({ signal, go }, id) {
  const item = await get(`/items/${id}`, signal);
  const heading = h("h1", { tabindex: "-1" }, item.title);
  const tools = h("div", { class: "toolbar" });
  const body = VIEWS[item.kind](item, { signal, tools });
  tools.append(
    ...[FILE_LABEL[item.kind] && h("a", { class: "button quiet", href: `/api/items/${id}/file?download=1`, download: "", "data-native": true }, icon("download"), FILE_LABEL[item.kind]),
      h("button", { class: "button quiet", type: "button", onclick: async () => { if (await deleteItem(item)) go("/"); } }, "Delete")].filter(Boolean));
  const from = item.source_titles.join(", ");
  return {
    title: `${item.title}, ${KINDS[item.kind].short.toLowerCase()}`, heading,
    node: h("article", { class: `page item-page ${item.kind}` },
      h("a", { class: "back", href: "/" }, icon("back"), "Studio"),
      h("header", { class: "item-head" }, sticker(item.kind),
        h("div", {}, heading, h("p", {}, `${KINDS[item.kind].name}, ${item.size}. Made ${whenInline(item.created_at)}${from === item.title ? "" : ` from ${from}`}.`)), tools),
      body),
  };
}

// ---------------------------------------------------------------- notes

function notes({ data }) {
  const unlinked = data.keyTakeaways.filter((p) => !p.ref).length;
  return h("div", { class: "doc" },
    h("p", { class: "lead" }, data.summary),
    h("h2", {}, "Key points"),
    unlinked > 0 && h("p", { class: "note" }, `${plural(unlinked, "point")} couldn't be matched to a passage. Check ${unlinked === 1 ? "it" : "them"} before you rely on ${unlinked === 1 ? "it" : "them"}.`),
    h("ul", { class: "points" }, data.keyTakeaways.map((point) => h("li", {}, h("p", {}, point.text), chip(point.ref) || h("span", { class: "check" }, "Check this")))),
    data.glossary.length > 0 && [h("h2", {}, "Words to know"),
      h("dl", { class: "glossary" }, data.glossary.map((g) => h("div", {}, h("dt", {}, g.term), h("dd", {}, g.definition, " ", chip(g.ref)))))]);
}

// ---------------------------------------------------------------- slides

const u = (px) => `calc(var(--u) * ${px})`;
const box = (x, y, w, hgt) => ({ left: u(x), top: u(y), width: u(w), ...(hgt ? { height: u(hgt) } : {}) });

function layoutOf(row, index, total) {
  if (index === 0) return "cover";
  if (index === total - 1 && total > 2) return "takeaway";
  if (row.layout === "comparison" && row.bullets.length === 2) return "comparison";
  if (row.layout === "process" && row.bullets.length >= 3) return "process";
  return "cards";
}

/** One slide, laid out on the same 1280 by 720 grid as the PowerPoint file. */
function slideView(row, index, total) {
  const layout = layoutOf(row, index, total), open = layout === "cover" || layout === "takeaway", n = row.bullets.length;
  const parts = [];
  if (open) {
    parts.push(h("span", { class: "s-orbit", style: box(790, 230, 470, 260) }), h("img", { src: "/img/planet.png", alt: "", style: box(890, 225, 270, 270) }),
      h("p", { class: "s-title", style: { ...box(64, 96, 700, 170), "font-size": u(row.title.length < 42 ? 48 : 38) } }, h("span", {}, row.title)),
      h("ul", { class: "s-list", style: { ...box(64, 342, 690), "font-size": u(27) } }, row.bullets.map((b) => h("li", {}, b))));
  } else {
    const angle = Math.PI * (1.06 + (0.38 * index) / Math.max(1, total - 1));
    parts.push(h("span", { class: "s-arc", style: box(1130, 570, 300, 300) }),
      h("img", { src: "/img/planet.png", alt: "", style: box(1280 + 150 * Math.cos(angle) - 42, 720 + 150 * Math.sin(angle) - 42, 84, 84) }),
      h("p", { class: "s-title", style: { ...box(64, 60, 1152, 84), "font-size": u(row.title.length < 48 ? 41 : 33) } }, h("span", {}, row.title)));
  }
  if (row.subtitle) parts.push(h("p", { class: "s-sub", style: { ...box(64, open ? 280 : 156, open ? 690 : 1152), "font-size": u(22) } }, row.subtitle));
  if (layout === "cards") parts.push(h("ul", { class: "s-list", style: { ...box(68, 232, 940), "font-size": u(n < 4 ? 36 : 31) } }, row.bullets.map((b) => h("li", {}, b))));
  if (layout === "process") {
    const gap = 28, width = (1152 - gap * (n - 1)) / n;
    parts.push(h("span", { class: "s-line", style: box(92, 299, (width + gap) * (n - 1)) }),
      row.bullets.map((b, i) => h("div", { class: "s-step", style: { ...box(64 + i * (width + gap), 272, width), "font-size": u(width > 320 ? 27 : 23) } }, h("b", {}, i + 1), h("p", {}, b))));
  }
  if (layout === "comparison") {
    parts.push(h("span", { class: "s-split", style: box(639, 250, 2, 270) }), row.bullets.map((b, i) => {
      const cut = b.indexOf(": "), split = cut > 0 && cut < 40;
      return h("div", { class: "s-side", style: { ...box(i ? 680 : 64, 250, 536), "font-size": u(27) } }, split && h("b", {}, b.slice(0, cut)), h("p", {}, split ? b.slice(cut + 2) : b));
    }));
  }
  parts.push(h("p", { class: "s-foot", style: { ...box(64, 660, 400), "font-size": u(15) } }, h("b", {}, "Scholar Planet"), h("span", {}, `${index + 1} of ${total}`)));
  return h("div", { class: `slide ${layout}` }, h("div", { class: "slide-in" }, parts));
}

function slides({ data }, { signal, tools }) {
  const rows = data.slides;
  let now = 0;
  const screen = h("div", { class: "screen" });
  const say = h("div", { class: "say" });
  const prev = h("button", { class: "icon-button", type: "button", "aria-label": "Previous slide", onclick: () => show(now - 1) }, icon("back"));
  const next = h("button", { class: "icon-button", type: "button", "aria-label": "Next slide", onclick: () => show(now + 1) }, icon("next"));
  const count = h("span", { role: "status" });
  const strip = h("ol", { class: "plain strip" }, rows.map((row, i) => h("li", {},
    h("button", { type: "button", "aria-label": `Slide ${i + 1}: ${row.title}`, onclick: () => show(i) }, slideView(row, i, rows.length)))));

  function show(index) {
    now = Math.min(rows.length - 1, Math.max(0, index));
    fill(screen, slideView(rows[now], now, rows.length));
    prev.disabled = now === 0;
    next.disabled = now === rows.length - 1;
    count.textContent = `Slide ${now + 1} of ${rows.length}`;
    fill(say, h("h2", {}, "What to say"), h("p", {}, rows[now].speakerNotes || "No speaker notes for this slide."), chip(rows[now].ref));
    strip.querySelectorAll("button").forEach((b, i) => {
      b.toggleAttribute("aria-current", i === now);
      if (i !== now) return;
      b.setAttribute("aria-current", "true");
      const box = strip.getBoundingClientRect(), at = b.getBoundingClientRect(); // keep the current thumbnail in view without moving the page
      strip.scrollBy({ top: at.top + at.height / 2 - box.top - box.height / 2, left: at.left + at.width / 2 - box.left - box.width / 2 });
    });
  }

  screen.addEventListener("click", () => { if (document.fullscreenElement) show(now + 1); });
  document.addEventListener("keydown", (event) => {
    if (/^(INPUT|TEXTAREA|SELECT)$/.test(event.target.tagName) || document.querySelector("dialog[open]")) return;
    if (["ArrowRight", "PageDown"].includes(event.key) || (event.key === " " && document.fullscreenElement)) { event.preventDefault(); show(now + 1); }
    if (["ArrowLeft", "PageUp"].includes(event.key)) { event.preventDefault(); show(now - 1); }
  }, { signal });
  tools.append(h("button", { class: "button", type: "button", onclick: () => screen.requestFullscreen() }, icon("expand"), "Present"));
  show(0);
  return h("div", { class: "deck" }, strip, h("div", { class: "deck-main" }, screen, h("div", { class: "deck-nav" }, prev, count, next), say));
}

// ---------------------------------------------------------------- quiz

const LETTERS = ["A", "B", "C", "D"];

function quiz({ data }, { tools }) {
  const node = h("div", { class: "quiz" });
  const keyButton = h("button", { class: "button quiet", type: "button", onclick: () => answerKey() }, "Answer key");
  tools.append(keyButton);

  function play(questions) {
    const given = [];
    keyButton.hidden = false;

    function ask(index) {
      const q = questions[index];
      const after = h("div", { class: "after", role: "status" });
      const prompt = h("h2", { tabindex: "-1" }, q.question);
      const options = q.options.map((text, i) => h("button", { type: "button", class: "option", onclick: () => answer(i) },
        h("b", {}, LETTERS[i]), h("span", {}, text)));

      function answer(choice) {
        const right = choice === q.correctIndex;
        given[index] = choice;
        options.forEach((button, i) => {
          button.disabled = true;
          if (i === q.correctIndex) { button.classList.add("right"); button.append(icon("check")); }
          else if (i === choice) { button.classList.add("wrong"); button.append(icon("cross")); }
        });
        pips();
        const last = index === questions.length - 1;
        const onward = h("button", { class: "button", type: "button", onclick: () => (last ? finish() : ask(index + 1)) }, last ? "See your score" : "Next question");
        fill(after, h("p", {}, h("strong", {}, right ? "Correct." : `Not quite. The answer is ${LETTERS[q.correctIndex]}.`), " ", q.explanation, " ", chip(q.ref)), onward);
        onward.focus({ preventScroll: true });
        after.scrollIntoView({ block: "nearest", behavior: "smooth" });
      }

      const progress = h("ol", { class: "plain pips", "aria-hidden": "true" });
      const pips = () => fill(progress, questions.map((x, i) => h("li", { class: given[i] === undefined ? (i === index ? "now" : "") : given[i] === x.correctIndex ? "right" : "wrong" })));
      pips();
      fill(node, h("div", { class: "quiz-top" }, h("span", {}, `Question ${index + 1} of ${questions.length}`), h("span", {}, q.difficulty), progress),
        prompt, h("div", { class: "options" }, options), after);
      if (index) prompt.focus({ preventScroll: true });
    }

    function finish() {
      const missed = questions.filter((q, i) => given[i] !== q.correctIndex), score = questions.length - missed.length;
      const title = h("h2", { tabindex: "-1" }, `${score} out of ${questions.length}`);
      fill(node, h("div", { class: "score" }, h("img", { src: "/img/planet.png", alt: "", width: 150, height: 150 }),
        h("div", {}, title, h("p", {}, missed.length === 0 ? "Every answer right." : `Look again at the ${missed.length === 1 ? "one" : missed.length} you missed.`),
          h("div", { class: "actions" },
            missed.length > 0 && missed.length < questions.length && h("button", { class: "button", type: "button", onclick: () => play(missed) }, missed.length === 1 ? "Retry the one I missed" : `Retry the ${missed.length} I missed`),
            h("button", { class: missed.length > 0 && missed.length < questions.length ? "button quiet" : "button", type: "button", onclick: () => play(data.questions) }, "Start again")))),
      missed.length > 0 && h("ul", { class: "points" }, missed.map((q) => h("li", {}, h("p", {}, q.question, h("br"), h("strong", {}, q.options[q.correctIndex])), chip(q.ref)))));
      title.focus({ preventScroll: true });
    }
    ask(0);
  }

  function answerKey() {
    keyButton.hidden = true;
    fill(node, h("div", { class: "quiz-top" }, h("button", { class: "link", type: "button", onclick: () => play(data.questions) }, "Back to the quiz"),
      h("button", { class: "link", type: "button", onclick: () => window.print() }, "Print")),
    h("ol", { class: "key" }, data.questions.map((q) => h("li", {}, h("p", {}, h("strong", {}, q.question)),
      h("ol", {}, q.options.map((o, i) => h("li", { class: i === q.correctIndex ? "right" : "" }, o, i === q.correctIndex && icon("check")))),
      h("p", { class: "why" }, q.explanation, " ", chip(q.ref))))));
  }

  play(data.questions);
  return node;
}

// ---------------------------------------------------------------- video and podcast

function follow(media, rows, buttons, onChange) {
  let active = -1;
  media.addEventListener("timeupdate", () => {
    let index = rows.findLastIndex((r) => media.currentTime >= r.start - 0.05);
    index = Math.max(0, index);
    if (index === active) return;
    buttons[active]?.removeAttribute("aria-current");
    active = index;
    buttons[active].setAttribute("aria-current", "true");
    onChange?.(buttons[active]);
  });
}

const seek = (media, seconds) => { media.currentTime = seconds + 0.01; media.play(); };

function video({ id, data }) {
  const player = h("video", { controls: true, preload: "metadata", src: `/api/items/${id}/file`, playsinline: true },
    h("track", { kind: "captions", srclang: "en", label: "English", src: `/api/items/${id}/captions.vtt` }));
  const buttons = data.scenes.map((scene) => h("button", { type: "button", onclick: () => seek(player, scene.start) },
    h("time", {}, clock(scene.start)), h("span", {}, scene.title)));
  follow(player, data.scenes, buttons);
  return h("div", { class: "watch" }, player,
    h("div", { class: "scenes" }, h("h2", {}, "Scenes"),
      h("ol", { class: "plain" }, data.scenes.map((scene, i) => h("li", {}, buttons[i], chip(scene.ref)))),
      h("p", { class: "fine" }, "Captions are in the player's menu.")));
}

function podcast({ id, title, data }) {
  const audio = h("audio", { preload: "metadata", src: `/api/items/${id}/file` });
  const total = data.turns.at(-1).end;
  const scrub = h("input", { type: "range", min: "0", max: String(total), step: "0.1", value: "0", "aria-label": "Position", class: "scrub",
    oninput: () => { audio.currentTime = Number(scrub.value); } });
  const time = h("span", { class: "time" }, `0:00 / ${clock(total)}`);
  const button = h("button", { class: "play", type: "button", "aria-label": "Play", onclick: () => (audio.paused ? audio.play() : audio.pause()) }, icon("play"));
  const speed = h("select", { "aria-label": "Speed", onchange: () => { audio.playbackRate = Number(speed.value); } },
    [["1", "Normal speed"], ["1.25", "1.25 times"], ["1.5", "1.5 times"], ["0.8", "Slower"]].map(([value, label]) => h("option", { value }, label)));
  const paint = () => { button.setAttribute("aria-label", audio.paused ? "Play" : "Pause"); fill(button, icon(audio.paused ? "play" : "pause")); };
  audio.addEventListener("play", paint);
  audio.addEventListener("pause", paint);
  audio.addEventListener("timeupdate", () => {
    scrub.value = String(audio.currentTime);
    scrub.style.setProperty("--done", `${(audio.currentTime / total) * 100}%`);
    scrub.setAttribute("aria-valuetext", `${clock(audio.currentTime)} of ${clock(total)}`);
    time.textContent = `${clock(audio.currentTime)} / ${clock(total)}`;
  });
  const lines = data.turns.map((turn) => h("button", { type: "button", onclick: () => seek(audio, turn.start) }, turn.text));
  follow(audio, data.turns, lines, (line) => {
    const r = line.getBoundingClientRect();
    if (!audio.paused && (r.top < 190 || r.bottom > innerHeight - 40)) line.scrollIntoView({ block: "center", behavior: "smooth" });
  });
  return h("div", { class: "listen" }, audio,
    h("div", { class: "player", role: "group", "aria-label": `Player for ${title}` }, button, scrub, time, speed),
    h("ol", { class: "plain talk" }, data.turns.map((turn, i) => h("li", { class: turn.speaker.toLowerCase() }, h("b", {}, turn.speaker), h("div", {}, lines[i], chip(turn.ref))))));
}

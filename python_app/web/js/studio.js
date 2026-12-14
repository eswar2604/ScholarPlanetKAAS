// The studio: sources on the left, the orbit that makes things, and finished work.
import { h, fill, plural, when, toast, confirmBox, run, errorLine } from "./dom.js";
import { orbit, sticker, icon, ANGLES } from "./art.js";
import { state, subscribe, get, post, put, del, setJobs, startJob, KINDS } from "./store.js";

const PICKED = "picked-sources";

export const picked = {
  read: () => new Set(JSON.parse(sessionStorage.getItem(PICKED) || "null") || []),
  write: (ids) => sessionStorage.setItem(PICKED, JSON.stringify([...ids])),
};

/** Everything the studio shows. Chooses the newest source when nothing valid is chosen. */
export async function loadStudio(signal) {
  const data = await get("/studio", signal);
  state.balance = data.balance;
  const ids = new Set([...picked.read()].filter((id) => data.sources.some((s) => s.id === id)));
  if (!ids.size && data.sources.length) ids.add(data.sources[0].id);
  picked.write(ids);
  setJobs(data.jobs);
  return { ...data, chosen: ids };
}

function chosenNames(view) {
  const titles = view.sources.filter((s) => view.chosen.has(s.id)).map((s) => s.title);
  return titles.length === 1 ? titles[0] : plural(titles.length, "source");
}

export async function studioPage({ signal, go }) {
  let view = await loadStudio(signal);
  const costs = Object.fromEntries(view.services.map((s) => [s.id, s.cost]));
  const reading = new Map(); // uploads in flight or refused: key -> {name, error}

  const refresh = async () => {
    view = { ...view, ...(await loadStudio(signal)) };
    draw();
  };

  // ------------------------------------------------------------ sources

  const picker = h("input", { type: "file", multiple: true, accept: ".pdf,.txt,.md,.csv", class: "offscreen", id: "picker",
    "aria-label": "Upload files", tabindex: "-1", onchange: () => { upload(picker.files); picker.value = ""; } });
  const choose = () => picker.click();

  async function upload(files) {
    for (const file of files) {
      const key = `${file.name}-${performance.now()}`;
      reading.set(key, { name: file.name });
      drawSources();
      try {
        if (file.size > view.max_upload_mb * 1024 * 1024) throw new Error(`This file is over ${view.max_upload_mb} MB. Split it and upload the part you need.`);
        const form = new FormData();
        form.append("file", file);
        const source = await post("/sources", form, signal);
        reading.delete(key);
        await added(source);
      } catch (error) {
        if (error.name === "AbortError") return;
        reading.set(key, { name: file.name, error: error.message });
      }
      drawSources();
    }
  }

  async function added(source) {
    picked.write(new Set([source.id]));
    await refresh();
  }

  const addSample = (event) => run(event.currentTarget, async () => added(await post("/sources/sample", {}, signal)));

  function pasteBox() {
    const error = errorLine();
    const title = h("input", { id: "paste-title", maxlength: "200", required: true });
    const text = h("textarea", { id: "paste-text", rows: "10", required: true });
    const save = h("button", { class: "button", type: "submit" }, "Add source");
    const dialog = h("dialog", { class: "dialog wide", "aria-labelledby": "paste-heading" },
      h("form", { onsubmit: (event) => {
        event.preventDefault();
        run(save, async () => {
          const source = await post("/sources/text", { title: title.value, content: text.value }, signal);
          dialog.close();
          await added(source);
        }, error);
      } },
        h("h2", { id: "paste-heading" }, "Paste text"),
        h("label", { for: "paste-title" }, "Title"), title,
        h("label", { for: "paste-text" }, "Text"), text, error,
        h("div", { class: "actions" }, save, h("button", { class: "button quiet", type: "button", onclick: () => dialog.close() }, "Cancel"))));
    dialog.addEventListener("close", () => dialog.remove());
    document.body.append(dialog);
    dialog.showModal();
  }

  const sourceList = h("div", {});
  const sources = h("section", { class: "sources", "aria-labelledby": "sources-title" },
    h("h2", { id: "sources-title" }, "Sources"), picker, sourceList);
  sources.addEventListener("dragover", (event) => { event.preventDefault(); sources.classList.add("over"); });
  sources.addEventListener("dragleave", (event) => { if (!sources.contains(event.relatedTarget)) sources.classList.remove("over"); });
  sources.addEventListener("drop", (event) => { event.preventDefault(); sources.classList.remove("over"); upload(event.dataTransfer.files); });

  function toggle(id) {
    if (view.chosen.has(id)) view.chosen.delete(id);
    else if (view.chosen.size >= 10) return toast("Choose up to 10 sources at a time.");
    else view.chosen.add(id);
    picked.write(view.chosen);
    drawStage();
  }

  function drawSources() {
    const uploads = [...reading].map(([key, item]) => h("li", { class: item.error ? "source refused" : "source reading" },
      h("span", { class: "source-text" }, h("strong", {}, item.name),
        h("span", { role: item.error ? "alert" : "status" }, item.error || "Reading. Scanned pages take longer.")),
      item.error && h("button", { class: "icon-button", type: "button", "aria-label": `Dismiss ${item.name}`,
        onclick: () => { reading.delete(key); drawSources(); } }, icon("close"))));
    const rows = view.sources.map((s) => h("li", { class: "source" },
      h("input", { type: "checkbox", id: `use-${s.id}`, checked: view.chosen.has(s.id), onchange: () => toggle(s.id), "aria-label": `Use ${s.title}` }),
      h("a", { class: "source-text", href: `/sources/${s.id}` }, h("strong", {}, s.title),
        h("span", {}, `${plural(s.page_count, "page")}, ${plural(s.word_count, "word")}`))));
    fill(sourceList,
      h("button", { class: "drop", type: "button", onclick: choose }, icon("upload"),
        h("span", {}, h("strong", {}, "Upload a chapter"), h("span", { class: "fine" }, `Drop files here or browse. PDF or text, up to ${view.max_upload_mb} MB.`))),
      state.user.is_demo && h("p", { class: "fine" }, "Everyone using the demo shares this workspace, so keep private files out of it."),
      h("ul", { class: "plain" }, uploads, rows),
      h("div", { class: "links" },
        h("button", { class: "link", type: "button", onclick: pasteBox }, "Paste text"),
        h("button", { class: "link", type: "button", onclick: addSample }, "Add the sample chapter")));
  }

  // ------------------------------------------------------------ the orbit

  const buttons = Object.fromEntries(Object.keys(KINDS).map((kind) => [kind, h("button", {
    type: "button", class: `maker maker-${kind}`, onclick: (event) => make(kind, event.currentTarget),
  }, sticker(kind), h("span", { class: "maker-text" }, h("strong", {}, KINDS[kind].short), h("span", { class: "maker-note" })))]));
  const ring = orbit(Object.entries(buttons).map(([kind, node]) => ({ angle: ANGLES[kind], node })));
  const heading = h("h1", { tabindex: "-1" });
  const line = h("div", { class: "stage-line", "aria-live": "polite" });
  const stage = h("section", { class: "stage", "aria-label": "Make something" }, h("div", { class: "stage-head" }, heading), ring.node, line);

  async function make(kind, button) {
    if (!view.chosen.size) {
      if (view.sources.length) toast("Tick a source on the left first.");
      else choose();
      return;
    }
    await run(button, () => startJob(kind, [...view.chosen]));
  }

  function drawStage() {
    const running = state.jobs.find((j) => j.status === "running") || state.jobs[0];
    const empty = !view.sources.length;
    heading.textContent = running ? `Making your ${KINDS[running.kind].short.toLowerCase()}` : empty ? "Start with a chapter" : view.chosen.size ? "What should we make?" : "Choose a source";
    for (const [kind, button] of Object.entries(buttons)) {
      const job = state.jobs.find((j) => j.kind === kind);
      button.classList.toggle("working", Boolean(job));
      button.querySelector(".maker-note").textContent = job ? (job.status === "running" ? `${job.pct}%` : "Waiting") : `${costs[kind]} credits`;
    }
    stage.classList.toggle("empty", empty);
    ring.progress(running ? running.pct : null);
    const failure = state.failed[0];
    if (running) {
      fill(line, h("strong", {}, running.step), h("span", {}, `This usually takes ${KINDS[running.kind].wait}. You can leave this page.`));
    } else if (failure) {
      fill(line, h("strong", {}, `${KINDS[failure.kind].name} didn't finish`), h("span", {}, failure.error));
    } else if (empty) {
      fill(line,
        h("div", { class: "actions" }, h("button", { class: "button", type: "button", onclick: choose }, "Upload a chapter"),
          h("button", { class: "button quiet", type: "button", onclick: addSample }, "Try the sample")));
    } else if (view.chosen.size) {
      fill(line, h("span", {}, "Using ", h("strong", {}, chosenNames(view)), ". Facts link back to the page they came from."));
    } else fill(line, h("span", {}, "Tick one or more sources, then pick what to make."));
  }

  // ------------------------------------------------------------ finished work

  const work = h("section", { class: "work", "aria-labelledby": "work-title" });

  function drawWork() {
    const fresh = new Set((state.finished || []).map((j) => j.artifact_id));
    fill(work, h("h2", { id: "work-title" }, "Finished work"),
      view.items.length ? h("ul", { class: "plain rows" }, view.items.map((item) => h("li", { class: fresh.has(item.id) ? "row fresh" : "row" },
        h("a", { href: `/items/${item.id}` }, sticker(item.kind),
          h("span", { class: "row-main" }, h("strong", {}, item.title), h("span", {}, `${KINDS[item.kind].name}, ${item.size}`)),
          h("time", { datetime: item.created_at }, when(item.created_at))),
        h("button", { class: "icon-button", type: "button", "aria-label": `Delete ${KINDS[item.kind].short.toLowerCase()} on ${item.title}`,
          onclick: async () => { if (await deleteItem(item)) refresh(); } }, icon("trash")))))
        : h("p", { class: "fine" }, "Nothing yet. What you make is kept here, ready to open or download."));
    state.finished = null;
  }

  function draw() {
    drawSources();
    drawStage();
    drawWork();
  }

  subscribe(() => {
    drawStage();
    if (state.finished) { state.finished.some((j) => j.status === "done") ? refresh().catch(() => {}) : (state.finished = null); }
  }, signal);
  draw();
  return { title: "Studio", node: h("div", { class: "studio" }, sources, h("div", { class: "studio-main" }, stage, work)), heading };
}

export async function deleteItem(item) {
  const name = KINDS[item.kind].short.toLowerCase();
  const yes = await confirmBox({ title: `Delete ${item.kind === "notes" || item.kind === "keynotes" ? "these" : "this"} ${name}?`,
    text: "It will be gone for good, and the credits it used are not returned.", button: "Delete" });
  if (!yes) return false;
  try {
    await del(`/items/${item.id}`);
    toast("Deleted.");
    return true;
  } catch (error) {
    toast(error.message);
    return false;
  }
}

// ---------------------------------------------------------------- one source

export function pagesOf(content) {
  const parts = content.split(/^\[Page (\d+)\][ \t]*/m);
  const pages = [];
  if (parts[0].trim()) pages.push({ page: 1, text: parts[0].trim() });
  for (let i = 1; i < parts.length; i += 2) if (parts[i + 1].trim()) pages.push({ page: Number(parts[i]), text: parts[i + 1].trim() });
  return pages;
}

export async function sourcePage({ signal, go }, id) {
  let source = await get(`/sources/${id}`, signal);
  const heading = h("h1", { tabindex: "-1" });
  const body = h("div", {});

  async function remove() {
    const yes = await confirmBox({ title: "Delete this source?", text: "Notes, slides and anything else made from it stay in your finished work.", button: "Delete" });
    if (!yes) return;
    try {
      await del(`/sources/${id}`);
      go("/");
      toast("Source deleted.");
    } catch (error) {
      toast(error.message);
    }
  }

  function read() {
    heading.textContent = source.title;
    fill(body,
      h("div", { class: "toolbar" },
        h("button", { class: "button", type: "button", onclick: () => { picked.write(new Set([id])); go("/"); } }, "Use this source"),
        h("button", { class: "button quiet", type: "button", onclick: edit }, "Edit text"),
        h("button", { class: "button quiet", type: "button", onclick: remove }, "Delete")),
      source.note && h("p", { class: "note" }, source.note),
      h("p", { class: "fine" }, "This is the text Scholar Planet reads. If something came through wrong, fix it here before you make anything."),
      pagesOf(source.content).map((p) => h("section", { class: "sheet", "aria-label": `Page ${p.page}` },
        h("p", { class: "sheet-no" }, `Page ${p.page}`), p.text.split(/\n+/).map((t) => h("p", {}, t)))));
  }

  function edit() {
    const error = errorLine();
    const title = h("input", { id: "edit-title", value: source.title, maxlength: "200", required: true });
    const text = h("textarea", { id: "edit-text", rows: "26", required: true });
    text.value = source.content;
    const save = h("button", { class: "button", type: "submit" }, "Save changes");
    fill(body, h("form", { class: "form", onsubmit: (event) => {
      event.preventDefault();
      run(save, async () => {
        source = await put(`/sources/${id}`, { title: title.value, content: text.value });
        read();
        toast("Changes saved.");
      }, error);
    } },
      h("label", { for: "edit-title" }, "Title"), title,
      h("label", { for: "edit-text" }, "Text"), h("p", { class: "fine" }, "Keep the [Page 1] marks so facts can link to the right page."), text, error,
      h("div", { class: "actions" }, save, h("button", { class: "button quiet", type: "button", onclick: read }, "Cancel"))));
    title.focus();
  }

  read();
  return { title: source.title, heading, node: h("article", { class: "page reading-page" }, h("a", { class: "back", href: "/" }, icon("back"), "Studio"), heading, body) };
}

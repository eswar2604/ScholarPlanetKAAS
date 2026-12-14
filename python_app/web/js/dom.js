// Small DOM helpers. Text always goes in as text nodes, so nothing from a source can run as markup.

export function h(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key === "style") for (const [k, v] of Object.entries(value)) node.style.setProperty(k, v);
    else if (key === "class") node.className = value;
    else if (key in node && typeof value !== "string" && key !== "list") node[key] = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  add(node, children);
  return node;
}

export function add(node, children) {
  for (const child of [children].flat(Infinity)) {
    if (child === undefined || child === null || child === false) continue;
    node.append(child instanceof Node ? child : String(child));
  }
  return node;
}

export function fill(node, ...children) {
  node.replaceChildren();
  return add(node, children);
}

export function plural(n, one, many = `${one}s`) {
  return `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;
}

export function when(iso) {
  const date = new Date(iso);
  const time = date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 864e5);
  if (days === 0) return `Today, ${time}`;
  if (days === 1) return `Yesterday, ${time}`;
  const year = date.getFullYear() === new Date().getFullYear() ? undefined : "numeric";
  return `${date.toLocaleDateString([], { day: "numeric", month: "short", year })}, ${time}`;
}

/** The same, for the middle of a sentence. */
export const whenInline = (iso) => when(iso).replace(/^(Today|Yesterday)/, (day) => day.toLowerCase());

export function clock(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function toast(message, action) {
  const box = document.getElementById("toasts");
  const close = () => node.remove();
  const node = h("div", { class: "toast" }, h("span", {}, message),
    action && h("button", { type: "button", onclick: () => { close(); action.run(); } }, action.label));
  box.append(node);
  setTimeout(close, action ? 9000 : 5000);
}

export function confirmBox({ title, text, button }) {
  return new Promise((resolve) => {
    const dialog = h("dialog", { class: "dialog", "aria-labelledby": "dialog-title" },
      h("form", { method: "dialog" },
        h("h2", { id: "dialog-title" }, title), h("p", {}, text),
        h("div", { class: "actions" },
          h("button", { class: "button danger", value: "yes" }, button),
          h("button", { class: "button quiet", value: "no", autofocus: true }, "Keep it"))));
    dialog.addEventListener("close", () => { resolve(dialog.returnValue === "yes"); dialog.remove(); });
    document.body.append(dialog);
    dialog.showModal();
  });
}

/** Runs an async action from a button: blocks double clicks and shows the error next to it. */
export async function run(button, work, errorBox) {
  if (button.getAttribute("aria-busy") === "true") return;
  button.setAttribute("aria-busy", "true");
  if (errorBox) errorBox.textContent = "";
  try {
    return await work();
  } catch (error) {
    if (errorBox) errorBox.textContent = error.message;
    else toast(error.message);
  } finally {
    button.removeAttribute("aria-busy");
  }
}

export const errorLine = () => h("p", { class: "error", role: "alert" });

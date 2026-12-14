// Entry point: session, page shell and routing.
import { h, fill, run, errorLine } from "./dom.js";
import { wordmark, orbit, sticker, icon, ANGLES } from "./art.js";
import { state, subscribe, connect, forget, call, get, post, KINDS } from "./store.js";
import { closePassage } from "./passage.js";
import { studioPage, sourcePage } from "./studio.js";
import { itemPage } from "./item.js";
import { askPage } from "./ask.js";
import { creditsPage } from "./credits.js";
import { requestsPage, enginePage, promptsPage, ledgerPage } from "./admin.js";

const root = document.getElementById("app");

const USER_ROUTES = [[/^\/$/, studioPage], [/^\/sources\/([\w-]+)$/, sourcePage], [/^\/items\/([\w-]+)$/, itemPage], [/^\/ask$/, askPage], [/^\/credits$/, creditsPage]];
const ADMIN_ROUTES = [[/^\/$/, requestsPage], [/^\/engine$/, enginePage], [/^\/prompts$/, promptsPage], [/^\/ledger$/, ledgerPage]];
const NAV = {
  user: [["/", "Studio"], ["/ask", "Ask"], ["/credits", "Credits"]],
  admin: [["/", "Requests"], ["/engine", "AI engine"], ["/prompts", "Instructions"], ["/ledger", "Ledger"]],
};

let leaving = new AbortController();
let main = null, nav = null;

function go(path, replace = false) {
  history[replace ? "replaceState" : "pushState"]({}, "", path);
  open();
}

connect({ go, onSignedOut: () => { signedOut("You were signed out. Sign in to carry on."); } });

document.addEventListener("click", (event) => {
  const link = event.target.closest?.("a[href^='/']");
  if (!link || "native" in link.dataset || link.target || event.ctrlKey || event.metaKey || event.shiftKey || event.button) return;
  event.preventDefault();
  go(link.getAttribute("href"));
});
window.addEventListener("popstate", () => open());

// ---------------------------------------------------------------- shell

function shell() {
  const pill = state.user.role === "user" && h("a", { class: "pill", href: "/credits" });
  const paint = () => { if (pill) fill(pill, h("strong", {}, state.balance === null ? "–" : state.balance.toLocaleString("en-IN")), " credits"); };
  subscribe(paint, shellLife.signal);
  paint();
  nav = h("nav", { "aria-label": "Main" }, NAV[state.user.role].map(([href, label]) => h("a", { href }, label)));
  main = h("main", { id: "main" });
  const account = h("details", { class: "account" }, h("summary", { "aria-label": `Account: ${state.user.full_name}` }, h("span", { class: "name" }, state.user.full_name),
    h("span", { class: "initials" }, state.user.full_name.split(" ").slice(-2).map((word) => word[0]).join(""))),
    h("div", {}, h("p", {}, h("strong", {}, state.user.full_name), h("span", {}, state.user.is_demo ? "Shared demo account" : state.user.email)),
      h("button", { class: "link", type: "button", onclick: signOut }, "Sign out")));
  document.addEventListener("click", (event) => { if (!account.contains(event.target)) account.open = false; }, { signal: shellLife.signal });
  fill(root, h("a", { class: "skip", href: "#main", "data-native": true }, "Skip to content"),
    h("header", { class: "top" }, h("div", { class: "top-in" }, h("a", { class: "home", href: "/", "aria-label": "Scholar Planet, home" }, wordmark()), nav, h("div", { class: "top-end" }, pill, account))), main);
}

let shellLife = new AbortController();

async function open() {
  leaving.abort();
  leaving = new AbortController();
  const { signal } = leaving;
  closePassage(false);
  if (!state.user) return loginPage();
  const path = location.pathname.replace(/(.)\/$/, "$1");
  if (!main?.isConnected) {
    shellLife.abort();
    shellLife = new AbortController();
    shell();
  }
  nav.querySelectorAll("a").forEach((a) => {
    const on = a.getAttribute("href") === path || (a.getAttribute("href") === "/" && /^\/(sources|items)\//.test(path));
    on ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current");
  });
  const slow = setTimeout(() => { if (!signal.aborted) fill(main, h("p", { class: "page fine" }, "Loading")); }, 250);
  try {
    for (const [pattern, page] of state.user.role === "admin" ? ADMIN_ROUTES : USER_ROUTES) {
      const match = path.match(pattern);
      if (!match) continue;
      const view = await page({ signal, go }, ...match.slice(1));
      if (signal.aborted) return;
      show(view);
      return;
    }
    show(problem("This page doesn't exist", "The address may be mistyped, or the page was for another account."));
  } catch (error) {
    if (signal.aborted || error.name === "AbortError" || !state.user) return;
    show(error.status === 404 ? problem("This isn't here any more", error.message) : problem("This didn't load", error.message, true));
  } finally {
    clearTimeout(slow);
  }
}

function show({ title, node, heading }) {
  document.title = `${title} | Scholar Planet`;
  fill(main, node);
  window.scrollTo(0, 0);
  heading?.focus({ preventScroll: true });
}

function problem(title, text, retry) {
  const heading = h("h1", { tabindex: "-1" }, title);
  return { title, heading, node: h("div", { class: "page problem" }, heading, h("p", {}, text),
    retry ? h("button", { class: "button", type: "button", onclick: open }, "Try again") : h("a", { class: "button", href: "/" }, state.user.role === "admin" ? "Go to requests" : "Go to the studio")) };
}

// ---------------------------------------------------------------- signing in and out

async function signOut() {
  await call("DELETE", "/session").catch(() => {});
  signedOut();
}

function signedOut(message) {
  forget();
  sessionStorage.clear();
  document.querySelectorAll("dialog[open]").forEach((d) => d.close());
  if (!message) history.replaceState({}, "", "/");
  leaving.abort();
  loginPage(message);
}

function loginPage(message) {
  shellLife.abort();
  main = null;
  document.title = "Sign in | Scholar Planet";
  const error = errorLine();
  error.textContent = message || "";
  const enter = (button, work) => run(button, async () => {
    const { user, balance } = await work();
    Object.assign(state, { user, balance });
    await open();
  }, error);
  const id = h("input", { id: "login-id", name: "username", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false" });
  const password = h("input", { id: "login-password", name: "password", type: "password", autocomplete: "current-password", required: true });
  const submit = h("button", { class: "button", type: "submit" }, "Sign in");
  const demo = (role, label) => h("button", { class: "button quiet", type: "button", onclick: (event) => enter(event.currentTarget, () => post("/session/demo", { role })) }, label);
  const scene = orbit(Object.keys(KINDS).map((kind) => ({ angle: ANGLES[kind], node: h("span", { class: "rider" }, sticker(kind)) })));
  fill(root, h("main", { class: "login" },
    h("section", { class: "login-scene" }, h("h1", {}, "Turn a chapter into notes, slides, a quiz, a video or a podcast"),
      h("p", {}, "Facts link back to the page they came from."), scene.node),
    h("section", { class: "login-form" }, h("div", {}, wordmark("planet"),
      h("form", { class: "form", onsubmit: (event) => { event.preventDefault(); enter(submit, () => post("/session", { identifier: id.value, password: password.value })); } },
        h("label", { for: "login-id" }, "ID or email"), id, h("label", { for: "login-password" }, "Password"), password, error, submit),
      state.demoLogin && h("div", { class: "demo" }, h("h2", {}, "Just looking?"), h("p", {}, "Try it with a shared demo account. Others can see what you add, so don't upload private files."),
        h("div", { class: "actions" }, demo("user", "Open as a student"), demo("admin", "Open as an admin")))))));
}

// ---------------------------------------------------------------- start

get("/session").then(({ user, balance, demo_login }) => {
  Object.assign(state, { user, balance, demoLogin: demo_login });
  open();
}).catch((error) => {
  fill(root, h("main", { class: "page problem" }, h("h1", {}, "Scholar Planet isn't answering"), h("p", {}, error.message),
    h("button", { class: "button", type: "button", onclick: () => location.reload() }, icon("next"), "Reload")));
});

// Credits: balance, asking for more, and where they went.
import { h, fill, when, whenInline, toast, run, errorLine } from "./dom.js";
import { icon } from "./art.js";
import { get, post, state, notify, KINDS } from "./store.js";

const STATUS = { pending: "Waiting for review", approved: "Approved", partial: "Partly approved", rejected: "Declined" };
const TIER_FOR = { Individual: "Just me", Academic: "School or college", Startup: "Startup", Enterprise: "Large organisation" };

export const statusTag = (status) => h("span", { class: `tag ${status}` }, STATUS[status]);
export const tierName = (tier) => TIER_FOR[tier] || tier;
export const planText = (plan) => Object.entries(plan).filter(([, n]) => n > 0)
  .map(([kind, n]) => `${n} ${{ notes: n === 1 ? "set of notes" : "sets of notes", keynotes: n === 1 ? "slide deck" : "slide decks", mcqs: n === 1 ? "quiz" : "quizzes", video: n === 1 ? "video" : "videos", podcast: n === 1 ? "podcast" : "podcasts" }[kind]}`).join(", ");

export function ledgerTable(rows, withOwner = false) {
  if (!rows.length) return h("p", { class: "fine" }, "Nothing here yet.");
  return h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Credit history" }, h("table", {},
    h("thead", {}, h("tr", {}, ["When", "What", withOwner && "Who", "Credits", "Balance after"].filter(Boolean).map((t, i) => h("th", { scope: "col", class: /Credits|Balance/.test(t) ? "num" : "" }, t)))),
    h("tbody", {}, rows.map((r) => {
      const amount = Math.abs(r.amount), out = r.txn_type === "deduction" || r.amount < 0;
      return h("tr", {}, h("td", {}, when(r.timestamp)), h("td", {}, r.description), withOwner && h("td", {}, r.owner),
        h("td", { class: `num ${out ? "" : "plus"}` }, `${out ? "−" : "+"}${amount}`), h("td", { class: "num" }, r.balance_after));
    }))));
}

export function stepper(name, value, onChange) {
  const input = h("input", { type: "number", min: "0", max: "500", value: String(value), inputmode: "numeric", "aria-label": name, onchange: () => set(Number(input.value)) });
  const set = (n) => { input.value = String(Math.min(500, Math.max(0, Math.round(n) || 0))); onChange(Number(input.value)); };
  return h("span", { class: "stepper" },
    h("button", { type: "button", "aria-label": `One less: ${name}`, onclick: () => set(Number(input.value) - 1) }, icon("minus")), input,
    h("button", { type: "button", "aria-label": `One more: ${name}`, onclick: () => set(Number(input.value) + 1) }, icon("plus")));
}

export async function creditsPage({ signal }) {
  let view = await get("/credits", signal);
  const heading = h("h1", { tabindex: "-1" }, "Credits");
  const plan = { notes: 0, keynotes: 0, mcqs: 0, video: 0, podcast: 0 };
  const balance = h("div", { class: "balance" });
  const requests = h("section", { "aria-labelledby": "requests-title" });
  const history = h("section", { "aria-labelledby": "history-title" });

  function draw() {
    state.balance = view.balance;
    notify();
    fill(balance, h("strong", {}, view.balance.toLocaleString("en-IN")), h("span", {}, "credits left"));
    fill(requests, h("h2", { id: "requests-title" }, "Your requests"), view.requests.length
      ? h("ul", { class: "plain rows requests" }, view.requests.map((r) => h("li", {},
        h("div", {}, h("strong", {}, `${r.requested_credits} credits`), h("span", {}, `${planText(r.planned_workload)}. Sent ${whenInline(r.created_at)}.`),
          r.reviewer_remarks && h("span", {}, `Reviewer: ${r.reviewer_remarks}`)),
        h("div", { class: "request-end" }, statusTag(r.status), ["approved", "partial"].includes(r.status) && h("span", {}, `${r.sanctioned_credits} added`)))))
      : h("p", { class: "fine" }, "You haven't asked for credits yet."));
    fill(history, h("h2", { id: "history-title" }, "History"), ledgerTable(view.ledger));
  }

  const total = h("output", {});
  const limit = h("p", { class: "fine" });
  const tier = h("select", { id: "tier", onchange: sum }, Object.entries(view.tiers).map(([key]) => h("option", { value: key, selected: key === "Academic" }, tierName(key))));
  function sum() {
    error.textContent = "";
    const n = view.services.reduce((all, s) => all + s.cost * plan[s.id], 0), cap = view.tiers[tier.value];
    fill(total, h("strong", {}, n.toLocaleString("en-IN")), " credits");
    limit.textContent = n > cap ? `That's over the usual limit of ${cap.toLocaleString("en-IN")} for this account type, so expect a partial approval.` : `The usual limit for this account type is ${cap.toLocaleString("en-IN")}.`;
  }

  const steppers = h("div", { class: "plan" });
  const drawSteppers = () => fill(steppers, view.services.map((s) => h("div", {}, h("span", {}, h("strong", {}, KINDS[s.id].name), h("span", { class: "fine" }, `${s.cost} credits each`)),
    stepper(KINDS[s.id].name, plan[s.id], (n) => { plan[s.id] = n; sum(); }))));
  const org = h("input", { id: "org", required: true, maxlength: "200", autocomplete: "organization" });
  const dept = h("input", { id: "dept", maxlength: "200" });
  const why = h("textarea", { id: "why", rows: "3", required: true, minlength: "10", maxlength: "2000" });
  const days = h("select", { id: "days" }, [30, 60, 90].map((d) => h("option", { value: String(d), selected: d === 60 }, `${d} days`)));
  const error = errorLine();
  const submit = h("button", { class: "button", type: "submit" }, "Send request");
  const form = h("form", { class: "form", onsubmit: (event) => {
    event.preventDefault();
    run(submit, async () => {
      await post("/credits/requests", { organization: org.value.trim(), department: dept.value.trim(), tier: tier.value, workload: plan, justification: why.value.trim(), validity_days: Number(days.value) });
      Object.keys(plan).forEach((k) => { plan[k] = 0; });
      form.reset();
      tier.value = "Academic";
      drawSteppers();
      sum();
      view = await get("/credits", signal);
      draw();
      toast("Request sent. An admin will review it.");
      requests.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }, error);
  } },
    h("h2", {}, "Request credits"), h("p", {}, "Say what you plan to make and the total adds itself up."), steppers,
    h("div", { class: "plan-total" }, "Total", total),
    h("div", { class: "pair" }, h("div", {}, h("label", { for: "org" }, "School or organisation"), org), h("div", {}, h("label", { for: "dept" }, "Department, if any"), dept)),
    h("div", { class: "pair" }, h("div", {}, h("label", { for: "tier" }, "Account type"), tier), h("div", {}, h("label", { for: "days" }, "Needed for"), days)), limit,
    h("label", { for: "why" }, "What is it for?"), why, error, submit);
  drawSteppers();
  sum();
  draw();
  return { title: "Credits", heading, node: h("div", { class: "page credits" }, h("div", { class: "credits-top" }, heading, balance), form, requests, history) };
}

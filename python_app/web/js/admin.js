// Admin: credit requests, the AI engine, writing instructions and the full ledger.
import { h, fill, when, toast, run, errorLine, confirmBox } from "./dom.js";
import { get, post, put, del, KINDS } from "./store.js";
import { ledgerTable, planText, statusTag, tierName } from "./credits.js";

export async function requestsPage({ signal }) {
  let { requests } = await get("/admin/requests", signal);
  const heading = h("h1", { tabindex: "-1" }, "Credit requests");
  const body = h("div", {});

  async function decide(id, payload, button, error, message) {
    await run(button, async () => {
      await post(`/admin/requests/${id}/decision`, payload);
      ({ requests } = await get("/admin/requests", signal));
      draw();
      toast(message);
      heading.focus();
    }, error);
  }

  function review(r) {
    const error = errorLine(), amount = h("input", { id: `amount-${r.id}`, type: "number", min: "1", max: String(r.requested_credits), value: String(Math.min(r.requested_credits, r.policy.cap)) });
    const remark = h("input", { id: `remark-${r.id}`, maxlength: "1000" });
    const all = h("button", { class: "button", type: "button", onclick: () => decide(r.id, { decision: "approved", remarks: remark.value, validity_days: r.validity_days }, all, error, `${r.requested_credits} credits added.`) }, `Approve ${r.requested_credits}`);
    const some = h("button", { class: "button quiet", type: "button", onclick: () => decide(r.id, { decision: "partial", credits: Number(amount.value), remarks: remark.value, validity_days: r.validity_days }, some, error, `${amount.value} credits added.`) }, "Approve this amount");
    const none = h("button", { class: "button quiet", type: "button", onclick: () => {
      if (!remark.value.trim()) { error.textContent = "Write a short note so they know why it was declined."; remark.focus(); return; }
      decide(r.id, { decision: "rejected", remarks: remark.value, validity_days: r.validity_days }, none, error, "Request declined.");
    } }, "Decline");
    return h("article", { class: "review", "aria-label": `Request from ${r.applicant_name}` },
      h("div", { class: "review-head" }, h("div", {}, h("h3", {}, r.applicant_name), h("p", {}, [r.department, r.organization].filter(Boolean).join(", "))),
        h("p", { class: "ask-amount" }, h("strong", {}, r.requested_credits.toLocaleString("en-IN")), " credits")),
      h("p", { class: "reason" }, r.justification),
      h("dl", { class: "facts" }, [["Plans to make", planText(r.planned_workload)], ["Account type", tierName(r.tier)], ["Needed for", `${r.validity_days} days`], ["Sent", when(r.created_at)], ["Limit check", r.policy.message]]
        .map(([k, v]) => h("div", {}, h("dt", {}, k), h("dd", { class: k === "Limit check" ? `risk-${r.policy.level.toLowerCase()}` : "" }, v)))),
      h("label", { for: remark.id }, "Note to the applicant"), remark, error,
      h("div", { class: "decide" }, all, none, h("span", { class: "part" }, h("label", { for: amount.id }, "Or part of it"), amount, some)));
  }

  function draw() {
    const waiting = requests.filter((r) => r.status === "pending"), done = requests.filter((r) => r.status !== "pending");
    fill(body, waiting.length ? waiting.map(review) : h("p", {}, "No requests are waiting."),
      done.length > 0 && [h("h2", {}, "Reviewed"), h("ul", { class: "plain rows requests" }, done.map((r) => h("li", {},
        h("div", {}, h("strong", {}, `${r.applicant_name}, ${r.organization}`), h("span", {}, `Asked for ${r.requested_credits}. ${planText(r.planned_workload)}.`), r.reviewer_remarks && h("span", {}, r.reviewer_remarks)),
        h("div", { class: "request-end" }, statusTag(r.status), r.status !== "rejected" && h("span", {}, `${r.sanctioned_credits} added`)))))]);
  }
  draw();
  return { title: "Credit requests", heading, node: h("div", { class: "page admin" }, heading, body) };
}

const locked = () => h("p", { class: "note" }, "You're signed in with the demo admin account, so you can look at these settings but not change them.");

export async function enginePage({ signal }) {
  let view = await get("/admin/engine", signal);
  const heading = h("h1", { tabindex: "-1" }, "AI engine");
  const error = errorLine(), result = h("div", { role: "status" });
  const provider = h("select", { id: "provider", disabled: !view.can_edit, onchange: () => { endpoint.value = provider.value === "ollama" ? view.default_endpoint : ""; layout(); } },
    Object.entries(view.providers).map(([id, name]) => h("option", { value: id, selected: id === view.provider }, name)));
  const endpoint = h("input", { id: "endpoint", type: "url", value: view.provider === "google-ai" ? "" : view.endpoint, disabled: !view.can_edit });
  const model = h("input", { id: "model", value: view.model, required: true, disabled: !view.can_edit, list: "models", autocomplete: "off" });
  const models = h("datalist", { id: "models" });
  const key = h("input", { id: "key", type: "password", autocomplete: "new-password", disabled: !view.can_edit });
  const place = h("div", {}, h("label", { for: "endpoint" }, "Server address"), endpoint);
  const keyHelp = h("p", { class: "fine" });
  const keyField = h("div", {}, h("label", { for: "key" }, "API key"), key, keyHelp);
  const values = () => ({ provider: provider.value, endpoint: endpoint.value, model: model.value, api_key: key.value || null });
  const save = h("button", { class: "button", type: "submit" }, "Save engine");
  const test = h("button", { class: "button quiet", type: "button", onclick: () => run(test, async () => {
    fill(result);
    const r = await post("/admin/engine/test", values());
    fill(models, r.models.map((m) => h("option", { value: m })));
    fill(result, h("p", { class: r.ok ? "good" : "error" }, r.message), r.models.length > 0 && h("div", { class: "models" }, r.models.slice(0, 24).map((m) =>
      h("button", { class: "chip", type: "button", onclick: () => { model.value = m; } }, m))));
  }, error) }, "Test connection");

  function layout() {
    place.hidden = provider.value === "google-ai";
    keyField.hidden = provider.value === "ollama";
    const saved = view.has_key && provider.value === view.provider;
    keyHelp.textContent = saved ? "A key is saved. Leave this empty to keep it. It is never shown again." : provider.value === "google-ai" ? "Create one in Google AI Studio." : "Leave this empty if the server doesn't need one.";
  }
  layout();
  return { title: "AI engine", heading, node: h("div", { class: "page admin" }, heading, h("p", {}, "The language model that writes notes, quizzes, scripts and answers for everyone."), !view.can_edit && locked(),
    h("form", { class: "form narrow", onsubmit: (event) => {
      event.preventDefault();
      run(save, async () => { view = await put("/admin/engine", values()); key.value = ""; layout(); toast("Engine saved."); }, error);
    } },
      h("label", { for: "provider" }, "Provider"), provider, place, h("label", { for: "model" }, "Model"), model, models, keyField, result, error,
      view.can_edit && h("div", { class: "actions" }, save, test))) };
}

export async function promptsPage({ signal }) {
  let view = await get("/admin/prompts", signal);
  const heading = h("h1", { tabindex: "-1" }, "Writing instructions");
  const body = h("div", {});

  function block(p) {
    const error = errorLine(), off = !view.can_edit;
    const system = h("textarea", { id: `system-${p.service_type}`, rows: "4", disabled: off }), user = h("textarea", { id: `user-${p.service_type}`, rows: "8", disabled: off });
    system.value = p.system_prompt;
    user.value = p.user_template;
    const heat = h("input", { id: `heat-${p.service_type}`, type: "number", min: "0", max: "1", step: "0.05", value: String(p.temperature), disabled: off });
    const save = h("button", { class: "button", type: "submit" }, "Save instructions");
    const reset = h("button", { class: "button quiet", type: "button", onclick: async () => {
      if (await confirmBox({ title: "Go back to the original instructions?", text: "Your edits to this one will be lost.", button: "Use the original" }))
        run(reset, async () => { view = await del(`/admin/prompts/${p.service_type}`); draw(p.service_type); toast("Original instructions restored."); }, error);
    } }, "Use the original");
    return h("details", { class: "prompt", "data-kind": p.service_type }, h("summary", {}, h("strong", {}, KINDS[p.service_type].name), h("span", {}, p.is_default ? "Original" : "Edited")),
      h("form", { class: "form", onsubmit: (event) => {
        event.preventDefault();
        run(save, async () => { view = await put(`/admin/prompts/${p.service_type}`, { system_prompt: system.value, user_template: user.value, temperature: Number(heat.value) }); draw(p.service_type); toast("Instructions saved."); }, error);
      } },
        h("label", { for: system.id }, "Who the writer is"), system,
        h("label", { for: user.id }, "What to write"), h("p", { class: "fine" }, "{sources} is replaced with the study material."), user,
        h("label", { for: heat.id }, "Variety, from 0 (steady) to 1 (loose)"), heat, error,
        view.can_edit && h("div", { class: "actions" }, save, !p.is_default && reset)));
  }

  function draw(open) {
    const order = Object.keys(KINDS);
    fill(body, [...view.prompts].sort((a, b) => order.indexOf(a.service_type) - order.indexOf(b.service_type)).map(block));
    if (open) body.querySelector(`[data-kind="${open}"]`).open = true;
  }
  draw();
  return { title: "Writing instructions", heading, node: h("div", { class: "page admin" }, heading, h("p", {}, "How each kind of study material is written. Facts are still checked against the source, whatever you change here."), !view.can_edit && locked(), body) };
}

export async function ledgerPage({ signal }) {
  const { ledger } = await get("/admin/ledger", signal);
  const heading = h("h1", { tabindex: "-1" }, "Ledger");
  return { title: "Ledger", heading, node: h("div", { class: "page admin" }, heading, h("p", {}, "Every credit added and spent, newest first."), ledgerTable(ledger, true)) };
}

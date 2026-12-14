// Server calls, the signed-in person, and work in progress. Pages read from here.
import { toast } from "./dom.js";

export const state = { user: null, demoLogin: false, balance: null, jobs: [], failed: [] };
const listeners = new Set();

export function subscribe(listener, signal) {
  listeners.add(listener);
  signal?.addEventListener("abort", () => listeners.delete(listener));
}

export function notify() {
  for (const listener of [...listeners]) listener();
}

let onSignedOut = () => {};
let go = () => {};
export function connect(hooks) {
  ({ onSignedOut, go } = hooks);
}

export async function call(method, path, body, signal) {
  const options = { method, signal, headers: {} };
  if (body instanceof FormData) options.body = body;
  else if (body !== undefined) {
    options.body = JSON.stringify(body);
    options.headers["Content-Type"] = "application/json";
  }
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch (error) {
    if (error.name === "AbortError") throw error;
    throw new Error("Can't reach Scholar Planet. Check your connection and try again.");
  }
  const data = await response.json().catch(() => ({}));
  if (response.ok) return data;
  if (response.status === 401 && state.user) onSignedOut();
  const error = new Error(typeof data.detail === "string" ? data.detail
    : response.status === 413 ? "This file is too large to upload."
      : "Something went wrong on the server. Try again.");
  error.status = response.status;
  throw error;
}

export const get = (path, signal) => call("GET", path, undefined, signal);
export const post = (path, body, signal) => call("POST", path, body, signal);
export const put = (path, body) => call("PUT", path, body);
export const del = (path) => call("DELETE", path);

// ---------------------------------------------------------------- what can be made

export const KINDS = {
  notes: { name: "Study notes", short: "Notes", ready: "Your notes are ready.", open: "Open notes", wait: "about half a minute" },
  keynotes: { name: "Slide deck", short: "Slides", ready: "Your slides are ready.", open: "Open slides", wait: "about a minute" },
  mcqs: { name: "Quiz", short: "Quiz", ready: "Your quiz is ready.", open: "Open quiz", wait: "about a minute" },
  video: { name: "Explainer video", short: "Video", ready: "Your video is ready.", open: "Open video", wait: "two or three minutes" },
  podcast: { name: "Podcast", short: "Podcast", ready: "Your podcast is ready.", open: "Open podcast", wait: "about two minutes" },
};

// ---------------------------------------------------------------- jobs

let timer = null;

export function setJobs(jobs) {
  state.jobs = jobs;
  notify();
  if (jobs.length && !timer) timer = setTimeout(poll, 900);
}

export async function startJob(kind, sourceIds) {
  const job = await post("/jobs", { kind, source_ids: sourceIds });
  state.failed = [];
  setJobs([...state.jobs, job]);
}

async function poll() {
  timer = null;
  const updates = await Promise.all(state.jobs.map((job) => get(`/jobs/${job.id}`).catch((e) => (e.status === 404 ? null : job))));
  if (!state.user) return;
  const ended = updates.filter((j) => j && (j.status === "done" || j.status === "failed"));
  for (const job of ended) {
    if (job.status === "done") {
      toast(KINDS[job.kind].ready, { label: KINDS[job.kind].open, run: () => go(`/items/${job.artifact_id}`) });
    } else state.failed.push(job);
  }
  state.finished = ended.length ? ended : state.finished;
  setJobs(updates.filter((j) => j && (j.status === "queued" || j.status === "running")));
}

export function forget() {
  clearTimeout(timer);
  timer = null;
  Object.assign(state, { user: null, balance: null, jobs: [], failed: [], finished: null });
}

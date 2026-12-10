"use strict";

const $ = (id) => document.getElementById(id);
const messages = $("messages");
const composer = $("composer");
const prompt = $("prompt");
const workspace = $("workspace");
const dialog = $("dialog");
const userTheme = window.matchMedia("(prefers-color-scheme: dark)");
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
const desktop = window.matchMedia("(min-width: 1100px)");
const mobile = window.matchMedia("(max-width: 767px)");

const stages = {
  planner: ["Planner", "Interprets the question", "plan"],
  researcher: ["Researcher", "Searches and gathers evidence", "search"],
  evaluator: ["Evaluator", "Checks relevance and coverage", "scale"],
  responder: ["Responder", "Writes findings with citations", "write"],
  error_handler: ["Error handler", "Explains what happened", "alert"],
};
const toolIcons = {web_search: "globe", document_retrieval: "file", summarizer: "note"};
const currentThreadKey = "research-desk-thread";
const themeKey = "research-desk-theme";

function newId() {
  return Array.from(crypto.getRandomValues(new Uint8Array(12)), (value) => value.toString(16).padStart(2, "0")).join("");
}

let thread = localStorage.getItem(currentThreadKey) || newId();
let threads = [];
let history = [];
let pending = null;
let loadId = 0;
let currentTopic = "";
let runStatus = "ready";
let drawer = null;
let drawerOpener = null;
let toastTimer;
const nodes = new Map();
const tools = new Map();

function el(tag, className = "", value = null) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== null) element.textContent = value;
  return element;
}

function icon(name) {
  const namespace = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(namespace, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(namespace, "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}

function button(label, style, iconName = null, visible = true) {
  const control = el("button", style, visible ? label : null);
  control.type = "button";
  if (!visible) control.setAttribute("aria-label", label);
  if (iconName) control.prepend(icon(iconName));
  return control;
}

function toast(message) {
  clearTimeout(toastTimer);
  $("toast").textContent = message;
  $("toast").hidden = false;
  toastTimer = setTimeout(() => { $("toast").hidden = true; }, 3800);
}

async function responseBody(response) {
  if (!response.headers.get("content-type")?.includes("application/json")) return null;
  return response.json().catch(() => null);
}

async function requestError(response) {
  const payload = await responseBody(response);
  const message = response.status === 401
    ? "Sign in to the preview again, then retry."
    : "Couldn’t reach the research service. Please try again.";
  const error = new Error(payload?.error?.message || message);
  error.code = payload?.error?.code;
  return error;
}

async function api(path, options) {
  const response = await fetch("/api" + path, options);
  if (!response.ok) throw await requestError(response);
  const body = await responseBody(response);
  if (!body) throw new Error("The research service returned an unexpected response. Please try again.");
  return body;
}

function jsonRequest(method, body) {
  return {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)};
}

function applyTheme(choice) {
  const theme = ["light", "dark", "system"].includes(choice) ? choice : "system";
  document.documentElement.dataset.theme = theme === "system" ? (userTheme.matches ? "dark" : "light") : theme;
  document.querySelectorAll("[data-theme-option]").forEach((control) => {
    control.setAttribute("aria-pressed", String(control.dataset.themeOption === theme));
  });
  localStorage.setItem(themeKey, theme);
}
applyTheme(localStorage.getItem(themeKey) || "system");
userTheme.addEventListener("change", () => applyTheme(localStorage.getItem(themeKey)));
document.querySelectorAll("[data-theme-option]").forEach((control) => {
  control.addEventListener("click", () => applyTheme(control.dataset.themeOption));
});

function setDrawer(next, opener = null) {
  const restoreFocus = !next && drawer ? drawerOpener : null;
  drawer = next;
  drawerOpener = opener;
  workspace.classList.toggle("sidebar-open", drawer === "sidebar");
  workspace.classList.toggle("activity-open", drawer === "activity");
  $("scrim").hidden = !drawer;
  $("main-panel").inert = Boolean(drawer);
  $("sidebar").inert = drawer === "activity";
  $("activity").inert = drawer === "sidebar";
  $("open-sidebar").setAttribute("aria-expanded", String(drawer === "sidebar"));
  $("open-activity").setAttribute("aria-expanded", String(drawer === "activity" || (desktop.matches && !workspace.classList.contains("activity-collapsed"))));
  if (drawer) $(drawer === "sidebar" ? "close-sidebar" : "close-activity").focus();
  else if (restoreFocus?.getClientRects().length) restoreFocus.focus();
}
$("open-sidebar").addEventListener("click", (event) => setDrawer("sidebar", event.currentTarget));
$("close-sidebar").addEventListener("click", () => setDrawer(null));
$("scrim").addEventListener("click", () => setDrawer(null));
$("open-activity").addEventListener("click", (event) => {
  if (desktop.matches) {
    workspace.classList.remove("activity-collapsed");
    setDrawer(null);
    $("close-activity").focus();
  } else {
    setDrawer("activity", event.currentTarget);
  }
});
$("close-activity").addEventListener("click", () => {
  if (desktop.matches) {
    workspace.classList.add("activity-collapsed");
    setDrawer(null);
    $("open-activity").focus();
  } else {
    setDrawer(null);
  }
});
[desktop, mobile].forEach((query) => query.addEventListener("change", () => setDrawer(null)));
window.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && drawer && !dialog.open) setDrawer(null);
});
setDrawer(null);

function threadLabel() {
  return threads.find((item) => item.id === thread)?.title || (currentTopic || "New research");
}

function drawThreads() {
  $("thread-title").textContent = threadLabel();
  const list = $("threads");
  list.replaceChildren();
  if (!threads.length) list.append(el("p", "empty-history", "No research sessions yet"));
  for (const item of threads) {
    const row = el("div", "thread-row" + (item.id === thread ? " active" : ""));
    const open = button("Open " + item.title, "thread-open", "chat", false);
    open.append(el("span", "", item.title));
    open.title = item.title;
    open.disabled = Boolean(pending);
    if (item.id === thread) open.setAttribute("aria-current", "true");
    open.addEventListener("click", () => {
      setDrawer(null);
      switchThread(item.id).catch((error) => toast(error.message));
    });
    const manage = button("Manage " + item.title, "icon-button", "more", false);
    manage.title = "Rename or delete";
    manage.disabled = Boolean(pending);
    manage.addEventListener("click", () => manageThread(item));
    row.append(open, manage);
    list.append(row);
  }
}

async function refreshThreads() {
  threads = (await api("/threads")).threads;
  drawThreads();
}

function setTopic(topic) {
  currentTopic = topic || "";
  $("current-topic").textContent = currentTopic || "No active topic";
  $("current-topic").classList.toggle("inactive", !currentTopic);
  $("thread-title").textContent = threadLabel();
}

function drawTimeline() {
  const openPlan = Boolean($("timeline").querySelector("details[open]"));
  const timeline = $("timeline");
  timeline.replaceChildren();
  for (const [name, [label, description, glyph]] of Object.entries(stages)) {
    const node = nodes.get(name);
    if (name === "error_handler" && !node) continue;
    const state = node?.status || (["completed", "failed"].includes(runStatus) ? "skipped" : "waiting");
    const row = el("li", "timeline-item " + state);
    row.dataset.node = name;
    const marker = el("span", "node-icon");
    marker.append(icon(glyph));
    const meta = el("div", "node-meta");
    const title = el("div", "node-title");
    const status = state[0].toUpperCase() + state.slice(1);
    const duration = node?.duration_ms;
    const badge = el("span", "node-status", duration === undefined ? status : status + " · " + duration + " ms");
    title.append(el("strong", "", label), badge);
    let detail = description;
    if (name === "planner" && node?.reused_evidence) detail = "Reused the previous turn’s evidence";
    if (name === "researcher" && node?.attempt > 1) detail = "Attempt " + node.attempt + " of 3";
    if (name === "evaluator" && typeof node?.sufficient === "boolean") {
      detail = node.sufficient ? "Evidence is sufficient" : "More evidence needed";
    }
    meta.append(title, el("span", "node-description", detail));
    if (name === "planner" && node?.questions?.length) {
      const plan = el("details", "plan-questions");
      plan.open = openPlan;
      plan.append(el("summary", "", "Research plan"));
      const items = el("ul");
      node.questions.forEach((question) => items.append(el("li", "", question)));
      plan.append(items);
      meta.append(plan);
    }
    row.append(marker, meta);
    timeline.append(row);
  }
  const run = $("run-status");
  const label = {ready: "Ready", running: "In progress", completed: "Complete", failed: "Needs attention", stopped: "Stopped"}[runStatus];
  run.className = "run-status " + runStatus;
  run.replaceChildren(el("span"), document.createTextNode(label));
}

function drawTools() {
  const list = $("tool-list");
  const open = new Set(Array.from(list.querySelectorAll("details[open]"), (item) => item.dataset.call));
  list.replaceChildren();
  $("tool-panel").hidden = !tools.size;
  for (const call of tools.values()) {
    const row = el("li");
    const detail = el("details");
    detail.dataset.call = call.id;
    detail.open = open.has(call.id);
    const summary = el("summary", "", call.tool);
    const count = call.status === "running" ? "Running…" : call.status === "failed" ? "Failed" : call.hits + " hits";
    summary.append(el("span", "tool-count", count));
    const params = Object.entries(call.params || {}).map(([key, value]) => key + " = " + value).join(" · ");
    detail.append(summary, el("p", "", params));
    if (call.origins?.length) detail.append(el("p", "", call.origins.join(" · ")));
    if (call.duration_ms !== undefined) detail.append(el("p", "", call.duration_ms + " ms"));
    row.append(detail);
    list.append(row);
  }
}

function resetActivity(trace = [], topic = "", error = null) {
  nodes.clear();
  tools.clear();
  trace.forEach((item) => {
    nodes.set(item.node, item);
    (item.tools || []).forEach((call) => tools.set(call.id, call));
  });
  runStatus = trace.length ? (error ? "failed" : "completed") : (error ? "failed" : "ready");
  setTopic(topic);
  drawTimeline();
  drawTools();
}

function safeURL(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url : null;
  } catch {
    return null;
  }
}

// Rendering uses text nodes for all content, including evidence from external search.
function inline(target, text, citations) {
  const tokens = /\\([\\^*_{}\[\]<>])|\*\*([^*\n]+)\*\*|\[(\d+)\]/g;
  let start = 0;
  for (const match of text.matchAll(tokens)) {
    target.append(document.createTextNode(text.slice(start, match.index)));
    if (match[1]) {
      target.append(document.createTextNode(match[1]));
    } else if (match[2]) {
      const strong = el("strong");
      inline(strong, match[2], []);
      target.append(strong);
    } else if (citations[Number(match[3]) - 1]) {
      const citation = button(match[3], "citation");
      citation.setAttribute("aria-label", "Show source " + match[3]);
      citation.addEventListener("click", () => {
        citations.forEach((card) => card.classList.remove("highlight"));
        const source = citations[Number(match[3]) - 1];
        source.classList.add("highlight");
        source.focus({preventScroll: true});
        source.scrollIntoView({behavior: reducedMotion.matches ? "auto" : "smooth", block: "nearest"});
      });
      target.append(citation);
    } else {
      target.append(document.createTextNode(match[0]));
    }
    start = match.index + match[0].length;
  }
  target.append(document.createTextNode(text.slice(start)));
}

function renderMarkdown(target, text, citations = []) {
  target.replaceChildren();
  let list = null;
  for (const line of text.split("\n")) {
    const heading = /^(#{1,3}) (.+)$/.exec(line);
    const item = /^([-*]|\d+\.) (.+)$/.exec(line);
    if (item) {
      const tag = item[1].endsWith(".") ? "OL" : "UL";
      if (list?.tagName !== tag) {
        list = el(tag);
        target.append(list);
      }
      const entry = el("li");
      inline(entry, item[2], citations);
      list.append(entry);
    } else {
      list = null;
      if (!line.trim()) continue;
      const node = el(heading ? "h" + (Math.max(2, heading[1].length)) : "p");
      inline(node, heading ? heading[2] : line, citations);
      target.append(node);
    }
  }
}

function sourceCard(source, index) {
  const item = el("li", "source-card");
  item.tabIndex = -1;
  item.setAttribute("aria-label", "Source " + (index + 1) + ", " + source.title);
  const url = source.url && safeURL(source.url);
  const body = el("div", "source-body");
  const title = el(url ? "a" : "span", "source-title", source.title);
  if (url) {
    title.href = url.href;
    title.target = "_blank";
    title.rel = "noopener noreferrer";
    title.append(icon("diagonal"));
  }
  const meta = el("p", "source-meta");
  const origin = source.origin === "mock_web" ? "Offline web" : source.origin === "tavily" ? "Tavily" : "Document";
  meta.append(icon(toolIcons[source.tool] || "file"), document.createTextNode((url?.hostname || source.reference || "Source") + " · " + origin));
  meta.title = source.tool;
  const relevance = el("progress", "relevance");
  relevance.max = 100;
  relevance.value = Math.round((source.score || 0) * 100);
  relevance.setAttribute("aria-label", "Relevance " + relevance.value + "%");
  relevance.title = "Relevance " + relevance.value + "%";
  body.append(title, meta, relevance);
  item.append(el("span", "source-number", String(index + 1)), body);
  return item;
}

function renderUser(text) {
  const bubble = el("p", "bubble", text.trim() ? text : "Empty question");
  if (!text.trim()) bubble.classList.add("empty");
  messages.append(bubble);
}

function answerShell(error = false) {
  const card = el("article", "answer-card" + (error ? " error-card" : ""));
  const header = el("div", "answer-header");
  const avatar = el("span", "answer-avatar");
  avatar.append(icon(error ? "alert" : "orbit"));
  header.append(avatar, el("span", "", error ? "Research couldn’t finish" : "Research Assistant"));
  const content = el("div", "answer-content");
  card.append(header, content);
  return {card, header, content};
}

function markdownAnswer(item) {
  let text = item.content;
  if (item.sources?.length) {
    text += "\n\n## Sources\n" + item.sources.map((source, index) => (
      (index + 1) + ". " + source.title + " — " + (source.url || source.reference) + " (" + source.tool + ")"
    )).join("\n");
  }
  return text;
}

async function copy(text, message) {
  try {
    await navigator.clipboard.writeText(text);
    toast(message);
  } catch {
    toast("Copy is unavailable. You can select the text or export the session.");
  }
}

function renderAssistant(item, question) {
  const {card, header, content} = answerShell(Boolean(item.error));
  const result = item.sources || [];
  const cards = result.map(sourceCard);
  if (item.error) {
    content.append(el("p", "", item.content));
    const retry = button("Retry", "retry-button", "retry");
    retry.addEventListener("click", () => {
      if (pending) return;
      if (["invalid_input", "clarification_needed", "no_results", "validation_error"].includes(item.error.code)) {
        prompt.value = question;
        resizePrompt();
        prompt.focus();
      } else {
        send(question);
      }
    });
    card.append(retry);
  } else {
    const copyButton = button("Copy answer", "icon-button", "copy", false);
    copyButton.title = "Copy answer";
    copyButton.addEventListener("click", () => copy(markdownAnswer(item), "Answer copied"));
    header.append(copyButton);
    renderMarkdown(content, item.content, cards);
  }
  if (cards.length) {
    const section = el("section", "source-section");
    const list = el("ol", "sources");
    list.append(...cards);
    section.append(el("h3", "", "Sources"), list);
    card.append(section);
  }
  (item.warnings || []).forEach((warning) => card.append(el("p", "answer-warning", warning)));
  messages.append(card);
}

function revealMessages(show) {
  $("welcome").hidden = show;
  messages.hidden = !show;
}

function scrollConversation(force = false) {
  const scroller = $("conversation");
  if (force || scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight < 160) {
    scroller.scrollTop = scroller.scrollHeight;
  }
}

function drawHistory(items) {
  history = items;
  messages.replaceChildren();
  let previousQuestion = "";
  items.forEach((item) => {
    if (item.role === "user") {
      previousQuestion = item.content;
      renderUser(item.content);
    } else {
      renderAssistant(item, previousQuestion);
    }
  });
  revealMessages(Boolean(items.length));
  $("export").disabled = !items.length;
  scrollConversation(true);
}

async function switchThread(id) {
  if (pending) return;
  const requestId = ++loadId;
  thread = id;
  localStorage.setItem(currentThreadKey, id);
  drawHistory([]);
  resetActivity();
  drawThreads();
  const restored = await api("/history/" + encodeURIComponent(id));
  if (loadId !== requestId || pending) return;
  drawHistory(restored.messages);
  const last = restored.messages.filter((item) => item.role === "assistant").at(-1);
  resetActivity(last?.trace, restored.topic, last?.error);
}

$("new-thread").addEventListener("click", () => {
  if (pending) return;
  setDrawer(null);
  switchThread(newId()).catch((error) => toast(error.message));
  prompt.value = "";
  resizePrompt();
  prompt.focus();
});

function showDialog(title, body) {
  $("dialog-title").textContent = title;
  $("dialog-body").replaceChildren(body);
  if (!dialog.open) dialog.showModal();
}
$("close-dialog").addEventListener("click", () => dialog.close());

function manageThread(item) {
  const form = el("form");
  const label = el("label", "", "Session name");
  label.htmlFor = "rename-field";
  const input = el("input");
  input.id = "rename-field";
  input.value = item.title;
  input.maxLength = 100;
  input.required = true;
  const actions = el("div", "dialog-actions");
  const rename = button("Save name", "primary-button");
  rename.type = "submit";
  const remove = button("Delete session", "secondary-button", "trash");
  remove.addEventListener("click", () => confirmDelete(item));
  actions.append(remove, rename);
  form.append(label, input, actions);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!input.value.trim()) {
      input.focus();
      return;
    }
    rename.disabled = true;
    try {
      await api("/threads/" + item.id, jsonRequest("PATCH", {title: input.value.trim()}));
      dialog.close();
      await refreshThreads();
      toast("Session renamed");
    } catch (error) {
      toast(error.message);
    } finally {
      rename.disabled = false;
    }
  });
  showDialog("Manage session", form);
  input.focus();
  input.select();
}

function confirmDelete(item) {
  const body = el("div");
  const actions = el("div", "dialog-actions");
  const cancel = button("Cancel", "secondary-button");
  cancel.addEventListener("click", () => manageThread(item));
  const remove = button("Delete session", "danger-button");
  remove.addEventListener("click", async () => {
    remove.disabled = true;
    try {
      await api("/threads/" + item.id, {method: "DELETE"});
      dialog.close();
      if (item.id === thread) await switchThread(newId());
      await refreshThreads();
      toast("Session deleted");
    } catch (error) {
      toast(error.message);
    } finally {
      remove.disabled = false;
    }
  });
  actions.append(cancel, remove);
  body.append(el("p", "dialog-body-text", "Delete “" + item.title + "” and its messages?"), actions);
  showDialog("Delete session", body);
  cancel.focus();
}

$("show-graph").addEventListener("click", async () => {
  const body = el("div");
  const flow = el("div", "graph-steps");
  ["Planner", "Researcher", "Evaluator", "Responder"].forEach((stage, index) => {
    if (index) flow.append(icon("chevron"));
    flow.append(el("span", "graph-step", stage));
  });
  const conditions = el("ul", "graph-conditions");
  [
    "Planner → Error handler for invalid or unclear input. A follow-up with relevant saved evidence can go straight to Responder.",
    "Researcher → Evaluator after retrieval. Tool failures can trigger up to two retries.",
    "Evaluator → Responder when the evidence covers the question. Insufficient evidence triggers a revised search or a friendly error.",
  ].forEach((line) => conditions.append(el("li", "", line)));
  body.append(flow, conditions);
  showDialog("Research workflow", body);
  try {
    const {mermaid} = await api("/graph");
    const details = el("details", "graph-details");
    const copyGraph = button("Copy Mermaid", "secondary-button", "copy");
    copyGraph.addEventListener("click", () => copy(mermaid, "Mermaid copied"));
    details.append(el("summary", "", "Mermaid diagram"), el("pre", "", mermaid), copyGraph);
    body.append(details);
  } catch (error) {
    body.append(el("p", "answer-warning", error.message));
  }
});

$("export").addEventListener("click", () => {
  const lines = ["# " + threadLabel()];
  history.forEach((item) => lines.push("## " + (item.role === "user" ? "You" : "Research Assistant"), markdownAnswer(item)));
  const file = URL.createObjectURL(new Blob([lines.join("\n\n") + "\n"], {type: "text/markdown;charset=utf-8"}));
  const anchor = el("a");
  anchor.href = file;
  anchor.download = "research-" + thread + ".md";
  document.body.append(anchor);
  anchor.click();
  anchor.remove();
  setTimeout(() => URL.revokeObjectURL(file), 500);
  toast("Session exported");
});

function resizePrompt() {
  prompt.style.height = "auto";
  prompt.style.height = Math.min(prompt.scrollHeight, 148) + "px";
}

function setBusy(busy) {
  prompt.disabled = busy;
  $("new-thread").disabled = busy;
  document.querySelectorAll(".suggestion").forEach((control) => { control.disabled = busy; });
  $("send").setAttribute("aria-label", busy ? "Stop response" : "Send message");
  $("send").title = busy ? "Stop response" : "Send message";
  $("send").replaceChildren(icon(busy ? "stop" : "up"));
  drawThreads();
}

async function readEvents(response, onEvent) {
  if (!response.ok || !response.headers.get("content-type")?.includes("text/event-stream")) {
    throw await requestError(response);
  }
  const reader = response.body.getReader();
  const decode = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      const {done, value} = await reader.read();
      buffer += decode.decode(value, {stream: !done});
      const packets = buffer.split("\n\n");
      buffer = packets.pop();
      for (const packet of packets) {
        const data = packet.split("\n").filter((line) => line.startsWith("data: ")).map((line) => line.slice(6));
        if (data.length) onEvent(JSON.parse(data.join("\n")));
      }
      if (done) return;
    }
  } finally {
    reader.releaseLock();
  }
}

function onActivity(event) {
  if (event.type === "tool_call") {
    tools.set(event.id, event);
    drawTools();
  } else if (event.type === "node_start" || event.type === "node_end") {
    nodes.set(event.node, event);
    if (event.topic) setTopic(event.topic);
    drawTimeline();
  }
}

async function send(question) {
  if (pending) return;
  pending = new AbortController();
  const controller = pending;
  loadId += 1;
  localStorage.setItem(currentThreadKey, thread);
  prompt.value = "";
  resizePrompt();
  setBusy(true);
  revealMessages(true);
  renderUser(question);
  const placeholder = answerShell();
  const dots = el("div", "loading-dots");
  dots.setAttribute("aria-label", "Research in progress");
  dots.append(el("span"), el("span"), el("span"));
  placeholder.content.append(dots);
  messages.append(placeholder.card);
  resetActivity([], currentTopic);
  runStatus = "running";
  drawTimeline();
  scrollConversation(true);
  $("announcement").textContent = "Research started";
  let result;
  let tokens = "";
  let frame;
  try {
    const response = await fetch("/api/chat/stream", {
      ...jsonRequest("POST", {thread_id: thread, message: question}),
      signal: controller.signal,
    });
    await readEvents(response, (event) => {
      if (event.type === "done") {
        result = {role: "assistant", content: event.answer, ...event};
      } else if (event.type === "token") {
        tokens += event.text;
        if (!frame) frame = requestAnimationFrame(() => {
          frame = null;
          renderMarkdown(placeholder.content, tokens);
          scrollConversation();
        });
      } else {
        onActivity(event);
      }
    });
    if (!result) throw new Error("The research stream ended early. Try again.");
    history.push({role: "user", content: question}, result);
    resetActivity(result.trace, result.topic, result.error);
    $("export").disabled = false;
    refreshThreads().catch((error) => toast(error.message));
  } catch (error) {
    if (controller.signal.aborted) {
      runStatus = "stopped";
      drawTimeline();
      result = {role: "assistant", content: "You stopped the live response. Open this session again to see the saved answer."};
      refreshThreads().catch(() => {});
      toast("Live response stopped");
    } else {
      runStatus = "failed";
      drawTimeline();
      result = {
        role: "assistant", content: error.message || "Couldn’t reach the research service. Try again.",
        error: {code: error.code || "network_error"},
      };
    }
  } finally {
    if (frame) cancelAnimationFrame(frame);
    placeholder.card.remove();
    renderAssistant(result, question);
    pending = null;
    setBusy(false);
    scrollConversation();
    $("announcement").textContent = controller.signal.aborted ? "Response stopped" : result.error ? result.content : "Research complete";
    if (!drawer && !dialog.open) prompt.focus({preventScroll: true});
  }
}

prompt.addEventListener("input", resizePrompt);
prompt.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    composer.requestSubmit();
  }
});
composer.addEventListener("submit", (event) => {
  event.preventDefault();
  if (pending) pending.abort();
  else send(prompt.value);
});
document.querySelectorAll("[data-prompt]").forEach((example) => {
  example.addEventListener("click", () => send(example.dataset.prompt));
});

$("mode").addEventListener("click", () => toast($("mode").title));

async function initialize() {
  resetActivity();
  const results = await Promise.allSettled([
    api("/health").then(({mode, search}) => {
      $("mode").dataset.ready = "true";
      $("mode-label").textContent = mode === "llm" ? "LLM mode" : "Rules mode";
      $("mode").title = (mode === "llm" ? "Language model with rules fallback" : "Deterministic rules") +
        (search === "tavily" ? " · Tavily with offline fallback" : " · Offline web corpus");
    }),
    refreshThreads(),
    switchThread(thread),
  ]);
  const failure = results.find((result) => result.status === "rejected");
  if (failure) {
    if (!$("mode").dataset.ready) {
      $("mode-label").textContent = "Unavailable";
      $("mode").title = "The research service is unavailable";
    }
    toast(failure.reason.message);
  }
}

initialize();

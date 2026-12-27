"use strict";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...children) => {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
};
const EXAMPLES = [
  "How many credits is the Operating Systems course?",
  "How many students should one faculty mentor and one senior student buddy each look after?",
  "What is the hostel fee per semester?",
];
const NARROW = matchMedia("(max-width: 860px)");
let ready = false, busy = false, status = null, poll = null;

/* ---------- status ---------- */
async function refresh() {
  clearTimeout(poll);
  try {
    status = await (await fetch("/api/status")).json();
    showStatus();
  } catch {
    ready = false;
    setState("Assistant stopped", "error");
    showProblem("The assistant is not running. Start it again with run.sh or run.py.", false);
  }
  update();
  poll = setTimeout(refresh, ready ? 20000 : 700);
}
function setState(text, kind) { $("state").textContent = text; $("state").className = `state ${kind || ""}`; }
function showProblem(message, retry = true) {
  $("problem").hidden = !message;
  $("problem").querySelector("p").textContent = message || "";
  $("problem").querySelector("button").hidden = !retry;
}
function showStatus() {
  const { state, document: doc, model } = status;
  ready = state.ready;
  showProblem(state.error?.message);
  setState(state.error ? "Needs attention" : ready ? "Ready, running on this computer" : state.stage,
    state.error ? "error" : ready ? "ready" : "");
  $("progress").hidden = ready || !!state.error;
  const share = state.total ? Math.round((100 * state.done) / state.total) : 0;
  $("progress").firstElementChild.style.backgroundSize = `${share}% 100%`;
  $("progress").lastElementChild.textContent = `${state.stage}: ${state.done} of ${state.total}`;
  if (doc.pages) {
    $("doc-title").textContent = doc.title || doc.document;
    $("doc-meta").textContent = [doc.issuer, `${doc.pages} pages`, `${doc.chunks} searchable passages`,
      model.parameters ? `answered by ${model.model} (${(model.parameters / 1e9).toFixed(2)} billion parameters)` : model.model]
      .filter(Boolean).join(" · ");
  }
}
function update() {
  $("question").disabled = !ready;
  $("ask").querySelector("button").disabled = !ready || busy;
  $("clear").disabled = busy;
  document.querySelectorAll("#examples button").forEach((b) => (b.disabled = !ready || busy));
}

/* ---------- asking ---------- */
async function ask(question) {
  if (busy || !ready) return;
  busy = true; update();
  $("empty").hidden = true;
  const text = el("div", { className: "text draft", textContent: "Searching the document" });
  const reply = el("article", { className: "reply" }, text);
  const asked = el("div", { className: "asked", textContent: question });
  $("log").append(asked, reply);
  scrollDown();
  let draft = "";
  try {
    const response = await fetch("/api/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question }) });
    if (!response.ok) throw new Error((await response.json()).error?.message || "The question could not be sent.");
    let finished = false;
    for await (const event of events(response.body)) {
      if (event.type === "retrieval") text.textContent = "Reading the best matching passages";
      else if (event.type === "thinking") text.textContent = "Thinking it through";
      else if (event.type === "text") {
        draft += event.text;
        text.textContent = /^\W*(N(O(T(_|$)|$)|$)|CLARIFY)/.test(draft) ? "Checking" : draft;
        scrollDown();
      } else if (event.type === "error") throw new Error(event.message);
      else if (event.type === "final") { finished = true; finish(reply, event); }
    }
    if (!finished) throw new Error("The answer was interrupted. Please ask again.");
  } catch (error) {
    reply.replaceChildren(el("span", { className: "status bad", textContent: "Problem" }), el("div", { className: "text", textContent: error.message || String(error) }));
  }
  busy = false; update();
  if (NARROW.matches) reply.scrollIntoView({ block: "nearest" });
  else $("log").scrollTop = asked.offsetTop - $("log").offsetTop - 8;
  $("question").focus({ preventScroll: true });
}
async function* events(stream) {
  const reader = stream.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    buffer += value || "";
    const parts = buffer.split("\n");
    buffer = parts.pop();
    for (const part of parts) if (part.trim()) yield JSON.parse(part);
    if (done) { if (buffer.trim()) yield JSON.parse(buffer); return; }
  }
}
const scrollDown = () => { $("log").scrollTop = $("log").scrollHeight; };
const KIND = { "Supported": "", "Partially supported": "partial", "Needs clarification": "ask", "Not found": "none" };
const pageLabel = (s) => `Page ${s.page}` + (s.printed_page && s.printed_page !== String(s.page) ? ` (printed ${s.printed_page})` : "");
const keyOf = (s) => `${s.chunk_id}|${s.highlight.join(",")}`;

function finish(reply, r) {
  const text = el("div", { className: "text" });
  r.answer.split(/(\[\d+\])/).forEach((part) => {
    const source = /^\[\d+\]$/.test(part) && r.sources.find((s) => s.n === Number(part.slice(1, -1)));
    text.append(source ? el("button", { type: "button", className: "cite", textContent: `p. ${source.page}`, title: pageLabel(source), onclick: () => show(source, true) }) : part);
  });
  const notes = r.notes.length ? el("ul", { className: "notes" }, ...r.notes.map((n) => el("li", { textContent: n }))) : null;
  const sources = r.sources.length ? el("ul", { className: "sources" }, ...r.sources.map((s) => el("li", {}, sourceButton(s, true)))) : null;
  const t = r.timing, m = r.memory;
  const facts = el("p", { className: "facts", textContent: [
    `${t.total_s.toFixed(1)} s in total`, `${t.retrieval_s.toFixed(2)} s to search`,
    t.first_word_s ? `first word after ${t.first_word_s.toFixed(1)} s` : null,
    `peak memory ${(m.peak_total_mb / 1024).toFixed(1)} GB`].filter(Boolean).join(" · ") });
  const list = el("ol", {}, ...r.retrieved.map((s) => el("li", {}, sourceButton(s, false))));
  const more = el("details", {}, el("summary", { textContent: `Passages searched (${r.retrieval.mode}, top ${r.retrieval.top_k}, best match ${r.retrieval.best_similarity})` }), list);
  reply.replaceChildren(el("span", { className: `status ${KIND[r.status]}`, textContent: r.status }), text, ...[notes, sources, facts, more].filter(Boolean));
  if (r.sources.length) show(r.sources[0], false); else clearProof();
}
function sourceButton(s, quote) {
  const button = el("button", { type: "button", className: "source", onclick: () => show(s, true) },
    el("b", { textContent: pageLabel(s) }), el("span", { className: "where", textContent: s.section || s.document }));
  if (quote && s.quote) button.append(el("q", { textContent: s.quote }));
  button.dataset.key = keyOf(s);
  button.setAttribute("aria-pressed", "false");
  return button;
}
function show(s, chosen) {
  document.querySelectorAll(".source").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.key === keyOf(s))));
  $("proof-title").textContent = pageLabel(s);
  $("proof-meta").textContent = [s.section, s.highlight.length ? "evidence in yellow, passage outlined in green" : "passage outlined in green"].filter(Boolean).join(" · ");
  const image = el("img", { alt: `${pageLabel(s)} of ${s.document}`, src: `/api/page/${s.page}.png?chunk=${encodeURIComponent(s.chunk_id)}&lines=${s.highlight.join(",")}` });
  image.onload = () => { $("sheet").scrollTop = Math.max(0, s.top * image.clientHeight - 90); };
  image.onerror = () => $("sheet").replaceChildren(el("p", { textContent: "This page could not be shown." }));
  $("sheet").replaceChildren(image);
  if (chosen && NARROW.matches) document.querySelector(".proof").scrollIntoView({ block: "start" });
}
function clearProof() {
  $("sheet").replaceChildren();
  $("proof-title").textContent = "The page appears here";
  $("proof-meta").textContent = "Choose a source under an answer to see the original page with the evidence marked.";
}

/* ---------- dialogs ---------- */
const table = (pairs) => el("table", {}, el("tbody", {}, ...pairs.filter(([, v]) => v !== null && v !== undefined && v !== "").map(([k, v]) => {
  const head = el("th", { textContent: k }); head.scope = "row";
  return el("tr", {}, head, el("td", { textContent: v }));
})));
$("open-details").onclick = async () => {
  await refresh();
  if (!status) return;
  const { document: d, model: m, retrieval: r, memory, system } = status;
  $("details-body").replaceChildren(table([
    ["Document", d.document], ["Issued by", d.issuer], ["Public source", d.source_url], ["Pages", d.pages],
    ["Search index", d.chunks && `${d.chunks} passages, built in ${d.build_seconds} s${status.state.reused ? ", reused from disk" : ""}`],
    ["Language model", m.model], ["Parameters", m.parameters && `${m.parameters.toLocaleString("en-US")} (the limit is below 4 billion)`],
    ["Licence", m.licence], ["Compression", m.quantization], ["Search model", status.embed_model],
    ["Search method", `${r.mode}, top ${r.top_k}, minimum match ${r.threshold}`],
    ["Memory in use now", `${memory.total_mb} MB (app ${memory.app_mb} MB, model ${memory.ollama_mb} MB)`],
    ["Computer memory", `${system.ram_total_mb} MB, ${system.ram_available_mb} MB available`],
  ]), el("p", { textContent: "Questions, answers and the document stay on this computer. The internet is used only to install the software and download the models." }));
  $("details").showModal();
};
$("open-benchmark").onclick = async () => {
  const b = await (await fetch("/api/benchmark")).json();
  const body = $("benchmark-body");
  if (!b.available) body.replaceChildren(el("p", { textContent: "No benchmark has been run yet. See the README for the command." }));
  else {
    const cell = (value, tag = "td") => el(tag, { className: "num", textContent: value });
    body.replaceChildren(el("p", { textContent: b.intro }),
      el("div", { className: "scroll" }, el("table", {}, el("thead", {}, el("tr", {}, el("th", { textContent: "Measure" }), cell(b.before_name, "th"), cell(b.after_name, "th"))),
        el("tbody", {}, ...b.rows.map(([name, before, after]) => el("tr", {}, el("td", { textContent: name }), cell(before), cell(after)))))),
      el("p", { textContent: b.note }));
  }
  $("benchmark").showModal();
};

/* ---------- wiring ---------- */
$("examples").append(...EXAMPLES.map((q) => el("button", { type: "button", textContent: q, disabled: true, onclick: () => ask(q) })));
$("ask").onsubmit = (event) => {
  event.preventDefault();
  const q = $("question").value.trim();
  if (q.length < 2 || busy || !ready) return;
  $("question").value = ""; $("question").style.height = "";
  ask(q);
};
$("question").onkeydown = (event) => { if (event.key === "Enter" && !event.shiftKey && !event.isComposing) { event.preventDefault(); $("ask").requestSubmit(); } };
$("question").oninput = (event) => { event.target.style.height = "auto"; event.target.style.height = `${event.target.scrollHeight + 2}px`; };
$("clear").onclick = () => {
  if (busy) return;
  $("log").querySelectorAll(".asked, .reply").forEach((n) => n.remove());
  $("empty").hidden = false;
  clearProof();
};
$("problem").querySelector("button").onclick = async () => { await fetch("/api/retry", { method: "POST" }).catch(() => {}); showProblem(""); setTimeout(refresh, 300); };
$("file").onchange = async (event) => {
  const file = event.target.files[0];
  event.target.value = "";
  if (!file || busy) return;
  const response = await fetch("/api/document", { method: "POST", headers: { "Content-Type": "application/pdf", "X-Filename": encodeURIComponent(file.name) }, body: file });
  if (!response.ok) { showProblem((await response.json()).error?.message || "This file could not be used.", false); return; }
  $("clear").click(); ready = false; update(); refresh();
};
refresh();

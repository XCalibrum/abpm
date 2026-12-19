// SPDX-License-Identifier: LicenseRef-ABPM
// Publiczna strona formularza za mostem. Definicję pól i wysyłkę obsługuje /api/public-forms/{token}.
"use strict";

const TEXT = {
  pl: { send: "Wyślij", again: "Wyślij kolejny", done: "Dziękujemy, formularz został wysłany.", missing: "Ten formularz nie istnieje albo jest wyłączony.", login: "Ten formularz wymaga logowania i działa tylko w sieci firmowej.", failed: "Nie udało się wysłać. Spróbuj za chwilę.", pick: "Wybierz", powered: "Działa na XBPM", working: "Pracuję nad odpowiedzią…", slow: "To trwa dłużej niż zwykle. Odpowiedź pojawi się tutaj.", error: "Nie udało się przygotować odpowiedzi. Spróbuj ponownie.", last: "To była ostatnia odpowiedź w tej rozmowie.", fresh: "Nowa rozmowa", ask: "Wyślij pytanie", files: "Pliki", yes: "tak", no: "nie" },
  en: { send: "Send", again: "Send another", done: "Thank you, the form has been sent.", missing: "This form does not exist or is turned off.", login: "This form requires signing in and works only inside the company network.", failed: "Sending failed. Try again in a moment.", pick: "Choose", powered: "Powered by XBPM", working: "Working on your answer…", slow: "This is taking longer than usual. The answer will appear here.", error: "We could not prepare an answer. Please try again.", last: "That was the last answer in this conversation.", fresh: "New conversation", ask: "Send question", files: "Files", yes: "yes", no: "no" },
};
const lang = navigator.language.startsWith("pl") ? "pl" : "en";
const t = TEXT[lang];
const root = document.getElementById("root");
const token = location.pathname.split("/").filter(Boolean).pop();
const url = "/api/public-forms/" + encodeURIComponent(token);
document.documentElement.lang = lang;

// randomUUID działa tylko przez HTTPS, a getRandomValues wszędzie
const newId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(Boolean));
  return node;
}

/** Motyw „Morze” (domyślny, jak w aplikacji): tło morza, nagłówek z logo, ośmiornica w rogu i stopka. */
function ocean() {
  if (document.body.classList.contains("ocean")) return;
  document.body.classList.add("ocean");
  const brand = el("span", { className: "brand" }, "XBPM");
  root.before(el("header", { className: "top" }, brand));
  root.after(el("footer", { className: "foot", textContent: t.powered }), el("div", { className: "octo", ariaHidden: "true" }));
}

function show(...children) {
  root.replaceChildren(el("div", { className: "card" }, ...children));
}

/** Zwraca węzeł pola i funkcję odczytu wartości. */
function control(f) {
  const id = "f_" + f.key;
  const label = f.label + (f.required && f.type !== "boolean" ? " *" : "");
  const help = f.help ? el("span", { className: "help", textContent: f.help }) : null;
  const error = el("span", { className: "error", id: id + "_error" });
  const wrap = (...nodes) => el("div", { className: "field" }, ...nodes, help, error);

  if (f.type === "spacer" || f.type === "image") return { node: el("div") };
  if (f.type === "info") return { node: el("p", { className: "info", textContent: f.value || "" }) };
  if (f.type === "boolean") {
    const input = el("input", { type: "checkbox", id });
    return { node: wrap(el("label", { className: "check" }, input, label)), read: () => input.checked, error };
  }
  if (f.type === "multi") {
    const boxes = f.options.map((o) => el("input", { type: "checkbox", value: o.key }));
    const rows = boxes.map((box, i) => el("label", { className: "check" }, box, f.options[i].label));
    const node = el("fieldset", { className: "field" }, el("legend", { textContent: label }), ...rows, help, error);
    return { node, read: () => boxes.filter((b) => b.checked).map((b) => b.value), error };
  }

  let input;
  if (f.type === "textarea") input = el("textarea", { id });
  else if (f.type === "choice") input = el("select", { id }, el("option", { value: "", textContent: t.pick }), ...f.options.map((o) => el("option", { value: o.key, textContent: o.label })));
  else {
    const type = f.type === "date" ? { date: "date", datetime: "datetime-local", time: "time" }[f.date_format || "date"] : "text";
    input = el("input", { id, type });
    if (f.type === "number") input.inputMode = "decimal";
    if (f.min_date) input.min = f.min_date;
    if (f.max_date) input.max = f.max_date;
  }
  if (f.max_length) input.maxLength = f.max_length;
  input.required = f.required;
  input.setAttribute("aria-describedby", id + "_error");
  return { node: wrap(el("label", { htmlFor: id, textContent: label }), input), read: () => input.value, error };
}

/** Pola formularza (``only``: tylko to pole, np. do kolejnych pytań rozmowy) i wysyłka. ``onSent(eventId, values)``. */
function buildForm(def, { only = "", previous = "", label = t.send, onSent }) {
  const controls = {};
  const sections = def.form.sections.map((section) => {
    const cells = section.fields
      .filter((f) => !only || f.key === only)
      .map((f) => {
        const c = control(f);
        if (c.read) controls[f.key] = c;
        return c.node;
      });
    if (!cells.length) return null;
    const grid = el("div", { className: "grid" }, ...cells);
    grid.style.setProperty("--cols", only ? 1 : section.columns || 1);
    return el("section", {}, section.title && !only ? el("h2", { textContent: section.title }) : null, grid);
  });
  const message = el("p", { className: "error", role: "alert" });
  const button = el("button", { type: "submit", textContent: label });
  const form = el("form", { noValidate: true }, ...sections, message, button);
  // ten sam identyfikator przy ponowieniu po błędzie sieci: proces nie ruszy drugi raz
  const submission = newId();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    button.disabled = true;
    message.textContent = "";
    const values = {};
    for (const [key, c] of Object.entries(controls)) {
      c.error.textContent = "";
      const value = c.read();
      if (value !== "") values[key] = value;
    }
    try {
      const body = { values, submission_id: submission };
      if (previous) body.continue_from = previous;
      const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      if (r.ok) {
        onSent((await r.json().catch(() => ({}))).event_id, values);
        return;
      }
      const err = await r.json().catch(() => null);
      for (const issue of err?.error?.issues || []) {
        const c = controls[issue.path.replace(/^values\./, "")];
        if (c) c.error.textContent = issue.message;
      }
      message.textContent = err?.error?.message || t.failed;
    } catch {
      message.textContent = t.failed;
    }
    button.disabled = false;
  });
  return form;
}

function render(def) {
  document.title = def.name;
  const form = buildForm(def, {
    onSent(eventId, values) {
      if (def.conversation && eventId) return conversation(def, [], eventId, values);
      const again = el("button", { type: "button", textContent: t.again });
      again.addEventListener("click", () => render(def));
      show(el("h1", { textContent: def.name }), el("p", { role: "status", textContent: def.done_message || t.done }), again);
    },
  });
  show(el("h1", { textContent: def.name }), def.intro ? el("p", { className: "info", textContent: def.intro }) : null, form);
}

// ---- rozmowa: pytanie (tylko do odczytu), odpowiedź procesu, następne pytanie ----

/** Odpowiedzi do odczytu: etykieta i tekst każdego wypełnionego pola. */
function recap(def, values) {
  const rows = [];
  for (const section of def.form.sections) {
    for (const f of section.fields) {
      const v = values[f.key];
      if (v === undefined || v === "" || (Array.isArray(v) && !v.length) || f.type === "info") continue;
      const name = (key) => f.options?.find((o) => o.key === key)?.label ?? key;
      const text = f.type === "boolean" ? (v ? t.yes : t.no) : Array.isArray(v) ? v.map(name).join(", ") : f.type === "choice" ? name(v) : String(v);
      rows.push(el("p", { className: "line" }, el("span", { className: "help", textContent: f.label }), el("span", { textContent: text })));
    }
  }
  return el("div", { className: "turn q" }, ...rows);
}

function answerNode(def, turn) {
  if (turn.state === "working") {
    return el("div", { className: "turn a", role: "status" }, el("p", { className: "wait", textContent: turn.slow ? t.slow : t.working }));
  }
  if (turn.state === "manual") return el("div", { className: "turn a notice", role: "status" }, el("p", { textContent: turn.message }));
  if (turn.state === "failed") return el("div", { className: "turn a", role: "alert" }, el("p", { className: "error", textContent: t.error }));
  const nodes = [el("p", { className: "info", textContent: turn.answer })];
  if (turn.files?.length) {
    const list = turn.files.map((f) => {
      const href = f.id ? url + "/answers/" + encodeURIComponent(turn.eventId) + "/files/" + encodeURIComponent(f.id) : /^https?:\/\//.test(f.url || "") ? f.url : "";
      return href ? el("li", {}, el("a", { href, target: "_blank", rel: "noopener noreferrer", textContent: f.name })) : null;
    });
    nodes.push(el("p", { className: "help", textContent: t.files }), el("ul", {}, ...list));
  }
  return el("div", { className: "turn a" }, ...nodes);
}

function conversation(def, turns, eventId, values) {
  const turn = { eventId, values, state: "working", answer: "", files: [], message: "", slow: false, left: null };
  turns.push(turn);
  const follow = def.conversation.followup_field || "";
  const draw = () => {
    const parts = [el("h1", { textContent: def.name })];
    for (const item of turns) parts.push(recap(def, item.values), answerNode(def, item));
    if (turn.state === "done" && turn.left !== 0) {
      parts.push(buildForm(def, { only: follow, previous: eventId, label: t.ask, onSent: (id, v) => conversation(def, turns, id, v) }));
    } else if (turn.state !== "working") {
      if (turn.state === "done") parts.push(el("p", { className: "info", textContent: t.last }));
      const fresh = el("button", { type: "button", textContent: t.fresh });
      fresh.addEventListener("click", () => render(def));
      parts.push(fresh);
    }
    show(...parts);
  };
  const poll = async (started) => {
    try {
      const r = await fetch(url + "/answers/" + encodeURIComponent(eventId));
      if (!r.ok) throw new Error(String(r.status));
      const got = await r.json();
      Object.assign(turn, { state: got.status, answer: got.answer || "", files: got.files || [], message: got.message || "", left: got.turns_left });
    } catch {
      turn.state = "failed";
    }
    if (turn.state === "working") {
      turn.slow = Date.now() - started > 20000;
      draw();
      setTimeout(() => poll(started), 1500);
    } else draw();
  };
  draw();
  poll(Date.now());
}

fetch(url)
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
  .then(
    (def) => {
      if ((def.theme || "ocean") === "ocean") ocean();
      return def.needs_login ? show(el("h1", { textContent: def.name }), el("p", { textContent: t.login })) : render(def);
    },
    () => {
      ocean();
      show(el("p", { textContent: t.missing }));
    },
  );

// SPDX-License-Identifier: LicenseRef-ABPM
// Widok kreatora w przeglądarce. Treści z instalatora trafiają do DOM tylko jako tekst.
(() => {
  const token = location.hash.slice(1);
  const byId = (id) => document.getElementById(id);
  let state;
  let config;
  let lang;
  let page = "checks";
  let errors = [];
  let steps = [];
  let progress = { states: {}, lines: [], result: null, error: null };

  const t = (key, vars = {}) => {
    let text = state.texts[lang][key] ?? key;
    for (const [name, value] of Object.entries(vars)) text = text.replaceAll(`{${name}}`, String(value));
    return text;
  };
  const has = (key) => key in state.texts[lang];

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.filter((c) => c !== null && c !== false));
    return node;
  }

  async function api(path, body) {
    const res = await fetch(path, {
      method: body === undefined ? "GET" : "POST",
      headers: { "X-Installer-Token": token, "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    return { status: res.status, data: await res.json() };
  }

  const pages = () => (config.mode === "bridge" ? ["checks", "what", "access", "extras", "summary"] : ["checks", "what", "access", "data", "admin", "extras", "summary"]);
  const PAGE_FIELDS = {
    checks: [],
    what: ["mode"],
    access: ["access", "port", "publicUrl", "bridgeTarget", "bridgePort"],
    data: ["dataDir", "database", "databaseUrl"],
    admin: ["adminPassword"],
    extras: ["bridge", "bridgeUrl", "openhands", "autostart", "bridgePort"],
    summary: [],
  };

  const fieldError = (name) => errors.filter((e) => e.field === name).map((e) => el("p", { className: "error", role: "alert", textContent: t(`error.${e.code}`) }));

  function field(name, type = "text") {
    const input = el("input", { type, name, value: config[name], autocomplete: type === "password" ? "new-password" : "off", spellcheck: false });
    input.addEventListener("input", () => {
      config[name] = type === "number" ? Number(input.value) : input.value;
    });
    return el("label", { className: "field" }, el("span", { textContent: t(name) }), input, has(`${name}.hint`) && el("p", { className: "hint", textContent: t(`${name}.hint`) }), ...fieldError(name));
  }

  function choice(name, options) {
    return el(
      "div",
      { className: "cards", role: "radiogroup", ariaLabel: t(name) },
      ...options.map((value) => {
        const input = el("input", { type: "radio", name, value, checked: config[name] === value });
        input.addEventListener("change", () => {
          config[name] = value;
          errors = [];
          render();
        });
        return el("label", { className: "card" }, input, el("div", {}, el("b", { textContent: t(`${name}.${value}`) }), el("span", { className: "hint", textContent: t(`${name}.${value}_hint`) })));
      }),
    );
  }

  function toggle(name) {
    const input = el("input", { type: "checkbox", name, checked: config[name] });
    input.addEventListener("change", () => {
      config[name] = input.checked;
      render();
    });
    return el("div", { className: "cards" }, el("label", { className: "card" }, input, el("div", {}, el("b", { textContent: t(name) }), el("span", { className: "hint", textContent: t(`${name}.hint`) }))));
  }

  const views = {
    checks: () => [
      el(
        "ul",
        { className: "list" },
        ...state.checks.map((c) => {
          const detail = has(`check.${c.detail}`) ? t(`check.${c.detail}`) : c.detail;
          return el(
            "li",
            { className: c.ok ? "ok" : c.required ? "bad" : "warn" },
            el("span", { className: "mark", textContent: c.ok ? "✔" : c.required ? "✘" : "!" }),
            el("div", {}, el("b", { textContent: t(`check.${c.id}`) }), ` ${detail}`, !c.ok && el("p", { className: "hint", textContent: t(`check.${c.id}_hint`) })),
          );
        }),
      ),
      state.upgrade && el("p", { className: "notice", textContent: t("check.upgrade") }),
    ],
    what: () => [choice("mode", ["app", "bridge"])],
    access: () => (config.mode === "bridge" ? [field("bridgeTarget"), field("bridgePort", "number")] : [choice("access", ["network", "local"]), field("port", "number"), field("publicUrl")]),
    data: () => [field("dataDir"), choice("database", ["sqlite", "postgres"]), config.database === "postgres" && field("databaseUrl", "password")],
    admin: () => [field("adminPassword", "password")],
    extras: () =>
      config.mode === "bridge"
        ? [toggle("autostart")]
        : [toggle("bridge"), config.bridge && field("bridgePort", "number"), config.bridge && field("bridgeUrl"), toggle("openhands"), toggle("autostart")],
    summary: () => {
      const yesNo = (value) => t(value ? "yes" : "no");
      const rows =
        config.mode === "bridge"
          ? [["mode", t("mode.bridge")], ["bridgeTarget", config.bridgeTarget], ["bridgePort", config.bridgePort]]
          : [
              ["mode", t("mode.app")],
              ["access", t(`access.${config.access}`)],
              ["port", config.port],
              ["publicUrl", config.publicUrl],
              ["dataDir", config.dataDir],
              ["database", t(`database.${config.database}`)],
              ["bridge", config.bridge ? `${t("yes")} (${config.bridgePort})` : t("no")],
              ["openhands", yesNo(config.openhands)],
            ];
      rows.push(["autostart", yesNo(config.autostart)]);
      return [el("dl", {}, ...rows.filter(([, v]) => v !== "").flatMap(([k, v]) => [el("dt", { textContent: t(k) }), el("dd", { textContent: String(v) })]))];
    },
    install: () => {
      const { states, lines, result, error } = progress;
      const marks = { run: "◌", done: "✔", fail: "✘", wait: "·" };
      const list = el(
        "ul",
        { className: "list", ariaLive: "polite" },
        ...steps.map((id) => {
          const s = states[id] ?? "wait";
          return el("li", { className: s }, el("span", { className: "mark", textContent: marks[s] }), el("span", { textContent: t(`step.${id}`) }));
        }),
      );
      const log = el("details", { open: Boolean(error) }, el("summary", { textContent: t("failed.details") }), el("pre", { textContent: [...lines.slice(-200), error?.message ?? ""].join("\n") }));
      if (result) {
        return [
          el("p", { className: "success", textContent: t(config.mode === "bridge" ? "done.bridge_title" : "done.title") }),
          result.admin && el("p", { textContent: t(`done.admin_${result.admin.state}`, result.admin) }),
          config.mode === "app" && el("p", {}, el("a", { className: "button primary", href: result.url, target: "_blank", rel: "noopener", textContent: t("done.open") }), ` ${result.url}`),
          ...result.notes.map((note) => el("p", { className: "notice", textContent: t(note) })),
          el("p", { className: "hint", textContent: t("done.manage") }),
          log,
        ];
      }
      return [list, error && el("p", { className: "error", role: "alert", textContent: error.code ? t(`failed.${error.code}`, error) : t("failed.title") }), log];
    },
  };

  function render() {
    const open = byId("page").querySelector("details")?.open;
    document.documentElement.lang = lang;
    document.title = t("title");
    byId("title").textContent = t("title");
    byId("lang").textContent = lang === "pl" ? "EN" : "PL";
    const all = pages();
    const index = page === "install" ? all.length : all.indexOf(page);
    byId("rail").replaceChildren(...[...all, "install"].map((_, i) => el("li", { className: i < index ? "past" : i === index ? "now" : "" })));
    const heading = page === "install" && progress.error ? t("failed.title") : t(`page.${page}`);
    byId("page").replaceChildren(el("h2", { textContent: heading }), ...views[page]().filter(Boolean));
    const details = byId("page").querySelector("details");
    if (details && open) details.open = true;

    const back = byId("back");
    const next = byId("next");
    const finished = page === "install" && (progress.result || progress.error);
    back.hidden = page === "checks" || (page === "install" && !progress.error);
    back.textContent = t(page === "install" ? "nav.retry" : "nav.back");
    next.hidden = page === "install" && !finished;
    next.textContent = t(page === "install" ? "nav.close" : page === "summary" ? "nav.install" : "nav.next");
    next.disabled = page === "checks" && state.checks.some((c) => c.required && !c.ok);
  }

  async function poll() {
    let since = 0;
    for (;;) {
      const { data } = await api(`/api/progress?since=${since}`);
      since += data.events.length;
      for (const event of data.events) {
        if (event.type === "log") progress.lines.push(event.line);
        else progress.states[event.id] = event.state;
      }
      progress.result = data.result;
      progress.error = data.error;
      render();
      if (!data.running && !data.events.length) return;
      await new Promise((resolve) => setTimeout(resolve, 700));
    }
  }

  async function forward() {
    if (page === "install") {
      await api("/api/quit", {});
      byId("page").replaceChildren(el("p", { textContent: t("cli.ok") }));
      byId("back").hidden = byId("next").hidden = true;
      return;
    }
    const { data } = await api("/api/validate", config);
    steps = data.plan;
    errors = data.errors.filter((e) => page === "summary" || PAGE_FIELDS[page].includes(e.field));
    if (errors.length) {
      if (page === "summary") page = pages().find((p) => PAGE_FIELDS[p].includes(errors[0].field)) ?? page;
      return render();
    }
    if (page === "summary") {
      const { status, data: started } = await api("/api/install", config);
      if (status !== 202) return render();
      steps = started.plan;
      progress = { states: {}, lines: [], result: null, error: null };
      page = "install";
      render();
      return poll();
    }
    page = pages()[pages().indexOf(page) + 1];
    render();
  }

  byId("next").addEventListener("click", () => forward());
  byId("back").addEventListener("click", () => {
    errors = [];
    page = page === "install" ? "summary" : pages()[pages().indexOf(page) - 1];
    render();
  });
  byId("lang").addEventListener("click", () => {
    lang = lang === "pl" ? "en" : "pl";
    render();
  });
  byId("page").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.tagName === "INPUT") forward();
  });

  api("/api/state").then(({ status, data }) => {
    if (status !== 200) {
      byId("page").textContent = "401";
      return;
    }
    state = data;
    lang = data.lang;
    config = data.config;
    render();
    if (data.running) {
      page = "install";
      poll();
    }
  });
})();

// SPDX-License-Identifier: LicenseRef-ABPM
// Widok kreatora w przeglądarce. Treści z instalatora trafiają do DOM tylko jako tekst.
(() => {
  const token = location.hash.slice(1);
  const byId = (id) => document.getElementById(id);
  let state;
  let base; // ustawienia z instalatora, punkt wyjścia obu ścieżek
  let config;
  let lang;
  let flow = "quick";
  let page = "welcome";
  let errors = [];
  let steps = [];
  let progress = { states: {}, lines: [], result: null, error: null, startedAt: 0, finishedAt: 0 };
  let password2 = "";
  let reveal = false;
  let celebrated = false;

  // udział kroków w pasku postępu (pobieranie bibliotek i budowa interfejsu trwają najdłużej)
  const WEIGHTS = { stop: 1, venv: 3, packages: 30, openhands: 22, web: 22, config: 1, database: 5, admin: 3, autostart: 1, shortcut: 1, start: 8 };
  const TIPS = 5;

  const t = (key, vars = {}) => {
    let text = state.texts[lang][key] ?? key;
    for (const [name, value] of Object.entries(vars)) text = text.replaceAll(`{${name}}`, String(value));
    return text;
  };
  const has = (key) => key in state.texts[lang];

  function el(tag, props = {}, ...children) {
    const node = Object.assign(document.createElement(tag), props);
    node.append(...children.flat().filter((c) => c !== null && c !== false && c !== undefined));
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

  const blocked = () => state.checks.some((c) => c.required && !c.ok);
  const needsPassword = () => !state.upgrade;

  /** Szybka instalacja: tylko ten komputer, SQLite, autostart, skrót i wolny port dobrany sam. */
  function applyFlow() {
    config = { ...base };
    if (flow === "quick" && !state.upgrade) {
      Object.assign(config, { mode: "app", access: "local", publicUrl: "", database: "sqlite", bridge: false, autostart: true, shortcut: true, autoPort: true });
    }
  }

  function pages() {
    if (flow === "quick") return state.upgrade ? ["welcome"] : ["welcome", "admin"];
    return config.mode === "bridge" ? ["welcome", "what", "access", "extras", "summary"] : ["welcome", "what", "access", "data", "admin", "extras", "summary"];
  }
  const PAGE_FIELDS = {
    welcome: [],
    what: ["mode"],
    access: ["access", "port", "publicUrl", "bridgeTarget", "bridgePort"],
    data: ["dataDir", "database", "databaseUrl"],
    admin: ["adminPassword", "adminPassword2"],
    extras: ["bridge", "bridgeUrl", "autostart", "shortcut", "bridgePort"],
    summary: [],
  };

  const fieldError = (name) => errors.filter((e) => e.field === name).map((e) => el("p", { className: "error", role: "alert", textContent: t(`error.${e.code}`) }));

  function field(name, type = "text") {
    const input = el("input", { type, name, value: config[name], autocomplete: "off", spellcheck: false });
    input.addEventListener("input", () => {
      config[name] = type === "number" ? Number(input.value) : input.value;
    });
    return el("label", { className: "field" }, el("span", { textContent: t(name) }), input, has(`${name}.hint`) && el("p", { className: "hint", textContent: t(`${name}.hint`) }), fieldError(name));
  }

  function strength(text) {
    if (!text) return null;
    const kinds = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((re) => re.test(text)).length;
    if (text.length < 10 || kinds < 2) return "weak";
    return text.length >= 14 && kinds >= 3 ? "strong" : "ok";
  }

  function passwordFields() {
    const meter = el("div", { className: "meter" }, el("i"), el("i"), el("i"));
    const label = el("span", { className: "hint" });
    const paint = () => {
      const level = strength(config.adminPassword);
      meter.dataset.level = level ?? "";
      label.textContent = level ? t(`strength.${level}`) : "";
    };
    const input = (name, value, onInput) => {
      const node = el("input", { type: reveal ? "text" : "password", name, value, autocomplete: "new-password", spellcheck: false });
      node.addEventListener("input", () => onInput(node.value));
      return node;
    };
    const first = input("adminPassword", config.adminPassword, (v) => {
      config.adminPassword = v;
      paint();
    });
    const second = input("adminPassword2", password2, (v) => {
      password2 = v;
    });
    const toggle = el("button", { type: "button", className: "ghost small", textContent: t(reveal ? "hide" : "show") });
    toggle.addEventListener("click", () => {
      reveal = !reveal;
      render();
      byId("page").querySelector("input[name=adminPassword]")?.focus();
    });
    paint();
    // login jest stały, pokazany obok hasła (menedżer haseł zapisze oba)
    const login = el("input", { type: "text", name: "username", value: "admin", readOnly: true, autocomplete: "username" });
    return [
      el("label", { className: "field" }, el("span", { textContent: t("adminLogin") }), login),
      el("label", { className: "field" }, el("span", { textContent: t("adminPassword") }), el("div", { className: "with-button" }, first, toggle), el("div", { className: "strength" }, meter, label), fieldError("adminPassword")),
      el("label", { className: "field" }, el("span", { textContent: t("adminPassword2") }), second, fieldError("adminPassword2")),
    ];
  }

  function choice(name, options, { value = config[name], onPick, badge = {} } = {}) {
    return el(
      "div",
      { className: "cards", role: "radiogroup", ariaLabel: t(name) },
      options.map((option) => {
        const input = el("input", { type: "radio", name, value: option, checked: value === option });
        input.addEventListener("change", () => {
          errors = [];
          if (onPick) onPick(option);
          else config[name] = option;
          render();
        });
        const key = typeof option === "string" ? option : String(option);
        const titleKey = state.upgrade && has(`${name}.${key}_upgrade`) ? `${name}.${key}_upgrade` : `${name}.${key}`;
        return el(
          "label",
          { className: "card" },
          input,
          el("div", {}, el("b", { textContent: t(titleKey) }, badge[option] && el("em", { className: "badge", textContent: badge[option] })), el("span", { className: "hint", textContent: t(`${titleKey}_hint`) })),
        );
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

  /** OpenHands: w paczce offline jest zawsze, w zwykłej pobierany tylko na życzenie. */
  function openhandsChoice() {
    if (config.mode === "bridge") return null;
    if (state.checks.some((c) => c.id === "bundle")) return el("p", { className: "notice", textContent: t("openhands.bundled") });
    const box = toggle("openhands");
    // wybór zostaje po zmianie ścieżki instalacji (szybka i własna startują od `base`)
    box.querySelector("input").addEventListener("change", () => {
      base.openhands = config.openhands;
    });
    return box;
  }

  function checkList() {
    return el(
      "ul",
      { className: "list" },
      state.checks.map((c) => {
        const detail = has(`check.${c.detail}`) ? t(`check.${c.detail}`) : c.detail;
        return el(
          "li",
          { className: c.ok ? "ok" : c.required ? "bad" : "warn" },
          el("span", { className: "mark", textContent: c.ok ? "✔" : c.required ? "✘" : "!" }),
          el("div", {}, el("b", { textContent: t(`check.${c.id}`) }), ` ${detail}`, !c.ok && el("p", { className: "hint", textContent: t(`check.${c.id}_hint`) })),
        );
      }),
    );
  }

  function chips() {
    return el(
      "ul",
      { className: "chips" },
      state.checks.map((c) => {
        const detail = has(`check.${c.detail}`) ? t(`check.${c.detail}`) : c.detail;
        return el("li", { className: c.ok ? "ok" : "warn", title: c.ok ? "" : t(`check.${c.id}_hint`) }, el("span", { textContent: c.ok ? "✔" : "!" }), ` ${t(`check.${c.id}`)} `, el("small", { textContent: detail }));
      }),
    );
  }

  const clock = (ms) => {
    const s = Math.max(0, Math.round(ms / 1000));
    return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
  };

  function percent() {
    const total = steps.reduce((sum, id) => sum + (WEIGHTS[id] ?? 2), 0) || 1;
    const done = steps.reduce((sum, id) => {
      const s = progress.states[id];
      return sum + (s === "done" ? (WEIGHTS[id] ?? 2) : s === "run" ? (WEIGHTS[id] ?? 2) * 0.4 : 0);
    }, 0);
    return progress.result ? 100 : Math.min(99, Math.round((done / total) * 100));
  }

  function confetti() {
    if (celebrated || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    celebrated = true;
    const colors = ["#2456d6", "#6d93f5", "#17a34a", "#f59e0b", "#ec4899", "#14b8a6"];
    const layer = el("div", { className: "confetti", ariaHidden: "true" });
    for (let i = 0; i < 90; i += 1) {
      const piece = el("i");
      piece.style.left = `${Math.random() * 100}%`;
      piece.style.background = colors[i % colors.length];
      piece.style.animationDelay = `${Math.random() * 0.6}s`;
      piece.style.animationDuration = `${2.2 + Math.random() * 1.6}s`;
      piece.style.setProperty("--drift", `${(Math.random() - 0.5) * 220}px`);
      piece.style.setProperty("--spin", `${(Math.random() - 0.5) * 1440}deg`);
      layer.append(piece);
    }
    document.body.append(layer);
    setTimeout(() => layer.remove(), 4500);
  }

  const views = {
    welcome: () => [
      el("div", { className: "hero" }, el("img", { src: "/logo.png", alt: "" }), el("h2", { textContent: t("page.welcome") }), el("p", { className: "lead", textContent: t("welcome.lead") })),
      blocked() ? [el("p", { className: "notice bad", textContent: t("welcome.blocked") }), checkList()] : chips(),
      state.upgrade && el("p", { className: "notice", textContent: t("check.upgrade") }),
      !blocked() &&
        choice("flow", ["quick", "custom"], {
          value: flow,
          badge: { quick: t("flow.recommended") },
          onPick: (value) => {
            flow = value;
            applyFlow();
          },
        }),
      !blocked() && openhandsChoice(),
    ],
    what: () => [choice("mode", ["app", "bridge"])],
    access: () => (config.mode === "bridge" ? [field("bridgeTarget"), field("bridgePort", "number")] : [choice("access", ["network", "local"]), field("port", "number"), field("publicUrl")]),
    data: () => [field("dataDir"), choice("database", ["sqlite", "postgres"]), config.database === "postgres" && field("databaseUrl", "password")],
    admin: () => [flow === "quick" && el("p", { className: "lead", textContent: t("password.lead") }), passwordFields(), flow === "custom" && el("p", { className: "hint", textContent: t("adminPassword.hint") })],
    extras: () =>
      config.mode === "bridge"
        ? [toggle("autostart")]
        : [toggle("bridge"), config.bridge && field("bridgePort", "number"), config.bridge && field("bridgeUrl"), toggle("autostart"), toggle("shortcut")],
    summary: () => {
      const yesNo = (value) => t(value ? "yes" : "no");
      const rows =
        config.mode === "bridge"
          ? [["mode", t("mode.bridge")], ["bridgeTarget", config.bridgeTarget], ["bridgePort", config.bridgePort]]
          : [
              ["mode", t("mode.app")],
              ["adminLogin", "admin"],
              ["access", t(`access.${config.access}`)],
              ["port", config.port],
              ["publicUrl", config.publicUrl],
              ["dataDir", config.dataDir],
              ["database", t(`database.${config.database}`)],
              ["bridge", config.bridge ? `${t("yes")} (${config.bridgePort})` : t("no")],
              ["shortcut", yesNo(config.shortcut)],
              ["openhands", yesNo(config.openhands)],
            ];
      rows.push(["autostart", yesNo(config.autostart)]);
      return [el("dl", {}, rows.filter(([, v]) => v !== "").flatMap(([k, v]) => [el("dt", { textContent: t(k) }), el("dd", { textContent: String(v) })]))];
    },
    install: () => {
      const { states, lines, result, error } = progress;
      const log = el("details", {}, el("summary", { textContent: t("failed.details") }), el("pre", { textContent: [...lines.slice(-200), error?.message ?? ""].join("\n") }));
      if (result) return doneView(result, log);
      const list = el(
        "ol",
        { className: "steps", ariaLive: "polite" },
        steps.map((id) => {
          const s = states[id] ?? "wait";
          return el("li", { className: s }, el("span", { className: "mark", textContent: MARKS[s] }), el("span", { textContent: t(`step.${id}`) }));
        }),
      );
      list.style.setProperty("--rows", String(Math.ceil(steps.length / 2)));
      if (error) {
        return [
          el("p", { className: "error big", role: "alert", textContent: error.code ? t(`failed.${error.code}`, error) : t("failed.title") }),
          el("p", { className: "hint", textContent: t("failed.lead") }),
          list,
          Object.assign(log, { open: true }),
        ];
      }
      return [
        el("div", { className: "progress" }, el("div", { className: "bar", role: "progressbar", ariaValueMin: 0, ariaValueMax: 100 }, el("i")), el("div", { className: "numbers" }, el("strong"), el("span", { className: "hint elapsed" }))),
        el("p", { className: "hint", textContent: t("progress.lead") }),
        list,
        el("aside", { className: "tip" }, el("b", { textContent: t("tip.title") }), el("p")),
        log,
      ];
    },
  };

  function doneView(result, log) {
    confetti();
    if (config.mode === "bridge") return [el("div", { className: "finish" }, el("div", { className: "tick" }), el("h2", { textContent: t("done.bridge_title") })), log];
    const rows = [
      ["done.address", result.url],
      ["done.user", "admin"],
    ];
    if (result.admin?.state === "set") rows.push(["done.password", t("done.password_set")]);
    return [
      el("div", { className: "finish" }, el("div", { className: "tick" }), el("h2", { textContent: t("done.title") }), el("p", { className: "lead", textContent: t("done.lead") })),
      el("dl", { className: "login" }, rows.flatMap(([k, v]) => [el("dt", { textContent: t(k) }), el("dd", { textContent: v })])),
      result.admin && result.admin.state !== "set" && el("p", { className: "hint", textContent: t(`done.admin_${result.admin.state}`, result.admin) }),
      el("p", { className: "center" }, el("a", { className: "button primary big", href: result.url, target: "_blank", rel: "noopener", textContent: t("done.open") })),
      config.shortcut && el("p", { className: "center hint", textContent: t("done.shortcut") }),
      result.notes.length > 0 && el("aside", { className: "notes" }, el("b", { textContent: t("done.next") }), result.notes.map((note) => el("p", { textContent: t(note) }))),
      el("p", { className: "center hint", textContent: t("done.close_hint") }),
      el("details", {}, el("summary", { textContent: t("failed.details") }), el("p", { className: "hint", textContent: t("done.manage") }), log.querySelector("pre")),
    ];
  }

  const MARKS = { run: "", done: "✔", fail: "✘", wait: "" };

  /** Postęp instalacji bez przebudowy widoku: pasek płynnie rośnie, animacje nie startują od nowa. */
  function updateInstall() {
    const section = byId("page");
    const elapsed = Date.now() - progress.startedAt;
    const value = percent();
    section.querySelector(".bar i").style.width = `${value}%`;
    section.querySelector(".bar").setAttribute("aria-valuenow", String(value));
    section.querySelector(".numbers strong").textContent = `${value}%`;
    section.querySelector(".elapsed").textContent = t("progress.elapsed", { time: clock(elapsed) });
    const tip = t(`tip.${1 + (Math.floor(elapsed / 9000) % TIPS)}`);
    const tipText = section.querySelector(".tip p");
    if (tipText.textContent !== tip) {
      tipText.textContent = tip;
      tipText.classList.remove("fade");
      void tipText.offsetWidth;
      tipText.classList.add("fade");
    }
    section.querySelectorAll(".steps li").forEach((li, i) => {
      const s = progress.states[steps[i]] ?? "wait";
      if (li.className === s) return;
      li.className = s;
      li.querySelector(".mark").textContent = MARKS[s];
    });
    const pre = section.querySelector("pre");
    if (pre.closest("details").open) pre.textContent = progress.lines.slice(-200).join("\n");
  }

  function render() {
    const running = page === "install" && !progress.result && !progress.error;
    if (running && byId("page").dataset.page === "install-run") return updateInstall();
    const focused = document.activeElement?.name;
    const open = byId("page").querySelector("details")?.open;
    document.documentElement.lang = lang;
    document.title = t("title");
    byId("title").textContent = t("title");
    byId("lang").textContent = lang === "pl" ? "EN" : "PL";
    const all = pages();
    const index = page === "install" ? all.length : all.indexOf(page);
    byId("rail").replaceChildren(...[...all, "install"].map((_, i) => el("li", { className: i < index ? "past" : i === index ? "now" : "" })));
    const heading = page === "welcome" || (page === "install" && progress.result) ? null : page === "install" && progress.error ? t("failed.title") : t(page === "admin" && flow === "quick" ? "page.password" : `page.${page}`);
    const section = byId("page");
    section.dataset.page = running ? "install-run" : page;
    section.replaceChildren(...[heading && el("h2", { textContent: heading }), ...views[page]().flat()].filter(Boolean));
    const details = section.querySelector("details");
    if (details && open) details.open = true;
    if (focused) section.querySelector(`input[name="${focused}"]`)?.focus();

    const back = byId("back");
    const next = byId("next");
    const finished = page === "install" && (progress.result || progress.error);
    const last = all[all.length - 1];
    back.hidden = page === "welcome" || (page === "install" && !progress.error);
    back.textContent = t(page === "install" ? "nav.retry" : "nav.back");
    next.hidden = page === "install" && !finished;
    next.textContent = t(page === "install" ? "nav.close" : page === last ? "nav.install" : "nav.next");
    next.disabled = page === "welcome" && blocked();
    next.classList.toggle("go", page === last);
    if (running) updateInstall();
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

  /** Błędy, które widać od razu, bez pytania instalatora. */
  function localErrors() {
    if (page !== "admin") return [];
    if (!config.adminPassword && needsPassword() && flow === "quick") return [{ field: "adminPassword", code: "required" }];
    if (config.adminPassword && password2 !== config.adminPassword) return [{ field: "adminPassword2", code: "mismatch" }];
    return [];
  }

  async function forward() {
    if (page === "install") {
      await api("/api/quit", {});
      byId("page").replaceChildren(el("div", { className: "finish" }, el("div", { className: "tick" }), el("p", { className: "lead", textContent: t("done.close_hint") })));
      byId("back").hidden = byId("next").hidden = true;
      return;
    }
    if (page === "welcome" && blocked()) return;
    errors = localErrors();
    if (errors.length) return render();
    const all = pages();
    const last = page === all[all.length - 1];
    const { data } = await api("/api/validate", config);
    steps = data.plan;
    errors = data.errors.filter((e) => last || PAGE_FIELDS[page].includes(e.field));
    if (errors.length) {
      if (last) {
        const target = all.find((p) => PAGE_FIELDS[p].includes(errors[0].field));
        if (!target) {
          // błąd w polu, którego szybka ścieżka nie pokazuje: przejdź do własnych ustawień
          flow = "custom";
          page = pages().find((p) => PAGE_FIELDS[p].includes(errors[0].field)) ?? "welcome";
        } else page = target;
      }
      return render();
    }
    if (last) {
      const { status, data: started } = await api("/api/install", config);
      if (status !== 202) return render();
      steps = started.plan;
      progress = { states: {}, lines: [], result: null, error: null, startedAt: Date.now() };
      page = "install";
      render();
      return poll();
    }
    page = all[all.indexOf(page) + 1];
    render();
    byId("page").querySelector("input:not([type=radio]):not([type=checkbox]):not([readonly])")?.focus();
  }

  byId("next").addEventListener("click", () => forward());
  byId("back").addEventListener("click", () => {
    errors = [];
    const all = pages();
    page = page === "install" ? all[all.length - 1] : all[all.indexOf(page) - 1];
    render();
  });
  byId("lang").addEventListener("click", () => {
    lang = lang === "pl" ? "en" : "pl";
    byId("page").dataset.page = "";
    render();
  });
  byId("page").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.tagName === "INPUT") forward();
  });
  // licznik czasu i ciekawostki odświeżają się także między odpowiedziami instalatora
  setInterval(() => {
    if (page === "install" && !progress.result && !progress.error) render();
  }, 1000);

  api("/api/state").then(({ status, data }) => {
    if (status !== 200) {
      byId("page").textContent = "401";
      return;
    }
    state = data;
    lang = data.lang;
    base = data.config;
    applyFlow();
    render();
    if (data.running) {
      page = "install";
      progress.startedAt = Date.now();
      poll();
    }
  });
})();

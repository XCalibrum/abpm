// SPDX-License-Identifier: LicenseRef-ABPM
// Kreator w terminalu: serwery bez pulpitu i instalacja nienadzorowana (--yes).
import { createInterface } from "node:readline";
import { Writable } from "node:stream";
import { validate } from "./lib/config.mjs";
import { checks, install, plan } from "./lib/steps.mjs";
import { offlineBundle } from "./lib/system.mjs";
import { translator } from "./lib/texts.mjs";

const color = (code) => (text) => (process.stdout.isTTY && !process.env.NO_COLOR ? `\x1b[${code}m${text}\x1b[0m` : text);
const bold = color("1");
const dim = color("2");
const green = color("32");
const red = color("31");
const cyan = color("36");

function prompter() {
  let muted = false;
  const output = new Writable({
    write(chunk, _encoding, done) {
      if (!muted) process.stdout.write(chunk);
      done();
    },
  });
  const rl = createInterface({ input: process.stdin, output, terminal: Boolean(process.stdin.isTTY) });
  const lines = rl[Symbol.asyncIterator]();
  return {
    async ask(question, { secret = false } = {}) {
      process.stdout.write(question);
      muted = secret;
      const { value, done } = await lines.next();
      muted = false;
      if (secret) process.stdout.write("\n");
      if (done) throw new Error("stdin");
      return value.trim();
    },
    close: () => rl.close(),
  };
}

async function questions(config, t, io) {
  const text = async (field, { secret = false } = {}) => {
    const hint = t(`${field}.hint`);
    if (hint !== `${field}.hint`) console.log(dim(`  ${hint}`));
    const current = String(config[field] ?? "");
    const answer = await io.ask(`${bold(t(field))}${current && !secret ? dim(` [${current}]`) : ""}: `, { secret });
    if (answer) config[field] = typeof config[field] === "number" ? Number(answer) : answer;
  };
  const choice = async (field, options) => {
    console.log(`\n${bold(t(field))}`);
    options.forEach((o, i) => console.log(`  ${cyan(i + 1)}. ${t(`${field}.${o}`)}  ${dim(t(`${field}.${o}_hint`))}`));
    const answer = await io.ask(`  ${dim(`[${options.indexOf(config[field]) + 1}]`)}: `);
    config[field] = options[Number(answer) - 1] ?? config[field];
  };
  const toggle = async (field) => {
    console.log(dim(`  ${t(`${field}.hint`)}`));
    const answer = (await io.ask(`${bold(t(field))} ${dim(`[${t(config[field] ? "yes" : "no")}]`)}: `)).toLowerCase();
    if (answer) config[field] = ["y", "yes", "t", "tak"].includes(answer);
  };

  await choice("mode", ["app", "bridge"]);
  if (config.mode === "bridge") {
    await text("bridgeTarget");
    await text("bridgePort");
  } else {
    await choice("access", ["network", "local"]);
    await text("port");
    await text("publicUrl");
    await text("dataDir");
    await choice("database", ["sqlite", "postgres"]);
    if (config.database === "postgres") await text("databaseUrl");
    await text("adminPassword", { secret: true });
    await toggle("bridge");
    if (config.bridge) {
      await text("bridgePort");
      await text("bridgeUrl");
    }
  }
  if (config.mode === "app") {
    if (offlineBundle()) console.log(dim(`  ${t("openhands.bundled")}`));
    else await toggle("openhands");
  }
  await toggle("autostart");
  // skrót tylko tam, gdzie jest pulpit (install.mjs wyłącza go na serwerze)
  if (config.mode === "app" && config.shortcut) await toggle("shortcut");
}

/** Zwraca kod wyjścia. */
export async function runCli(config, { lang, yes }) {
  const t = translator(lang);
  console.log(`\n${bold(cyan(t("title")))}\n`);
  const state = checks();
  for (const check of state) {
    const detail = ["missing", "logged_in", "not_logged_in"].includes(check.detail) ? t(`check.${check.detail}`) : check.detail;
    console.log(`  ${check.ok ? green("✔") : check.required ? red("✘") : "!"} ${t(`check.${check.id}`)} ${dim(detail)}`);
    if (!check.ok) console.log(dim(`    ${t(`check.${check.id}_hint`)}`));
  }
  if (state.some((c) => c.required && !c.ok)) return 1;

  const report = () => {
    const errors = validate(config);
    for (const e of errors) console.log(red(`  ${t(e.field)}: ${t(`error.${e.code}`)}`));
    return errors.length === 0;
  };
  if (yes) {
    if (!report()) return 1;
  } else {
    const io = prompter();
    try {
      console.log(dim(`\n${t("cli.intro")}`));
      do {
        await questions(config, t, io);
      } while (!report());
      const answer = (await io.ask(`\n${bold(t("cli.confirm"))} `)).toLowerCase();
      if (answer && !["y", "yes", "t", "tak"].includes(answer)) {
        console.log(t("cli.cancelled"));
        return 1;
      }
    } finally {
      io.close();
    }
  }

  const total = plan(config).length;
  let number = 0;
  const lines = [];
  console.log("");
  try {
    const result = await install(config, (event) => {
      if (event.type === "log") {
        lines.push(event.line);
        return;
      }
      if (event.state === "run") {
        number += 1;
        process.stdout.write(`  ${dim(`${number}/${total}`)} ${t(`step.${event.id}`)}...${process.stdout.isTTY ? "" : "\n"}`);
      } else if (process.stdout.isTTY) {
        process.stdout.write(`\r\x1b[2K  ${event.state === "done" ? green("✔") : red("✘")} ${t(`step.${event.id}`)}\n`);
      }
    });
    console.log(`\n${green(bold(t(config.mode === "bridge" ? "done.bridge_title" : "done.title")))}  ${cyan(result.url)}`);
    if (result.admin) console.log(t(`done.admin_${result.admin.state}`, result.admin));
    for (const note of result.notes) console.log(`! ${t(note)}`);
    console.log(dim(t("done.manage")));
    return 0;
  } catch (error) {
    console.log(`\n${red(bold(t("failed.title")))}`);
    if (error.code) console.log(t(`failed.${error.code}`, error));
    console.log(dim([...lines.slice(-25), error.message].join("\n")));
    return 1;
  }
}

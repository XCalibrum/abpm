// SPDX-License-Identifier: LicenseRef-ABPM
// Wysyła paczki z docs/marketplace/<adres>/ do zakładki „Free MarketPlace” w rejestrze licencji.
// Rejestr nie ma API, więc skrypt robi to samo co formularz: wgrywa plik, zapisuje opisy PL i EN, kategorię i publikuje.
// Ponowne uruchomienie aktualizuje te same pozycje (adres pozycji = pole slug z meta.json).
//
//   node scripts/market-publish.mjs                 wszystkie paczki do http://localhost:8400
//   node scripts/market-publish.mjs paczka-nbp      tylko wskazana
//   node scripts/market-publish.mjs --dry           tylko sprawdza pliki, nic nie wysyła
//   MARKET_REGISTRY=http://192.168.1.16:8400 node scripts/market-publish.mjs
//
// Pliki pack.json powstają z `MARKET_WRITE=1 pytest modules/transfer/tests/test_market_packs.py` w backend.
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..", "docs", "marketplace");
const args = process.argv.slice(2);
const dry = args.includes("--dry");
const only = args.filter((a) => !a.startsWith("--"));
const registry = (process.env.MARKET_REGISTRY || "http://localhost:8400").replace(/\/$/, "");
const KINDS = ["package", "guide", "agent", "process", "mcp", "skill", "knowledge", "service", "page", "object", "bundle"];
const CATEGORIES = ["dev", "finance", "connectors", "automation", "guides", "xbpm"];

const fail = (message) => {
  console.error(`Błąd: ${message}`);
  process.exit(1);
};

/** Wczytuje i sprawdza jedną paczkę z katalogu. */
export function load(dir) {
  const read = (name) => readFileSync(join(dir, name), "utf8");
  const meta = JSON.parse(read("meta.json"));
  const need = (cond, what) => cond || fail(`${meta.slug || dir}: ${what}`);
  need(/^[a-z0-9][a-z0-9-]{1,58}$/.test(meta.slug), "slug musi mieć małe litery, cyfry i myślniki");
  need(KINDS.includes(meta.kind), `nieznany rodzaj ${meta.kind}`);
  need(CATEGORIES.includes(meta.category), `nieznana kategoria ${meta.category}`);
  for (const lang of ["pl", "en"]) {
    need(meta.name?.[lang] && meta.summary?.[lang], `brak nazwy albo streszczenia (${lang})`);
  }
  const text = { pl: read("pl.md").trim(), en: read("en.md").trim() };
  need(text.pl && text.en, "brak opisu pl.md albo en.md");
  const file = read("pack.json");
  JSON.parse(file);
  for (const [name, value] of Object.entries({ ...meta.name, ...meta.summary, ...text })) {
    need(!/[—]/.test(value), `myślnik „—” w tekście ${name}`);
  }
  return { meta, text, file };
}

const post = (path, form) => fetch(registry + path, { method: "POST", body: form, redirect: "manual" });

async function page(path) {
  const res = await fetch(registry + path);
  if (!res.ok) fail(`${path}: ${res.status}`);
  return res.text();
}

/** Pozycje już dodane do rejestru: adres (slug) → numer. */
async function existing() {
  const list = await page("/marketplace");
  const ids = [...new Set([...list.matchAll(/href="\/marketplace\/(\d+)"/g)].map((m) => m[1]))];
  const found = new Map();
  for (const id of ids) {
    const html = await page(`/marketplace/${id}`);
    const slug = html.match(/<code>\/marketplace\/([a-z0-9-]+)<\/code>/)?.[1];
    if (slug) found.set(slug, id);
  }
  return found;
}

async function publish({ meta, text, file }, known) {
  let id = known.get(meta.slug);
  const upload = new FormData();
  upload.set("file", new Blob([file], { type: "application/json" }), `${meta.slug}.json`);
  if (id) {
    const res = await post(`/marketplace/${id}/plik`, upload);
    if (res.status !== 303) fail(`${meta.slug}: podmiana pliku (${res.status})`);
  } else {
    upload.set("name", meta.slug); // adres pozycji powstaje z nazwy przy dodaniu, nazwę wyświetlaną ustawia zapis niżej
    const res = await post("/marketplace/nowy", upload);
    id = res.headers.get("location")?.match(/\/marketplace\/(\d+)/)?.[1];
    if (res.status !== 303 || !id) fail(`${meta.slug}: dodanie (${res.status})`);
  }
  const form = new URLSearchParams({
    version: meta.version,
    category: meta.category,
    content_lang: meta.lang === "en" ? "en" : "pl",
    sort: String(meta.sort ?? 100),
    name_pl: meta.name.pl,
    name_en: meta.name.en,
    summary_pl: meta.summary.pl,
    summary_en: meta.summary.en,
    description_pl: text.pl,
    description_en: text.en,
    action: "publish",
  });
  if (meta.featured) form.set("featured", "1");
  const saved = await fetch(`${registry}/marketplace/${id}`, { method: "POST", body: form, redirect: "manual" });
  const where = saved.headers.get("location") || "";
  if (saved.status !== 303) fail(`${meta.slug}: zapis (${saved.status})`);
  const notice = decodeURIComponent(where.split("info=")[1] || "").replace(/\+/g, " ");
  if (!notice.startsWith("Opublikowane")) fail(`${meta.slug}: ${notice}`);
  console.log(`✓ ${meta.slug} (${meta.kind}, ${meta.category}) opublikowane, pozycja ${id}`);
}

const dirs = readdirSync(root)
  .filter((d) => statSync(join(root, d)).isDirectory() && existsSync(join(root, d, "meta.json")))
  .filter((d) => !only.length || only.includes(d));
if (!dirs.length) fail("nie ma paczek do wysłania");
const packs = dirs.map((d) => load(join(root, d)));
console.log(`Sprawdzone pliki: ${packs.length}. Rejestr: ${registry}${dry ? " (próba, bez wysyłania)" : ""}`);
if (!dry) {
  const known = await existing();
  for (const pack of packs) await publish(pack, known);
}

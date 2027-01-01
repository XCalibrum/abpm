// SPDX-License-Identifier: LicenseRef-ABPM
import { describe, expect, it } from "vitest";
import app from "../../../App.tsx?raw";
import { ROUTES, TABS, UNTRANSLATED, type Kind } from "../routes";
import { EMPTY_NAMES, findRoute, MAX_SLUG, parseAddress, refsOf, slug, toAddress, toSentence, VARIANTS, withQuery, type Lang, type Names } from "../translate";

const appRoutes = [...app.matchAll(/<Route path="([^"]+)"/g)].map((m) => m[1]!);

/** Zmyślony identyfikator, inny dla każdego parametru. */
const uuid = (n: number) => `${String(n).padStart(8, "0")}-1111-4222-8333-444455556666`;

/** Przykładowa ścieżka kanoniczna wpisu: identyfikatory elementów jako UUID, reszta jako zwykłe segmenty. */
function sample(route: string) {
  const entry = ROUTES.find((e) => e.route === route)!;
  let n = 0;
  const ids: { kind: Kind; id: string; param: string }[] = [];
  const path = route.split("/").map((part) => {
    if (!part.startsWith(":")) return part;
    const param = part.slice(1);
    const kind = entry.kinds[param];
    if (!kind) return `x_${param}`;
    const id = uuid(++n);
    ids.push({ kind, id, param });
    return id;
  });
  return { entry, path: `/${path.join("/")}`, ids };
}

/** Nazwy wszystkich elementów ścieżki, jak po odpowiedzi serwera. */
function known(ids: { kind: Kind; id: string; param: string }[], editable: boolean): Names {
  const short = (id: string) => id.slice(0, 8);
  const objectId = ids.find((i) => i.param === "objectId")?.id;
  return {
    segment: (_k, id) => `zolta-nazwa-${short(id)}`,
    editable: () => editable,
    parent: (_k, _id, param) => (param === "objectId" ? objectId : undefined),
    id: (kind, ref) => ids.find((i) => i.kind === kind && (short(i.id) === ref || i.id === ref))?.id,
  };
}

describe("tabela adresów", () => {
  it("ma wpis dla każdej trasy z App.tsx", () => {
    expect(appRoutes.length).toBeGreaterThan(130);
    const listed = new Set([...ROUTES.map((e) => e.route), ...UNTRANSLATED]);
    expect(appRoutes.filter((route) => !listed.has(route))).toEqual([]);
  });

  it("nie ma wpisów bez trasy (poza literałami „new” i „_new”)", () => {
    const matches = (route: string) =>
      appRoutes.some((r) => {
        const a = r.split("/");
        // trasa pod gwiazdką (ekrany dodatków) obejmuje wszystko pod swoim początkiem
        // parametr przed gwiazdką może być w tabeli dosłowny (konkretny dodatek, np. „addons/pilot”)
        if (a.at(-1) === "*") return a.slice(0, -1).every((part, i) => part === route.split("/")[i] || (part.startsWith(":") && route.split("/")[i] !== undefined));
        const b = route.split("/");
        return a.length === b.length && a.every((part, i) => part === b[i] || (part.startsWith(":") && (b[i] === "new" || b[i] === "_new")));
      });
    expect(ROUTES.filter((e) => !matches(e.route)).map((e) => e.route)).toEqual([]);
    expect(new Set(ROUTES.map((e) => e.route)).size).toBe(ROUTES.length);
  });

  it("zdania nie powtarzają się i nie zasłaniają jedno drugiego", () => {
    const overlap = (a: string, b: string) => {
      const x = a.split("/");
      const y = b.split("/");
      return x.length === y.length && x.every((p, i) => p.startsWith(":") || y[i]!.startsWith(":") || p === y[i]);
    };
    const clashes: string[] = [];
    for (let i = 0; i < VARIANTS.length; i++)
      for (let j = i + 1; j < VARIANTS.length; j++)
        if (overlap(VARIANTS[i]!.pattern, VARIANTS[j]!.pattern)) clashes.push(`${VARIANTS[i]!.pattern} ~ ${VARIANTS[j]!.pattern}`);
    expect(clashes).toEqual([]);
  });

  it("zdania nie zajmują adresów kanonicznych ani adresów serwera", () => {
    const reserved = new Set([...appRoutes.map((r) => r.split("/")[0]!), "api", "public", "oauth", "assets", "desktop", "icons", "addons", ".well-known"]);
    expect(VARIANTS.filter((v) => reserved.has(v.pattern.split("/")[0]!)).map((v) => v.pattern)).toEqual([]);
    expect(VARIANTS.filter((v) => !v.pattern.split("/").every((p) => p.startsWith(":") || /^[a-z0-9-]+$/.test(p)))).toEqual([]);
  });

  it.each(ROUTES.map((e) => e.route))("%s tam i z powrotem", (route) => {
    const { path, ids } = sample(route);
    for (const lang of ["pl", "en"] as Lang[]) {
      // zanim nazwa jest znana: pełny identyfikator
      const bare = toSentence(path, lang, EMPTY_NAMES);
      expect(bare).not.toBe(path);
      expect(parseAddress(bare, EMPTY_NAMES).canonical).toBe(path);
      // po poznaniu nazwy: nazwa i skrót, w obu wariantach dostępu
      for (const editable of [true, false]) {
        const names = known(ids, editable);
        const named = toSentence(path, lang, names);
        expect(parseAddress(named, names).canonical).toBe(path);
        expect(toSentence(parseAddress(named, names).canonical!, lang, names)).toBe(named);
      }
    }
  });
});

describe("tłumaczenie", () => {
  const id = "3f2a91c4-0000-4000-8000-000000000001";
  const names: Names = {
    segment: () => "urlopy-3f2a91c4",
    editable: () => true,
    parent: () => undefined,
    id: (_k, ref) => (ref === "3f2a91c4" || ref === id ? id : undefined),
  };

  it("robi zdania w obu językach i rozumie stary adres", () => {
    expect(toSentence(`/processes/${id}`, "pl", names)).toBe("/edytuje/proces/urlopy-3f2a91c4");
    expect(toSentence(`/processes/${id}`, "en", names)).toBe("/editing/process/urlopy-3f2a91c4");
    expect(toSentence("/config/objects/new", "pl", names)).toBe("/dodaje/obiekt");
    expect(parseAddress("/editing/process/urlopy-3f2a91c4", names).canonical).toBe(`/processes/${id}`);
    expect(parseAddress(`/processes/${id}`, names).canonical).toBe(`/processes/${id}`);
  });

  it("zakładkę i podzakładkę niesie końcówka zdania, reszta zapytania zostaje", () => {
    const back = (path: string, search: string) => {
      const shown = toAddress(path, search, "pl", names);
      const parsed = parseAddress(shown.pathname, names);
      return [`${shown.pathname}${shown.search}`, `${parsed.canonical}${withQuery(parsed.query, shown.search)}`];
    };
    expect(back("/usage", "?tab=user")).toEqual(["/przegladam/zuzycie/zakladka/uzytkownik", "/usage?tab=user"]);
    expect(back("/settings", "?tab=system&api_client=new")).toEqual(["/edytuje/ustawienia/zakladka/system?api_client=new", "/settings?tab=system&api_client=new"]);
    expect(back("/settings", "?tab=mail&mail=templates")).toEqual(["/edytuje/ustawienia/zakladka/poczta/szablony", "/settings?tab=mail&mail=templates"]);
    expect(back("/settings", "?cli=copilot")).toEqual(["/edytuje/ustawienia/zakladka/cli/copilot", "/settings?tab=cli&cli=copilot"]);
    expect(back("/usage", "?days=7")).toEqual(["/przegladam/zuzycie?days=7", "/usage?days=7"]);
    expect(toAddress("/addons/udm/przestrzen/1/2/3", "?tab=a", "pl", names).search).toBe("?tab=a");
  });

  it("słowa zakładek wracają do tych samych wartości w obu językach", () => {
    for (const value of Object.keys(TABS))
      for (const lang of ["pl", "en"] as Lang[]) expect(parseAddress(toAddress("/usage", `?tab=${value}`, lang, names).pathname, names).query).toBe(`tab=${value}`);
  });

  it("rozstrzyga identyfikator, nazwa jest ozdobą", () => {
    expect(parseAddress("/edytuje/proces/zupelnie-inna-nazwa-3f2a91c4", names).canonical).toBe(`/processes/${id}`);
    expect(parseAddress("/edytuje/proces/3f2a91c4", names).canonical).toBe(`/processes/${id}`);
  });

  it("nieznany skrót czeka na serwer", () => {
    expect(parseAddress("/edytuje/proces/urlopy-99999999", names)).toEqual({ pending: [{ kind: "process", ref: "99999999" }] });
  });

  it("rekord bez obiektu w zdaniu, gdy serwer powiedział, czyj jest", () => {
    const objectId = uuid(7);
    const record = uuid(8);
    const store: Names = {
      segment: (kind) => (kind === "record" ? "anna-nowak-00000008" : "klienci-00000007"),
      editable: () => true,
      parent: () => objectId,
      id: (kind, ref) => (kind === "record" && ref === "00000008" ? record : undefined),
    };
    expect(toSentence(`/config/objects/${objectId}/data/${record}`, "pl", store)).toBe("/edytuje/rekord/anna-nowak-00000008");
    expect(parseAddress("/edytuje/rekord/anna-nowak-00000008", store).canonical).toBe(`/config/objects/${objectId}/data/${record}`);
    // pełny identyfikator bez obiektu (np. ktoś przyciął adres) też trzeba dopytać
    expect(parseAddress(`/edytuje/rekord/${record}`, EMPTY_NAMES)).toEqual({ pending: [{ kind: "record", ref: record }] });
  });

  it("bez prawa zmiany mówi „podgladam”", () => {
    const readOnly = { ...names, editable: () => false };
    expect(toSentence(`/processes/${id}`, "pl", readOnly)).toBe("/podgladam/proces/urlopy-3f2a91c4");
    expect(parseAddress("/viewing/process/urlopy-3f2a91c4", readOnly).canonical).toBe(`/processes/${id}`);
  });

  it("nie rusza adresów publicznych, OAuth, dodatków i nieznanych", () => {
    for (const path of ["/", "/public/form/abc123", "/public/password", "/oauth/authorize", "/addons/udm/przestrzen/1", "/queue", "/cokolwiek/innego"]) {
      expect(toSentence(path, "pl", names)).toBe(path);
      expect(parseAddress(path, names).canonical).toBe(path);
    }
  });

  it("skraca nazwę bez ogonków i nie tnie słowa w połowie", () => {
    expect(slug("Zażółć gęślą jaźń: Łódź & Öl (2026)")).toBe("zazolc-gesla-jazn-lodz-ol-2026");
    expect(slug("  ??? ")).toBe("");
    const long = slug("Obsługa reklamacji klientów hurtowych z regionu północno wschodniego wraz z załącznikami");
    expect(long.length).toBeLessThanOrEqual(MAX_SLUG);
    expect(long).toBe("obsluga-reklamacji-klientow-hurtowych-z-regionu-polnocno");
  });

  it("zna identyfikatory do nazwania, także nadrzędne", () => {
    expect(refsOf(`/agents/${uuid(1)}/chat/${uuid(2)}`)).toEqual([
      { kind: "agent", id: uuid(1) },
      { kind: "conversation", id: uuid(2) },
    ]);
    expect(findRoute("/processes/new")?.entry.pl).toBe("dodaje/proces");
  });
});

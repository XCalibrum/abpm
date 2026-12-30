// SPDX-License-Identifier: LicenseRef-ABPM
/** Paczka strony na zewnętrzny serwer: ZIP składany w przeglądarce z gotowych plików (`/page-package/`), pliku
 *  `config.js` z adresem XBPM i instrukcji. Bez kompresji, więc bez bibliotek. */

export interface PackageFile {
  name: string;
  data: Uint8Array;
}

export interface PackageConfig {
  /** adres XBPM albo mostu, bez ukośnika na końcu */
  address: string;
  /** token linku publicznego (ten sam, który widać w adresie strony gościa) */
  token: string;
  name: string;
}

const CRC = Array.from({ length: 256 }, (_, n) => {
  let c = n;
  for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
  return c >>> 0;
});

export function crc32(data: Uint8Array): number {
  let c = 0xffffffff;
  for (let i = 0; i < data.length; i++) c = (CRC[(c ^ data[i]!) & 0xff]! ^ (c >>> 8)) >>> 0;
  return (c ^ 0xffffffff) >>> 0;
}

/** Nagłówek rekordu ZIP: liczby little-endian o podanych rozmiarach (2 albo 4 bajty). */
function record(fields: [value: number, size: 2 | 4][]): Uint8Array {
  const out = new Uint8Array(fields.reduce((n, [, size]) => n + size, 0));
  const view = new DataView(out.buffer);
  let at = 0;
  for (const [value, size] of fields) {
    if (size === 2) view.setUint16(at, value, true);
    else view.setUint32(at, value, true);
    at += size;
  }
  return out;
}

export function zip(files: PackageFile[], now = new Date()): Uint8Array[] {
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = (Math.max(0, now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  const parts: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  for (const file of files) {
    const name = new TextEncoder().encode(file.name);
    const size = file.data.length;
    /** wersja, flagi (nazwy w UTF-8), bez kompresji, czas, data, suma, rozmiary, długości nazwy i dodatków */
    const common: [number, 2 | 4][] = [[20, 2], [0x0800, 2], [0, 2], [time, 2], [date, 2], [crc32(file.data), 4], [size, 4], [size, 4], [name.length, 2], [0, 2]];
    const local = record([[0x04034b50, 4], ...common]);
    parts.push(local, name, file.data);
    central.push(record([[0x02014b50, 4], [20, 2], ...common, [0, 2], [0, 2], [0, 2], [0, 4], [offset, 4]]), name);
    offset += local.length + name.length + size;
  }
  const dirSize = central.reduce((n, p) => n + p.length, 0);
  const end = record([[0x06054b50, 4], [0, 2], [0, 2], [files.length, 2], [files.length, 2], [dirSize, 4], [offset, 4], [0, 2]]);
  return [...parts, ...central, end];
}

/** `config.js`: jedyne miejsce z adresem. `<` jest zapisany jako `\u003c`, więc nazwa nie zamknie skryptu. */
export function configScript(config: PackageConfig): string {
  return `// XBPM: adres, z którym łączy się ta strona / the address this page connects to\nwindow.XBPM_PAGE = ${JSON.stringify(config, null, 2).replace(/</g, "\\u003c")};\n`;
}

export function readme({ address, name }: PackageConfig, site: string[]): string {
  const sites = (none: string) => site.join(", ") || none;
  return `${name}

PL
1. Rozpakuj ten plik ZIP.
2. Wgraj całą zawartość (index.html, config.js i katalog assets) na swój serwer, np. przez FTP. Może to być katalog
   główny strony albo dowolny podkatalog. PHP nie jest potrzebne, wystarczy zwykłe wystawianie plików.
3. Otwórz adres katalogu w przeglądarce.

Ważne:
- Dane strona pobiera z: ${address}. XBPM musi działać i być dostępny dla odwiedzających.
- Adres Twojej strony musi być na liście w XBPM (link publiczny strony, "Twoje strony"): ${sites("jeszcze brak, dodaj go przed otwarciem strony")}
- Wyłączenie linku publicznego albo "Zmień link" w XBPM od razu wyłącza też tę paczkę.
- Gdy zmieni się adres XBPM albo link, pobierz paczkę jeszcze raz i podmień pliki.
- Po zmianie strony w XBPM nic nie trzeba wgrywać. Nową paczkę pobierz tylko po aktualizacji XBPM.

EN
1. Unpack this ZIP file.
2. Upload everything (index.html, config.js and the assets folder) to your server, for example over FTP. It can be the
   site root or any subfolder. PHP is not needed, serving plain files is enough.
3. Open the folder address in a browser.

Important:
- The page loads its data from: ${address}. XBPM must be running and reachable for your visitors.
- The address of your site must be on the list in XBPM (public link of the page, "Your sites"): ${sites("none yet, add it before opening the page")}
- Turning off the public link or changing the link in XBPM turns this package off as well.
- If the XBPM address or the link changes, download the package again and replace the files.
- Changes to the page made in XBPM need no upload. Download a new package only after updating XBPM.
`;
}

const escapeHtml = (text: string) => text.replace(/[&<>"]/g, (ch) => `&#${ch.charCodeAt(0)};`);

/** Zbudowane pliki z tej instalacji XBPM. `null`, gdy ich nie ma. */
async function builtFiles(): Promise<PackageFile[] | null> {
  const get = async (name: string) => {
    const res = await fetch(`/page-package/${name}`, { cache: "no-store" });
    // brak pliku oddaje index.html aplikacji (routing), dlatego sprawdzamy też, co przyszło
    if (!res.ok || (!name.endsWith(".html") && res.headers.get("content-type")?.includes("text/html"))) throw new Error(name);
    return new Uint8Array(await res.arrayBuffer());
  };
  try {
    const names = JSON.parse(new TextDecoder().decode(await get("files.json"))) as string[];
    return await Promise.all(names.map(async (name) => ({ name, data: await get(name) })));
  } catch {
    return null;
  }
}

export async function buildPackage(config: PackageConfig, site: string[]): Promise<Blob | null> {
  const built = await builtFiles();
  if (!built) return null;
  const text = (s: string) => new TextEncoder().encode(s);
  const files = built.map((f) => {
    if (f.name !== "page-package.html") return f;
    const html = new TextDecoder()
      .decode(f.data)
      .replace(/<title>[^<]*<\/title>/, () => `<title>${escapeHtml(config.name)}</title>`)
      // po podmianie paczki przeglądarka nie bierze starego adresu z pamięci podręcznej
      .replace("./config.js", `./config.js?v=${Date.now()}`);
    return { name: "index.html", data: text(html) };
  });
  files.push({ name: "config.js", data: text(configScript(config)) }, { name: "CZYTAJ-README.txt", data: text(`\ufeff${readme(config, site)}`) });
  return new Blob(zip(files) as BlobPart[], { type: "application/zip" });
}

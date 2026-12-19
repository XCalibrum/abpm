// SPDX-License-Identifier: LicenseRef-ABPM
import { CompanyLogo } from "./CompanyLogo";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { Alert, InputField } from "@/modules/design_system";
import { api, humanMessage } from "@/shared/api";
import { cn } from "@/shared/cn";
import { useT } from "@/shared/i18n";
import { useCurrentUser } from "./CurrentUser";
import { OceanBackdrop } from "./OceanBackdrop";
import { readLoginShips } from "./loginShips";
import { LocaleSwitcher } from "./LocaleSwitcher";
import { LoginOctopus, type OctoMood } from "./LoginOctopus";
import { ClassicLogin } from "./LoginClassic";
import { useLook } from "@/shared/look";
import { SinkingShips, makeSunkShip, type SunkShip } from "./SinkingShip";

/** Tonące statki po błędnym haśle (morze rysuje `OceanBackdrop`). */
function SeaBackdrop({ sunk }: { sunk: SunkShip[] }) {
  return (
    <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
      <SinkingShips ships={sunk} />
    </div>
  );
}

/** Herb (znak XBPM) wyrżnięty w desce: obrys i głowa robota jako bruzdy, oczy zostają w kolorze deski. */
function CarvedCrest({ fill, eye }: { fill: string; eye: string }) {
  return (
    <g style={{ fill, stroke: fill }}>
      <rect x={1} y={1} width={30} height={30} rx={7} fill="none" strokeWidth={2} />
      <line x1={16} y1={3.5} x2={16} y2={8} strokeWidth={2} strokeLinecap="round" />
      <circle cx={16} cy={3.5} r={2} stroke="none" />
      <rect x={6} y={8} width={20} height={16} rx={5} stroke="none" />
      <circle cx={12} cy={16} r={2.4} style={{ fill: eye }} stroke="none" />
      <circle cx={20} cy={16} r={2.4} style={{ fill: eye }} stroke="none" />
      <rect x={11} y={27} width={10} height={2.5} rx={1.25} stroke="none" />
    </g>
  );
}

/** Tablica z nazwą statku: jaśniejsza deska przybita czterema gwoździami, na niej wyrżnięty herb i napis. Skaluje się razem z kadłubem. */
function NameBoard({ name }: { name: string }) {
  const plank = "var(--ship-plank)";
  const layers = [
    { dy: 1.2, fill: "rgb(255 228 180 / 0.9)" },
    { dy: -0.6, fill: "rgb(60 30 10 / 0.5)" },
    { dy: 0, fill: "var(--ship-carve)" },
  ];
  const nails = [[31, 93], [177, 90], [32, 123], [178, 120]] as const;
  return (
    <g transform="rotate(-2.4 104 107)">
      <rect x={24} y={89} width={162} height={40} rx={4} fill="rgb(0 0 0 / 0.35)" transform="translate(1.5 3)" />
      <rect x={24} y={87} width={162} height={40} rx={4} fill={plank} style={{ stroke: "var(--ship-dark)" }} strokeWidth={2} />
      <g style={{ stroke: "var(--ship-grain)" }} strokeWidth={0.9} fill="none" opacity={0.8}>
        <path d="M 28 96 C 70 94, 120 98, 182 95" />
        <path d="M 28 118 C 80 121, 130 116, 182 119" />
        <path d="M 120 104 c 6 -3, 14 -3, 18 1 c -5 3, -12 3, -18 -1 Z" />
      </g>
      {layers.map((l, i) => (
        <g key={i} transform={`translate(0 ${l.dy})`}>
          <g transform="translate(40 94) scale(0.8)">
            <CarvedCrest fill={l.fill} eye={plank} />
          </g>
          <text x={74} y={117} style={{ fill: l.fill }} fontFamily="Georgia, 'Times New Roman', serif" fontSize={25} fontWeight={700} letterSpacing={3.5}>
            {name}
          </text>
        </g>
      ))}
      {nails.map(([x, y]) => (
        <g key={`${x}-${y}`}>
          <circle cx={x} cy={y} r={2.6} fill="#3d3a36" />
          <circle cx={x - 0.7} cy={y - 0.7} r={1} fill="#b9b2a8" />
        </g>
      ))}
    </g>
  );
}

/** Druga, mniejsza deska pod nazwą statku: domena, do której pójdzie hasło. */
function DomainBoard({ domain }: { domain: string }) {
  const long = domain.length > 17;
  return (
    <g transform="rotate(-2.4 104 107)">
      <path d="M 52 127 L 52 134 M 156 126 L 156 133" strokeWidth={2} style={{ stroke: "var(--ship-dark)" }} />
      <rect x={30} y={133} width={150} height={24} rx={3} style={{ fill: "var(--ship-plank)", stroke: "var(--ship-dark)" }} strokeWidth={2} />
      <text x={105} y={150} textAnchor="middle" textLength={long ? 138 : undefined} lengthAdjust="spacingAndGlyphs" style={{ fill: "var(--ship-carve)" }} fontFamily="Georgia, 'Times New Roman', serif" fontSize={14} fontWeight={700}>
        {domain}
      </text>
    </g>
  );
}

/** Kadłub wraku: pokład z relingiem, deski, bulaje, pęknięcie, piasek i wodorosty. Nazwa statku (logotyp XBPM) na przybitej tablicy. */
function Hull({ name, domain }: { name: string; domain?: string }) {
  const id = useId().replace(/:/g, "");
  return (
    <svg aria-hidden viewBox="0 0 352 200" preserveAspectRatio="xMidYMax meet" className="absolute inset-0 h-full w-full overflow-visible">
      <defs>
        <linearGradient id={`${id}-wood`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" style={{ stopColor: "var(--ship-wood)" }} />
          <stop offset="1" style={{ stopColor: "var(--ship-wood-deep)" }} />
        </linearGradient>
        <linearGradient id={`${id}-sand`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#8f8466" />
          <stop offset="0.5" stopColor="#5d594b" />
          <stop offset="1" stopColor="#2a3436" />
        </linearGradient>
        <linearGradient id={`${id}-fadex`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0" stopColor="#000" />
          <stop offset="0.14" stopColor="#fff" />
          <stop offset="0.86" stopColor="#fff" />
          <stop offset="1" stopColor="#000" />
        </linearGradient>
        <mask id={`${id}-fade`} maskUnits="userSpaceOnUse" x="-150" y="150" width="652" height="80">
          <rect x="-150" y="150" width="652" height="80" fill={`url(#${id}-fadex)`} />
        </mask>
      </defs>
      <path className="login-weed" d="M 30 196 C 20 170, 40 150, 26 120 C 18 104, 30 92, 28 80" />
      <path className="login-weed" style={{ animationDelay: "-1.4s" }} d="M 330 196 C 342 166, 322 146, 336 116 C 344 100, 334 90, 338 76" />
      <path d="M 8 76 L 346 62 L 340 72 C 330 120, 302 156, 252 168 L 94 174 C 54 164, 24 126, 8 76 Z" fill={`url(#${id}-wood)`} />
      <g style={{ stroke: "var(--ship-seam)" }} strokeWidth={1.4} fill="none" opacity={0.7}>
        <path d="M 14 96 C 120 92, 240 88, 338 84" />
        <path d="M 22 116 C 120 112, 240 106, 332 102" />
        <path d="M 34 136 C 120 134, 230 128, 318 122" />
        <path d="M 54 154 C 130 154, 220 150, 296 144" />
      </g>
      <path d="M 8 76 L 346 62 L 346 68 L 10 82 Z" style={{ fill: "var(--ship-rail)" }} />
      <g style={{ stroke: "var(--ship-post)" }} strokeWidth={3} strokeLinecap="round">
        <path d="M 12 74 L 12 60 M 60 72 L 60 58 M 108 70 L 108 56 M 156 68 L 156 54 M 204 66 L 204 52 M 252 64 L 252 50 M 300 63 L 300 48" />
        <path d="M 10 60 L 160 54 M 196 52 L 340 46" />
      </g>
      <NameBoard name={name} />
      {domain && <DomainBoard domain={domain} />}
      {[212, 248, 284].map((x, i) => (
        <g key={x}>
          <circle cx={x} cy={134 - i * 2} r={9} fill="#123049" style={{ stroke: "var(--ship-brass)" }} strokeWidth={3} />
          <circle cx={x} cy={134 - i * 2} r={9} fill="#7fd3ff" className="login-porthole" style={{ animationDelay: `${i * -0.8}s` }} />
        </g>
      ))}
      {!domain && <path d="M 116 166 L 124 150 L 118 142 L 130 132 L 126 170 Z" fill="#1d1009" />}
      <path d="M -150 214 C -70 196, -10 176, 70 178 C 120 180, 140 170, 176 172 S 290 166, 350 176 C 410 186, 470 204, 502 214 L 502 220 L -150 220 Z" fill={`url(#${id}-sand)`} mask={`url(#${id}-fade)`} />
      <g mask={`url(#${id}-fade)`}>
        <path d="M 40 190 C 90 180, 150 184, 190 190" fill="none" stroke="#2c2a22" strokeWidth={1.6} opacity={0.5} />
        <path d="M 170 198 C 220 190, 280 192, 330 199" fill="none" stroke="#2c2a22" strokeWidth={1.4} opacity={0.4} />
        <ellipse cx={86} cy={190} rx={9} ry={4.2} fill="#58656b" />
        <ellipse cx={84} cy={188.6} rx={5} ry={2} fill="#8b979c" />
        <ellipse cx={300} cy={188} rx={13} ry={5.5} fill="#4c5a60" />
        <ellipse cx={297} cy={186} rx={7} ry={2.4} fill="#7a878c" />
        <ellipse cx={320} cy={192} rx={5} ry={2.6} fill="#66757a" />
        <path d="M 142 190 C 146 183, 156 183, 160 190 C 152 188, 148 188, 142 190 Z" fill="#d8c3a4" opacity={0.85} />
      </g>
    </svg>
  );
}

/** Ster: przycisk logowania. Obraca się na najechaniu, kręci się w trakcie logowania. */
function WheelIcon({ spinning }: { spinning: boolean }) {
  return (
    <svg aria-hidden viewBox="-50 -50 100 100" className={cn("login-wheel h-24 w-24 drop-shadow-lg", spinning && "login-wheel-spin")}>
      <g style={{ stroke: "var(--ship-dark)" }} strokeLinecap="round">
        {Array.from({ length: 8 }, (_, i) => (
          <g key={i} transform={`rotate(${i * 45})`}>
            <line x1={0} y1={0} x2={0} y2={-38} strokeWidth={5} style={{ stroke: "var(--ship-wood)" }} />
            <line x1={0} y1={-38} x2={0} y2={-47} strokeWidth={8} style={{ stroke: "var(--ship-post)" }} />
          </g>
        ))}
      </g>
      <circle r={30} fill="none" style={{ stroke: "var(--ship-post)" }} strokeWidth={9} />
      <circle r={30} fill="none" style={{ stroke: "var(--ship-rail)" }} strokeWidth={4} />
      <circle r={11} style={{ fill: "var(--ship-brass)", stroke: "var(--ship-brass-deep)" }} strokeWidth={2} />
      <circle r={4} style={{ fill: "var(--ship-brass-deep)" }} />
    </svg>
  );
}

/** Jedna strona logowania: wrak statku na dnie morza. Pola loginu i hasła to flagi na maszcie, ster loguje, a na rei siedzi ośmiornica.
 * Z `domain` hasło idzie do dostawcy tożsamości, a statek ma inne barwy i deskę z nazwą domeny. */
function LoginScene({ domain, expired, canReset }: { domain?: string; expired: boolean; canReset?: boolean }) {
  const t = useT();
  const titleId = useId();
  const { login } = useCurrentUser();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [focus, setFocus] = useState<"user" | "pass" | null>(null);
  const [oops, setOops] = useState(0);
  const [sunk, setSunk] = useState<SunkShip[]>([]);
  const sinkSeq = useRef(0);

  /** Każde błędne hasło topi statek: zostają tylko ostatnie kilka, najstarsy znika po skonczeniu animacji. */
  const sinkShip = useCallback(() => {
    const ship = makeSunkShip(++sinkSeq.current);
    setSunk((prev) => [...prev.slice(-3), ship]);
    window.setTimeout(() => setSunk((prev) => prev.filter((s) => s.key !== ship.key)), ship.dur * 1000 + 400);
  }, []);

  useEffect(() => {
    if (!oops) return;
    const id = window.setTimeout(() => setOops(0), 900);
    return () => window.clearTimeout(id);
  }, [oops]);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (busy) return;
    if (!username.trim() || !password) {
      setError(t("auth.fill_both"));
      setOops(Date.now());
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password, !!domain);
    } catch (err) {
      setError(humanMessage(err));
      setOops(Date.now());
      sinkShip();
    } finally {
      setBusy(false);
    }
  };

  const mood: OctoMood = oops ? "oops" : busy ? "happy" : focus === "pass" ? "shy" : focus === "user" ? "look-down" : "idle";

  return (
    <div className={cn("login-page relative grid min-h-screen place-items-center overflow-hidden p-4", domain && "login-domain")}>
      <SeaBackdrop sunk={sunk} />
      <CompanyLogo height={48} className="absolute left-4 top-4 z-10" />
      <div aria-hidden className="login-halo pointer-events-none absolute left-1/2 top-1/2 h-[34rem] w-[34rem] -translate-x-1/2 -translate-y-1/2 rounded-full" />
      <form
        onSubmit={submit}
        onFocus={(e) => {
          const el = e.target as EventTarget;
          setFocus(el instanceof HTMLInputElement ? (el.type === "password" ? "pass" : "user") : null);
        }}
        onBlur={() => setFocus(null)}
        noValidate
        aria-labelledby={titleId}
        className="login-rise login-ship pointer-events-auto relative z-10 w-full max-w-[22rem] [@media(min-width:640px)_and_(min-height:860px)]:scale-110 [@media(min-width:1024px)_and_(min-height:980px)]:scale-125"
      >
        <div aria-hidden className="login-mast" />
        <div aria-hidden className="login-yard" />
        <LoginOctopus mood={mood} realistic className="absolute left-0 top-0 z-20 w-48" />
        <div className={cn("relative z-10 space-y-3 pl-[104px] pt-[112px]", oops && "login-shake")}>
          <div className="login-paper login-flag">
            <InputField label={t(domain ? "auth.username" : "auth.username_or_email")} value={username} onChange={setUsername} autoComplete="username" required />
          </div>
          <div className="login-paper login-flag login-flag-2">
            <InputField label={t("auth.password")} value={password} onChange={setPassword} type="password" autoComplete="current-password" required />
          </div>
          {canReset && (
            <p className="text-right">
              <Link to="/public/password" className="login-paper login-note inline-block text-xs text-text underline">
                {t("auth.forgot")}
              </Link>
            </p>
          )}
          {(expired || error) && (
            <div className="login-paper login-note space-y-2">
              {expired && <Alert>{t("auth.session_expired")}</Alert>}
              {error && <Alert>{error}</Alert>}
            </div>
          )}
        </div>
        <div className="relative mt-14 h-[200px]">
          <h1 id={titleId} className="sr-only">
            {domain ? t("auth.domain_title", { domain }) : t("app.name")}
          </h1>
          <Hull name={t("app.name")} domain={domain} />
          <button type="submit" aria-busy={busy || undefined} className="login-helm group absolute right-2 top-[-38px] flex flex-col items-center rounded-full">
            <WheelIcon spinning={busy} />
            <span aria-hidden className="login-helm-post" />
            <span className="login-helm-label">{t("auth.login")}</span>
          </button>
        </div>
      </form>
    </div>
  );
}

const PAGE_COOKIE = "abpm_login_page";
/** Czas przejazdu między stronami, taki sam jak w `.login-slider` (index.css). */
const SLIDE_MS = 1400;

/** Ostatnio wybrana strona logowania, pamiętana w ciasteczku przez rok. */
function readPage(): "local" | "domain" {
  return document.cookie.split("; ").includes(`${PAGE_COOKIE}=domain`) ? "domain" : "local";
}

function savePage(page: "local" | "domain") {
  // przy zablokowanych ciasteczkach zapis jest pomijany i wybór działa do przeładowania
  document.cookie = `${PAGE_COOKIE}=${page}; path=/; max-age=${60 * 60 * 24 * 365}; SameSite=Lax`;
}

/** Pobiera z serwera domenę logowania i możliwość odzyskania hasła (`undefined` = jeszcze nie wiadomo). */
function useAuthStatus() {
  const [domain, setDomain] = useState<string | null | undefined>(undefined);
  const [canReset, setCanReset] = useState(false);
  useEffect(() => {
    api<{ domain?: string; password_reset?: boolean }>("/auth/status").then(
      (r) => {
        setDomain(r.domain ?? null);
        setCanReset(!!r.password_reset);
      },
      () => setDomain(null),
    );
  }, []);
  return { domain, canReset };
}

function ClassicLoginPage() {
  const { domain, canReset } = useAuthStatus();
  return <ClassicLogin domain={domain ?? null} canReset={canReset} />;
}

/** Ekran logowania: wrak na dnie morza albo klasyczna karta (Ustawienia, Logowanie). */
export function LoginPage() {
  return useLook() === "neuro" ? <ClassicLoginPage /> : <SeaLoginPage />;
}

/** Wrak na dnie morza. Gdy administrator włączył logowanie domenowe, cały widok przewija się na drugą stronę. */
function SeaLoginPage() {
  const t = useT();
  const { expired } = useCurrentUser();
  // undefined: jeszcze nie wiadomo, czy jest logowanie domenowe
  const [domain, setDomain] = useState<string | null | undefined>(undefined);
  const [page, setPage] = useState(readPage);
  const [canReset, setCanReset] = useState(false);
  // W trakcie przejazdu animacje obu stron stoją (płyną tylko wspólne ryby), inaczej przejazd się tnie.
  const [sliding, setSliding] = useState(false);

  useEffect(() => {
    if (!sliding) return;
    const id = window.setTimeout(() => setSliding(false), SLIDE_MS);
    return () => window.clearTimeout(id);
  }, [sliding, page]);

  useEffect(() => {
    api<{ domain?: string; password_reset?: boolean }>("/auth/status").then(
      (r) => {
        setDomain(r.domain ?? null);
        setCanReset(!!r.password_reset);
      },
      () => setDomain(null),
    );
  }, []);

  const onDomain = !!domain && page === "domain";
  const go = (next: "local" | "domain") => {
    setPage(next);
    savePage(next);
    setSliding(true);
  };

  // Zapamiętana strona domenowa: czekamy na odpowiedź i pokazujemy ją od razu, bez przejazdu ze strony lokalnej.
  if (domain === undefined && page === "domain") return <main aria-busy className="login-water login-domain min-h-screen" />;

  return (
    <main className={cn("relative min-h-screen overflow-hidden", sliding && "login-sliding")}>
      <LocaleSwitcher />
      {/* Jedno morze dla obu stron (przy stronie domenowej dzień płynnie przechodzi w zmierzch) i treść stron nad nim. */}
      <OceanBackdrop dusk={onDomain} ships={readLoginShips()} />
      <div className={cn("login-slider pointer-events-none flex min-h-screen", onDomain && "login-slider-domain")}>
        <div className="login-slide w-full shrink-0" data-active={!onDomain || undefined} data-testid="login-local">
          <LoginScene expired={expired && !onDomain} canReset={canReset} />
        </div>
        {domain && (
          <div className="login-slide w-full shrink-0" data-active={onDomain || undefined} data-testid="login-domain">
            <LoginScene domain={domain} expired={expired && onDomain} />
          </div>
        )}
      </div>
      {domain && (
        <button type="button" onClick={() => go(onDomain ? "local" : "domain")} className={cn("login-switch absolute top-1/2 z-30 flex -translate-y-1/2 items-center gap-2", onDomain ? "left-0 rounded-r-full" : "right-0 rounded-l-full")}>
          {onDomain && <ArrowLeft size={18} aria-hidden />}
          <span className="max-sm:sr-only">{t(onDomain ? "auth.to_local" : "auth.to_domain")}</span>
          {!onDomain && <ArrowRight size={18} aria-hidden />}
        </button>
      )}
    </main>
  );
}

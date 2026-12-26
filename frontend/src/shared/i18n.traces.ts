// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty śladów odczytu (ważność odczytu w formularzu operacji). PL i EN mają ten sam zestaw kluczy, dołącza je `shared/i18n.ts`. */

export const TRACES_PL: Record<string, string> = {
  "traces.fresh": "Ważność odczytu",
  "traces.fresh.info": "W tym czasie agent, który zada to samo pytanie, dostaje wcześniejszy wynik z informacją, ile ma sekund. Dotyczy tylko przebiegów tego samego właściciela, a każdy zapis w tej usłudze kasuje zapamiętane wyniki. Nie ustawiaj dla danych, które muszą być zawsze aktualne, np. kwot i stanów.",
  "traces.fresh.seconds": "Czas w sekundach",
  "traces.fresh.off": "wyłączone",
  "traces.counter": "Obsłużone wcześniejszym wynikiem: {hits} z {total} odczytów",
};

export const TRACES_EN: Record<string, string> = {
  "traces.fresh": "Read validity",
  "traces.fresh.info": "During this time, an agent that asks the same question gets the earlier result with its age in seconds. This applies only to runs of the same owner, and every write in this service clears the remembered results. Do not set it for data that must always be current, such as amounts and balances.",
  "traces.fresh.seconds": "Time in seconds",
  "traces.fresh.off": "off",
  "traces.counter": "Served with an earlier result: {hits} of {total} reads",
};

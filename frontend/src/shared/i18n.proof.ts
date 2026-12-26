// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty kroku „Wynik z dowodem” (przełącznik w kroku i wyrok w przebiegu). PL i EN mają ten sam zestaw kluczy, dołącza je `shared/i18n.ts`. */

export const PROOF_PL: Record<string, string> = {
  "proof.option": "Wynik z dowodem",
  "proof.option.info":
    "XBPM zestawia liczby, daty i numery z wyniku z odpowiedziami narzędzi i danymi wejściowymi. Gdy czegoś w nich nie ma, prosi agenta o jedną poprawkę, a potem oznacza to jako niepotwierdzone. Proces się nie zatrzymuje. Krok zużywa więcej tokenów.",
  "proof.title": "Sprawdzenie ze źródłami",
  "proof.info": "Mówi tylko, czy wartość jest w źródle albo wynika z niego działaniem. Nie ocenia, czy samo źródło ma rację.",
  "proof.confirmed": "Potwierdzone w źródle: {count}",
  "proof.unproven": "Niepotwierdzone w źródle: {count}",
  "proof.unchecked": "Nie do sprawdzenia: {count}",
  "proof.more": "i jeszcze {count}",
  "proof.failed": "Nie udało się sprawdzić tego wyniku ze źródłami.",
  "proof.fix.done": "Agent poprawił wynik po sprawdzeniu.",
  "proof.fix.rejected": "Poprawka agenta nie była lepsza, został pierwszy wynik.",
  "proof.fix.failed": "Poprawka się nie udała, został pierwszy wynik.",
  "proof.reason.not_in_sources": "nie ma w źródłach",
  "proof.reason.claim_refuted": "działanie daje inną wartość",
  "proof.reason.claim_unknown": "działania nie da się potwierdzić",
  "proof.reason.inherited": "niepotwierdzone już we wcześniejszym kroku",
  "proof.reason.declared": "własna wiedza agenta",
  "proof.reason.other_agent": "tylko z odpowiedzi innego agenta albo z pamięci",
};

export const PROOF_EN: Record<string, string> = {
  "proof.option": "Result with proof",
  "proof.option.info":
    "XBPM compares numbers, dates and identifiers in the result with tool responses and input data. When something is missing there, it asks the agent for one correction and then marks it as not confirmed. The process does not stop. The step uses more tokens.",
  "proof.title": "Check against sources",
  "proof.info": "It only says whether a value is in the source or can be calculated from it. It does not judge whether the source itself is right.",
  "proof.confirmed": "Confirmed in the source: {count}",
  "proof.unproven": "Not confirmed in the source: {count}",
  "proof.unchecked": "Cannot be checked: {count}",
  "proof.more": "and {count} more",
  "proof.failed": "This result could not be checked against the sources.",
  "proof.fix.done": "The agent corrected the result after the check.",
  "proof.fix.rejected": "The agent's correction was no better, so the first result stays.",
  "proof.fix.failed": "The correction failed, so the first result stays.",
  "proof.reason.not_in_sources": "not in the sources",
  "proof.reason.claim_refuted": "the calculation gives a different value",
  "proof.reason.claim_unknown": "the calculation cannot be confirmed",
  "proof.reason.inherited": "already not confirmed in an earlier step",
  "proof.reason.declared": "the agent's own knowledge",
  "proof.reason.other_agent": "only from another agent's answer or from memory",
};

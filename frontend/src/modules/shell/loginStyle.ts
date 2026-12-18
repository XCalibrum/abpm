// SPDX-License-Identifier: LicenseRef-ABPM
/** Wygląd ekranu logowania: `sea` (wrak, statki i ośmiornica) albo `classic` (spokojna karta jak na stronie portalu). Preferencja przeglądarki. */
export type LoginStyle = "sea" | "classic";

const KEY = "abpm.login.style";

export const readLoginStyle = (): LoginStyle => {
  try {
    return localStorage.getItem(KEY) === "classic" ? "classic" : "sea";
  } catch {
    return "sea";
  }
};

export const saveLoginStyle = (style: LoginStyle) => {
  try {
    localStorage.setItem(KEY, style);
  } catch {
    /* preferencja tylko na tę sesję */
  }
};

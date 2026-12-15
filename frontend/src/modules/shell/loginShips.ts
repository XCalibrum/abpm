// SPDX-License-Identifier: LicenseRef-ABPM
/** Czy ekran logowania pokazuje statki na horyzoncie (preferencja przeglądarki, przełącznik w Ustawieniach, zakładka Logowanie). */
const KEY = "abpm.login.ships";

export const readLoginShips = (): boolean => {
  try {
    return localStorage.getItem(KEY) !== "0";
  } catch {
    return true;
  }
};

export const saveLoginShips = (on: boolean) => {
  try {
    localStorage.setItem(KEY, on ? "1" : "0");
  } catch {
    /* preferencja tylko na tę sesję */
  }
};

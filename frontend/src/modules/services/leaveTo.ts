// SPDX-License-Identifier: LicenseRef-ABPM
/** Przejście poza aplikację (logowanie u dostawcy). Osobno, żeby testy mogły je podmienić. */
export const leaveTo = (url: string): void => window.location.assign(url);

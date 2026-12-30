// SPDX-License-Identifier: LicenseRef-ABPM
// Strona publiczna dodatku XBPM: cały wygląd robi moduł public.js dodatku (mount).
const [, addon, token] = location.pathname.match(/^\/public\/x\/([^/]+)\/([^/]+)\/?$/) || [];
const root = document.getElementById("root");
const locale = (navigator.language || "").toLowerCase().startsWith("pl") ? "pl" : "en";
const base = `/api/public-x/${addon}`;

import(`${base}/public.js`)
  .then((m) => m.mount(root, { api: `${base}/${token}`, token, locale }))
  .catch(() => {
    root.textContent = locale === "pl" ? "Nie ma takiej strony." : "This page does not exist.";
  });

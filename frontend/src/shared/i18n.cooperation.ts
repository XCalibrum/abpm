// SPDX-License-Identifier: LicenseRef-ABPM
/** Teksty współpracy: przyjmowanie zadań, obecność i konflikt zapisu. PL i EN mają ten sam zestaw kluczy. */

export const COOPERATION_PL: Record<string, string> = {
  "presence.editing": "{name} edytuje",
  "presence.editing_many": "Edytują: {names}",
  "claim.take": "Biorę to",
  "claim.mine": "Masz to zadanie od {time}",
  "claim.other": "Ma je: {name} (od {time})",
  "claim.release": "Oddaj",
  "claim.take_over": "Przejmij",
  "claim.take_over_title": "Przejąć zadanie?",
  "claim.take_over_confirm": "Teraz ma je {name}. Po przejęciu ta osoba nie wyśle odpowiedzi.",
  "claim.gone": "To zadanie zamknął już ktoś inny. Twój tekst zostaje na ekranie, możesz go skopiować.",
  "claim.next": "Następne zadanie",
  "process.sync.conflict": "Ktoś zmienił ten proces, zanim zapisały się Twoje zmiany.",
  "process.sync.stale": "Ktoś zmienił ten proces. Twoje zmiany zostają na ekranie.",
  "process.sync.load": "Wczytaj nową wersję",
  "process.sync.overwrite": "Zapisz mimo to",
  "process.sync.gone": "Ten element procesu usunął już ktoś inny.",
};

export const COOPERATION_EN: Record<string, string> = {
  "presence.editing": "{name} is editing",
  "presence.editing_many": "Editing: {names}",
  "claim.take": "I'll take it",
  "claim.mine": "Yours since {time}",
  "claim.other": "Taken by {name} (since {time})",
  "claim.release": "Release",
  "claim.take_over": "Take over",
  "claim.take_over_title": "Take over this task?",
  "claim.take_over_confirm": "{name} has it now. After you take over, they cannot send an answer.",
  "claim.gone": "Someone else has already closed this task. Your text stays on screen so you can copy it.",
  "claim.next": "Next task",
  "process.sync.conflict": "Someone changed this process before your changes were saved.",
  "process.sync.stale": "Someone changed this process. Your changes stay on screen.",
  "process.sync.load": "Load the new version",
  "process.sync.overwrite": "Save anyway",
  "process.sync.gone": "Someone else has already removed this part of the process.",
};

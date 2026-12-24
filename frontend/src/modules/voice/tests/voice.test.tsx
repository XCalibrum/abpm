// SPDX-License-Identifier: LicenseRef-ABPM
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockApi } from "@/test/utils";
import { dictationField, insertText } from "../field";
import { createSilenceDetector, encodeWav } from "../recorder";
import { VoiceLayer } from "../VoiceLayer";

const STATUS = { installed: true, installing: false, error: "", model: "M", download_mb: 800, max_seconds: 120 };

describe("XBPM Voice", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    Reflect.deleteProperty(navigator, "mediaDevices");
  });

  it("dyktować można do pól tekstowych, nie do haseł, liczb ani pól tylko do odczytu", () => {
    const make = (html: string) => {
      document.body.innerHTML = html;
      return dictationField(document.body.firstElementChild);
    };
    expect(make("<textarea></textarea>")).not.toBeNull();
    expect(make('<input type="text">')).not.toBeNull();
    expect(make('<div contenteditable="true"></div>')).not.toBeNull();
    for (const html of ['<input type="password">', '<input type="number">', "<textarea readonly></textarea>", '<input data-novoice type="text">']) expect(make(html)).toBeNull();
    document.body.innerHTML = "";
  });

  it("wstawia tekst w miejsce kursora z odstępem i zgłasza zmianę", () => {
    document.body.innerHTML = "<textarea>Raport</textarea>";
    const field = document.querySelector("textarea")!;
    const changed = vi.fn();
    field.addEventListener("input", changed);
    field.setSelectionRange(6, 6);
    expect(insertText(field, "za październik")).toBe(true);
    expect(field.value).toBe("Raport za październik");
    expect(changed).toHaveBeenCalled();
    document.body.innerHTML = "";
  });

  it("kończy po ciszy, gdy ktoś mówił, a bez mowy po 10 sekundach", () => {
    const heard = createSilenceDetector(60);
    expect(heard(0.1)).toBeNull();
    const after = Array.from({ length: 20 }, () => heard(0.001));
    expect(after.at(-1)).toBe("silence");
    const mute = createSilenceDetector(60);
    expect(Array.from({ length: 100 }, () => mute(0.001)).at(-1)).toBe("nothing");
  });

  it("zapisuje nagłówek WAV 16 kHz mono", async () => {
    const wav = encodeWav(new Float32Array(160));
    expect(wav.type).toBe("audio/wav");
    expect(wav.size).toBe(44 + 320);
  });

  it("mikrofon pokazuje się przy polu z kursorem tylko po instalacji dodatku", async () => {
    Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia: vi.fn() } });
    mockApi({ "GET /voice/status": () => ({ json: STATUS }) });
    const user = userEvent.setup();
    render(
      <>
        <label>
          Opis
          <textarea />
        </label>
        <VoiceLayer />
      </>,
    );
    await user.click(screen.getByRole("textbox", { name: "Opis" }));
    expect(await screen.findByRole("button", { name: "Dyktuj" })).toBeInTheDocument();
  });
});

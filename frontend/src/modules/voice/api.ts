// SPDX-License-Identifier: LicenseRef-ABPM
import { ApiError, api } from "@/shared/api";

export interface VoiceStatus {
  installed: boolean;
  installing: boolean;
  error: string;
  model: string;
  download_mb: number;
  max_seconds: number;
}

/** Instalacja albo usunięcie dodatku: warstwa mikrofonu odświeża stan bez przeładowania strony. */
export const VOICE_CHANGED = "abpm:voice-changed";

export const voiceStatus = () => api<VoiceStatus>("/voice/status");

/** Nagranie idzie jako surowy WAV (bez ośmiornicy zapisu: niczego nie zapisujemy). */
export async function transcribe(wav: Blob, signal?: AbortSignal): Promise<string> {
  const res = await fetch("/api/voice/transcribe", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav, signal });
  const data = (await res.json().catch(() => null)) as { text?: string; error?: { code?: string; message?: string } } | null;
  if (!res.ok || !data) throw new ApiError(res.status, data?.error?.code ?? "http_error", data?.error?.message ?? "errors.generic");
  return data.text ?? "";
}

#!/usr/bin/env python3
"""
Akal-Voice-ID v1.0 — Sovereign Offline Indonesian & Islamic Text-to-Speech Engine
Berbasis Pokka Rust Runtime (Apache 2.0) + Indonesian/Islamic Text Normalizer
+ Anti-Runaway EOS Guard + 5-Second Voice Cloning.
"""

import argparse
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf
from pokka import PokkaTTS

from normalizer_id import normalize_indonesian_tts


AUDIO_EXTS = {".wav", ".ogg", ".oga", ".mp3", ".flac", ".m4a", ".opus"}
VOICES_DIR = Path(__file__).resolve().parent / "voices"


class AkalVoiceEngine:
    def __init__(self, variant: str = "pokka", backend: str = "cpu", model_ref: str = "bgub/pokka"):
        self.variant = variant
        self.tts = PokkaTTS.from_pretrained(model_ref, variant=variant, backend=backend)
        self.sample_rate = self.tts.SAMPLE_RATE

    def encode_and_save_voice(self, audio_path: str, name: Optional[str] = None, max_seconds: float = 5.0):
        src = Path(audio_path)
        if not src.is_file():
            raise FileNotFoundError(f"Audio referensi tidak ditemukan: {audio_path}")

        tmp_wav = Path(f"/tmp/akal_voice_ref_{int(time.time())}.wav")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", str(self.sample_rate), str(tmp_wav)],
            check=True,
        )
        try:
            wav, sr = sf.read(str(tmp_wav), dtype="float32")
            if wav.ndim > 1:
                wav = wav.mean(axis=-1)
            # Trim leading/trailing silence & normalize peak to -1 dB for cleaner cloning
            non_sil = np.where(np.abs(wav) > 0.02)[0]
            if len(non_sil) > 0:
                pad = int(0.05 * sr)
                wav = wav[max(0, int(non_sil[0]) - pad):min(len(wav), int(non_sil[-1]) + pad)]
            peak = float(np.max(np.abs(wav))) if len(wav) else 0.0
            if peak > 1e-4:
                wav = wav / peak * 0.89
            latent = self.tts.encode_voice(wav, max_seconds=max_seconds, sample_rate=sr)
        finally:
            if tmp_wav.exists():
                tmp_wav.unlink()

        saved_path = None
        if name:
            VOICES_DIR.mkdir(parents=True, exist_ok=True)
            saved_path = VOICES_DIR / f"{name}.npy"
            np.save(saved_path, latent)
        return latent, saved_path

    def _prepare_voice(self, voice: Optional[str], max_seconds: float = 5.0):
        if not voice:
            return None
        p = Path(voice)
        # Cek preset lokal tersimpan di akal_voice/voices/<name>.npy
        if not p.is_file():
            local_npy = VOICES_DIR / f"{voice}.npy"
            if local_npy.is_file():
                return str(local_npy)
            return voice

        if p.suffix.lower() in AUDIO_EXTS:
            latent, _ = self.encode_and_save_voice(str(p), name=None, max_seconds=max_seconds)
            return latent
        return str(p)

    def _trim_and_normalize(self, wav: np.ndarray) -> np.ndarray:
        wav_np = np.asarray(wav, dtype=np.float32)
        if len(wav_np) == 0:
            return wav_np
        # Adaptive frame-RMS speech activity trim (removes leading/trailing room-tone hiss)
        win = max(1, int(0.05 * self.sample_rate))
        n_frames = len(wav_np) // win
        if n_frames > 2:
            frames = wav_np[: n_frames * win].reshape(n_frames, win)
            rms = np.sqrt(np.mean(frames ** 2, axis=1))
            noise_floor = float(np.percentile(rms, 20))
            peak_rms = float(np.max(rms))
            thresh = max(0.038, noise_floor * 1.8, peak_rms * 0.22)
            active = np.where(rms > thresh)[0]
            if len(active) > 0:
                pad_pre = int(0.15 * self.sample_rate)
                pad_post = int(0.22 * self.sample_rate)
                start_idx = max(0, int(active[0]) * win - pad_pre)
                end_idx = min(len(wav_np), (int(active[-1]) + 1) * win + pad_post)
                wav_np = wav_np[start_idx:end_idx]
        # Gentle peak normalization so Voice Note is loud & clear
        peak = float(np.max(np.abs(wav_np))) if len(wav_np) else 0.0
        if peak > 0.05:
            wav_np = wav_np * (0.85 / peak)
        return wav_np

    def synthesize(
        self,
        text: str,
        lang: str = "id",
        voice: Optional[str] = None,
        temp: float = 0.65,
        normalize: bool = True,
        max_clone_sec: float = 5.0,
    ):
        clean_text = normalize_indonesian_tts(text) if (normalize and lang == "id") else text.strip()
        word_count = max(1, len(clean_text.split()))
        max_expected_sec = max(6.0, word_count * 1.1 + 4.0)

        t0 = time.perf_counter()
        kwargs = {"lang": lang, "temp": temp}
        resolved_voice = self._prepare_voice(voice, max_seconds=max_clone_sec)
        if resolved_voice is not None:
            kwargs["voice"] = resolved_voice

        wav, info = self.tts.generate(clean_text, **kwargs)
        wav_np = np.asarray(wav, dtype=np.float32)
        rms = float(np.sqrt(np.mean(wav_np ** 2))) if len(wav_np) else 0.0
        hit_cap = any(c.get("hit_cap") for c in (info or {}).get("chunks", []))

        # Guard against silent/collapsed flow-matching decode (too-low temp or unlucky seed)
        if hit_cap or rms < 0.032 or (len(wav_np) / self.sample_rate) > max_expected_sec * 1.8:
            retry_kwargs = dict(kwargs)
            retry_kwargs["temp"] = max(0.7, temp + 0.15)
            retry_kwargs["seed"] = 1337
            wav2, info2 = self.tts.generate(clean_text, **retry_kwargs)
            wav2_np = np.asarray(wav2, dtype=np.float32)
            rms2 = float(np.sqrt(np.mean(wav2_np ** 2))) if len(wav2_np) else 0.0
            hit_cap2 = any(c.get("hit_cap") for c in (info2 or {}).get("chunks", []))
            if (not hit_cap2 and hit_cap) or (rms2 > rms * 1.25):
                wav_np, info = wav2_np, info2

        wav_np = self._trim_and_normalize(wav_np)

        gen_sec = time.perf_counter() - t0
        final_dur = len(wav_np) / self.sample_rate
        return {
            "wav": wav_np,
            "sample_rate": self.sample_rate,
            "normalized_text": clean_text,
            "audio_sec": round(final_dur, 2),
            "gen_sec": round(gen_sec, 2),
            "rtf_x": round(final_dur / (gen_sec + 1e-9), 2),
        }

    def save_wav(self, wav: np.ndarray, out_path: str):
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_path, wav, self.sample_rate)

    def save_ogg_opus(self, wav: np.ndarray, out_ogg: str):
        tmp_wav = str(out_ogg) + ".tmp.wav"
        self.save_wav(wav, tmp_wav)
        try:
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-i", tmp_wav, "-c:a", "libopus", "-b:a", "48k", str(out_ogg)],
                check=True,
            )
        finally:
            if os.path.exists(tmp_wav):
                os.remove(tmp_wav)


def main():
    parser = argparse.ArgumentParser(description="Akal-Voice-ID Offline Indonesian TTS CLI")
    parser.add_argument("text", help="Teks Bahasa Indonesia / Islami yang akan disuarakan")
    parser.add_argument("-o", "--out", default="akal_voice_out.wav", help="Path output (.wav atau .ogg)")
    parser.add_argument("-v", "--voice", default=None, help="Preset suara, nama lokal, .npy, atau path audio (.wav/.ogg/.mp3) untuk voice cloning")
    parser.add_argument("--save-voice", default=None, help="Simpan profil voice cloning dari -v ke akal_voice/voices/<nama>.npy")
    parser.add_argument("--lang", default="id", help="Kode bahasa (default: id)")
    parser.add_argument("--temp", type=float, default=0.65)
    args = parser.parse_args()

    eng = AkalVoiceEngine()
    voice_arg = args.voice
    if args.save_voice and args.voice and Path(args.voice).is_file():
        _, saved = eng.encode_and_save_voice(args.voice, name=args.save_voice)
        print(f"[AKAL-VOICE] Saved voice profile: {saved}")
        voice_arg = str(saved)

    res = eng.synthesize(args.text, lang=args.lang, voice=voice_arg, temp=args.temp)
    if args.out.lower().endswith(".ogg"):
        eng.save_ogg_opus(res["wav"], args.out)
    else:
        eng.save_wav(res["wav"], args.out)

    print(f"[AKAL-VOICE] Text : {res['normalized_text']}")
    print(f"[AKAL-VOICE] Out  : {args.out} ({res['audio_sec']}s audio in {res['gen_sec']}s = {res['rtf_x']}x RT)")


if __name__ == "__main__":
    main()

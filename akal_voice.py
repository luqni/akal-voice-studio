#!/usr/bin/env python3
"""
Akal-Voice-ID v1.0 — Sovereign Offline Indonesian & Islamic Text-to-Speech Engine
Berbasis Pokka Rust Runtime (Apache 2.0) + Indonesian/Islamic Text Normalizer
+ Anti-Runaway EOS Guard + 5-Second Voice Cloning.
"""

import argparse
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import numpy as np
import soundfile as sf
from pokka import PokkaTTS

from normalizer_id import normalize_indonesian_tts, segment_bilingual_tts
from ssml_parser import has_ssml, parse_ssml


AUDIO_EXTS = {".wav", ".ogg", ".oga", ".mp3", ".flac", ".m4a", ".opus"}
VOICES_DIR = Path(__file__).resolve().parent / "voices"
SFX_DIR = Path(__file__).resolve().parent / "sfx"
HF_VOICE_REPO = "akal-lm/Akal-Voice-ID"
DEFAULT_V2_VOICE = "akal_v2_neutral"

_EMOTION_PRESETS = {
    "neutral": {"rate": 1.0, "volume": 1.0, "pitch": 0.0, "temp_delta": 0.0, "whisper": False},
    "excited": {"rate": 1.05, "volume": 1.12, "pitch": 0.0, "temp_delta": 0.22, "whisper": False},
    "calm": {"rate": 0.92, "volume": 0.95, "pitch": 0.0, "temp_delta": -0.05, "whisper": False},
    "sad": {"rate": 0.88, "volume": 0.88, "pitch": 0.0, "temp_delta": -0.05, "whisper": False},
    "serious": {"rate": 0.95, "volume": 1.05, "pitch": 0.0, "temp_delta": -0.05, "whisper": False},
    "whisper": {"rate": 0.94, "volume": 0.68, "pitch": 0.0, "temp_delta": -0.05, "whisper": True},
}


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

    def _resolve_v2_voice_path(self) -> Optional[str]:
        local_npy = VOICES_DIR / f"{DEFAULT_V2_VOICE}.npy"
        if local_npy.is_file():
            return str(local_npy)
        try:
            from huggingface_hub import hf_hub_download

            downloaded = hf_hub_download(
                repo_id=HF_VOICE_REPO,
                filename=f"voices_v2/{DEFAULT_V2_VOICE}.npy",
            )
            VOICES_DIR.mkdir(parents=True, exist_ok=True)
            local_npy.write_bytes(Path(downloaded).read_bytes())
            return str(local_npy)
        except Exception:
            return None

    def _prepare_voice(self, voice: Optional[str], max_seconds: float = 5.0):
        if not voice or voice in {DEFAULT_V2_VOICE, "v2"}:
            v2_path = self._resolve_v2_voice_path()
            if v2_path:
                return v2_path
            return None if not voice else "id"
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
            thresh = max(0.012, noise_floor * 1.5, peak_rms * 0.04)
            active = np.where(rms > thresh)[0]
            if len(active) > 0:
                pad_pre = int(0.15 * self.sample_rate)
                pad_post = int(0.35 * self.sample_rate)
                start_idx = max(0, int(active[0]) * win - pad_pre)
                end_idx = min(len(wav_np), (int(active[-1]) + 1) * win + pad_post)
                wav_np = wav_np[start_idx:end_idx]
        # Gentle peak normalization so Voice Note is loud & clear
        peak = float(np.max(np.abs(wav_np))) if len(wav_np) else 0.0
        if peak > 0.05:
            wav_np = wav_np * (0.85 / peak)
        return wav_np

    def _trim_edges_soft(self, wav: np.ndarray) -> np.ndarray:
        wav_np = np.asarray(wav, dtype=np.float32)
        if len(wav_np) == 0:
            return wav_np
        non_sil = np.where(np.abs(wav_np) > 0.015)[0]
        if len(non_sil) > 0:
            pad_pre = int(0.05 * self.sample_rate)
            pad_post = int(0.18 * self.sample_rate)
            return wav_np[max(0, int(non_sil[0]) - pad_pre):min(len(wav_np), int(non_sil[-1]) + pad_post)]
        return wav_np

    def _stitch_segments(
        self,
        chunks: list[np.ndarray],
        crossfade_ms: int = 35,
        pause_ms: int = 75,
        pause_after: list[int] | None = None,
        segment_gains: list[float] | None = None,
    ) -> np.ndarray:
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        trimmed = [self._trim_edges_soft(c) for c in chunks if len(c) > 0]
        if not trimmed:
            return np.zeros(0, dtype=np.float32)
        if len(trimmed) == 1:
            g0 = segment_gains[0] if segment_gains else 1.0
            return np.clip(trimmed[0] * g0, -0.98, 0.98).astype(np.float32)

        # Match baseline RMS across chunks, then apply intentional SSML/emotion gain
        ref_rms = float(np.sqrt(np.mean(trimmed[0] ** 2))) + 1e-6
        matched = []
        for idx, seg in enumerate(trimmed):
            if idx == 0:
                base = seg
            else:
                seg_rms = float(np.sqrt(np.mean(seg ** 2))) + 1e-6
                base = seg * float(np.clip(ref_rms / seg_rms, 0.7, 1.4))
            ssml_gain = segment_gains[idx] if (segment_gains and idx < len(segment_gains)) else 1.0
            matched.append(np.clip(base * ssml_gain, -0.98, 0.98).astype(np.float32))

        fade_len = int(self.sample_rate * crossfade_ms / 1000.0)
        parts = []
        for idx, seg in enumerate(matched):
            s = seg.astype(np.float32).copy()
            if fade_len > 0 and len(s) > fade_len * 2:
                if idx > 0:
                    s[:fade_len] *= np.linspace(0.0, 1.0, fade_len, dtype=np.float32)
                if idx < len(matched) - 1:
                    s[-fade_len:] *= np.linspace(1.0, 0.0, fade_len, dtype=np.float32)
            parts.append(s)
            if idx < len(matched) - 1:
                gap_ms = pause_after[idx] if (pause_after and idx < len(pause_after)) else pause_ms
                if gap_ms > 0:
                    parts.append(np.zeros(int(self.sample_rate * gap_ms / 1000.0), dtype=np.float32))
        return np.concatenate(parts)

    def _apply_prosody_audio(
        self,
        wav_np: np.ndarray,
        rate: float = 1.0,
        pitch_semitones: float = 0.0,
        whisper: bool = False,
    ) -> np.ndarray:
        out = wav_np
        filters: list[str] = []
        if abs(pitch_semitones) > 0.1 and len(out) > int(0.15 * self.sample_rate):
            factor = 2.0 ** (float(np.clip(pitch_semitones, -4.0, 4.0)) / 12.0)
            new_sr = int(round(self.sample_rate * factor))
            tempo_comp = float(np.clip(rate / factor, 0.5, 2.0))
            filters.append(f"asetrate={new_sr},aresample={self.sample_rate},atempo={tempo_comp:.3f}")
        elif abs(rate - 1.0) > 0.03 and len(out) > int(0.15 * self.sample_rate):
            atempo = float(np.clip(rate, 0.6, 1.6))
            filters.append(f"atempo={atempo:.3f}")
        if whisper and len(out) > int(0.10 * self.sample_rate):
            filters.append("highpass=f=500,lowpass=f=3400")

        if filters:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as fin, tempfile.NamedTemporaryFile(
                suffix=".wav", delete=False
            ) as fout:
                in_p, out_p = fin.name, fout.name
            try:
                sf.write(in_p, out, self.sample_rate)
                subprocess.run(
                    ["ffmpeg", "-y", "-loglevel", "error", "-i", in_p, "-filter:a", ",".join(filters), out_p],
                    check=True,
                )
                processed, _ = sf.read(out_p, dtype="float32")
                if len(processed) > 0:
                    out = np.asarray(processed, dtype=np.float32)
            except Exception:
                pass
            finally:
                for p in (in_p, out_p):
                    if os.path.exists(p):
                        os.remove(p)

        return out

    def _load_event_clip(self, event_name: str) -> np.ndarray | None:
        """Load optional short audio event clip (e.g. sfx/laugh.wav or voices/sfx/laugh.wav)."""
        for base_dir in (SFX_DIR, VOICES_DIR / "sfx"):
            for ext in (".wav", ".ogg", ".mp3"):
                cand = base_dir / f"{event_name}{ext}"
                if cand.is_file():
                    try:
                        return self._load_audio_1d(str(cand), max_seconds=3.0)
                    except Exception:
                        continue
        return None

    def _generate_segment(self, seg_text: str, seg_lang: str, temp: float, resolved_voice) -> np.ndarray:
        word_count = max(1, len(seg_text.split()))
        max_expected_sec = max(6.0, word_count * 1.1 + 4.0)
        kwargs = {"lang": seg_lang, "temp": temp}
        if resolved_voice is not None:
            kwargs["voice"] = resolved_voice

        wav, info = self.tts.generate(seg_text, **kwargs)
        wav_np = np.asarray(wav, dtype=np.float32)
        rms = float(np.sqrt(np.mean(wav_np ** 2))) if len(wav_np) else 0.0
        hit_cap = any(c.get("hit_cap") for c in (info or {}).get("chunks", []))

        # Guard against silent/collapsed flow-matching decode (too-low temp or unlucky seed)
        if hit_cap or rms < 0.032 or (len(wav_np) / self.sample_rate) > max_expected_sec * 1.8:
            retry_kwargs = dict(kwargs)
            retry_kwargs["temp"] = max(0.7, temp + 0.15)
            retry_kwargs["seed"] = 1337
            wav2, info2 = self.tts.generate(seg_text, **retry_kwargs)
            wav2_np = np.asarray(wav2, dtype=np.float32)
            rms2 = float(np.sqrt(np.mean(wav2_np ** 2))) if len(wav2_np) else 0.0
            hit_cap2 = any(c.get("hit_cap") for c in (info2 or {}).get("chunks", []))
            if (not hit_cap2 and hit_cap) or (rms2 > rms * 1.25):
                wav_np = wav2_np
        return wav_np

    def synthesize(
        self,
        text: str,
        lang: str = "id",
        voice: Optional[str] = None,
        temp: float = 0.65,
        normalize: bool = True,
        max_clone_sec: float = 5.0,
        bilingual_ar: bool = True,
    ):
        t0 = time.perf_counter()
        resolved_voice = self._prepare_voice(voice, max_seconds=max_clone_sec)
        if resolved_voice is None and bilingual_ar and lang == "id":
            # Pin single speaker voice across both ID and AR segments (avoid AR defaulting to female preset)
            resolved_voice = "id"

        if has_ssml(text):
            raw_items = parse_ssml(text, default_lang=lang)
            # Merge adjacent text items that share the same (lang, rate, volume_gain, emotion)
            items = []
            for it in raw_items:
                if (
                    it.kind == "text"
                    and items
                    and items[-1].kind == "text"
                    and (items[-1].lang, items[-1].rate, items[-1].volume_gain, items[-1].emotion)
                    == (it.lang, it.rate, it.volume_gain, it.emotion)
                ):
                    prev = items[-1]
                    items[-1] = type(it)(
                        kind="text",
                        text=f"{prev.text} {it.text}".strip(),
                        lang=prev.lang,
                        rate=prev.rate,
                        volume_gain=prev.volume_gain,
                        emotion=prev.emotion,
                    )
                else:
                    items.append(it)
            raw_chunks: list[np.ndarray] = []
            pause_after: list[int] = []
            segment_gains: list[float] = []
            clean_parts: list[str] = []
            seg_temp = min(temp, 0.40) if bilingual_ar else temp

            for item in items:
                if item.kind == "break":
                    if pause_after:
                        pause_after[-1] += item.pause_ms
                    continue
                if item.kind == "event":
                    clip = self._load_event_clip(item.event_name)
                    if clip is not None and len(clip) > 0:
                        raw_chunks.append(clip)
                        pause_after.append(75)
                        segment_gains.append(1.0)
                    elif pause_after:
                        pause_after[-1] += item.pause_ms
                    continue

                emo = _EMOTION_PRESETS.get(item.emotion, _EMOTION_PRESETS["neutral"])
                eff_rate = float(np.clip(item.rate * emo["rate"], 0.6, 1.6))
                eff_vol = float(np.clip(item.volume_gain * emo["volume"], 0.3, 2.0))
                eff_pitch = float(emo["pitch"])
                eff_temp = float(np.clip(seg_temp + emo["temp_delta"], 0.30, 0.90))

                item_lang = item.lang or lang
                if normalize and item_lang == "id" and bilingual_ar:
                    sub_segs = segment_bilingual_tts(item.text)
                elif normalize and item_lang == "id":
                    sub_segs = [("id", normalize_indonesian_tts(item.text))]
                else:
                    sub_segs = [(item_lang, item.text)]

                for sub_lang, sub_text in sub_segs:
                    if not sub_text.strip() or not any(ch.isalnum() for ch in sub_text):
                        continue
                    chunk = self._generate_segment(sub_text, sub_lang, eff_temp, resolved_voice)
                    chunk = self._apply_prosody_audio(
                        chunk,
                        rate=eff_rate,
                        pitch_semitones=eff_pitch,
                        whisper=bool(emo["whisper"]),
                    )
                    raw_chunks.append(chunk)
                    pause_after.append(75)
                    segment_gains.append(eff_vol)
                    clean_parts.append(sub_text)

            clean_text = " ".join(clean_parts).strip()
            wav_np = self._trim_and_normalize(
                self._stitch_segments(raw_chunks, pause_after=pause_after, segment_gains=segment_gains)
            )
        elif normalize and lang == "id" and bilingual_ar:
            segments = segment_bilingual_tts(text)
            clean_text = " ".join(s for _, s in segments)
            seg_temp = min(temp, 0.35)
            raw_chunks = [
                self._generate_segment(seg_text, seg_lang, seg_temp, resolved_voice)
                for seg_lang, seg_text in segments
            ]
            wav_np = self._trim_and_normalize(self._stitch_segments(raw_chunks))
        else:
            clean_text = normalize_indonesian_tts(text) if (normalize and lang == "id") else text.strip()
            wav_np = self._generate_segment(clean_text, lang, temp, resolved_voice)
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

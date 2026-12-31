#!/usr/bin/env python3
"""
voice_web_demo.py — Akal-Voice-ID Local Offline Web UI (Zero-Framework Stdlib Server)
Buka http://localhost:8010 untuk mencoba TTS Bahasa Indonesia & 5-Second Voice Cloning secara offline.
"""

import base64
import io
import json
import os
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import soundfile as sf
from akal_voice import AkalVoiceEngine, VOICES_DIR

PORT = int(os.environ.get("AKAL_VOICE_PORT", "8010"))
ENGINE = None


def get_engine() -> AkalVoiceEngine:
    global ENGINE
    if ENGINE is None:
        print("[Akal-Voice-Web] Memuat engine Akal-Voice-ID (offline CPU)...")
        ENGINE = AkalVoiceEngine()
    return ENGINE


HTML_PAGE = """<!doctype html>
<html lang="id">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Akal-Voice-ID | Studio TTS & Voice Cloning Offline</title>
  <style>
    :root {
      --bg: #EEF4FC; --surface: #FFFFFF; --ink: #141B29; --soft: #43526B;
      --accent: #1D6FE8; --sun: #FFD166; --coral: #FFE4EC;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0; font-family: system-ui, -apple-system, sans-serif;
      background: var(--bg); color: var(--ink); padding: 24px 16px;
      background-image: radial-gradient(rgba(20,27,41,.12) 1px, transparent 1px);
      background-size: 22px 22px;
    }
    .wrap { max-width: 720px; margin: 0 auto; }
    .card {
      background: var(--surface); border: 2px solid var(--ink);
      border-radius: 20px; box-shadow: 5px 5px 0 var(--ink); padding: 24px;
    }
    .badge {
      display: inline-block; padding: 4px 12px; border: 2px solid var(--ink);
      border-radius: 999px; background: var(--sun); font-size: 13px; font-weight: 700;
    }
    h1 { margin: 12px 0 6px; font-size: 28px; }
    p.sub { margin: 0 0 20px; color: var(--soft); }
    label { display: block; font-weight: 700; margin: 14px 0 6px; font-size: 14px; }
    textarea, select, input[type="file"], input[type="range"] {
      width: 100%; font: inherit; padding: 10px 12px;
      border: 2px solid var(--ink); border-radius: 12px; background: #FFF;
    }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
    button {
      margin-top: 18px; width: 100%; min-height: 48px; cursor: pointer;
      border: 2px solid var(--ink); border-radius: 999px;
      background: var(--accent); color: #FFF; font-weight: 700; font-size: 15px;
      box-shadow: 3px 3px 0 var(--ink);
    }
    button:disabled { opacity: 0.6; cursor: wait; }
    .out {
      margin-top: 20px; padding: 16px; border: 2px dashed var(--ink);
      border-radius: 14px; background: #F7FAFF; display: none;
    }
    .meta { font-size: 13px; color: var(--soft); margin-bottom: 10px; }
    audio { width: 100%; }
    .loader {
      margin-top: 18px; padding: 18px; border: 2px solid var(--ink);
      border-radius: 16px; background: #FFF4D4; box-shadow: 4px 4px 0 var(--ink);
      display: none; align-items: center; gap: 14px;
    }
    .loader.show { display: flex; }
    .spinner {
      width: 30px; height: 30px; flex-shrink: 0;
      border: 3.5px solid rgba(20,27,41,0.18); border-top-color: var(--accent);
      border-radius: 50%; animation: spin 0.75s linear infinite;
    }
    .loader-title { font-weight: 800; font-size: 14px; margin-bottom: 2px; }
    .loader-sub { font-size: 12.5px; color: var(--soft); }
    @keyframes spin { to { transform: rotate(360deg); } }
    @media (max-width: 600px) { .row { grid-template-columns: 1fr; } }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <span class="badge">Akal LM Research Initiative · 100% Offline CPU</span>
      <h1>Akal-Voice-ID Studio</h1>
      <p class="sub">Text-to-Speech Bahasa Indonesia &amp; Islami + 5-Second Voice Cloning lokal tanpa internet.</p>

      <label for="text">Teks Bahasa Indonesia / Islami (Mendukung SSML)</label>
      <textarea id="text" rows="4">Assalamualaikum warahmatullahi wabarakatuh. Suhu ruangan 28°C dengan kelembaban 65%, total tagihan Rp 250.000 pukul 08:30 WIB.</textarea>
      <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:8px;align-items:center;">
        <span style="font-size:11.5px;color:#94a3b8;">SSML Cepat:</span>
        <button type="button" onclick="insertSSML('break')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">+ Jeda 0.6s</button>
        <button type="button" onclick="insertSSML('prosody')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">+ Pelan &amp; Tegas</button>
        <button type="button" onclick="insertSSML('digits')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">+ Eja Angka</button>
        <button type="button" onclick="insertSSML('ar')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">+ Arab</button>
        <button type="button" onclick="insertSSML('whisper')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">[whisper]</button>
        <button type="button" onclick="insertSSML('excited')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">[excited]</button>
        <button type="button" onclick="insertSSML('calm')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">[calm]</button>
        <button type="button" onclick="insertSSML('laugh')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#1e293b;border:1px solid #334155;">[laugh]</button>
        <button type="button" onclick="insertSSML('sample')" style="width:auto;margin:0;padding:4px 9px;font-size:11.5px;border-radius:999px;background:#312e81;border:1px solid #4f46e5;">Isi Contoh SSML</button>
      </div>

      <div class="row">
        <div>
          <label for="voice">Preset Suara</label>
          <select id="voice">
            <option value="akal_v2_neutral" selected>Akal-Voice v2 Indonesian (Terbaru)</option>
            <option value="id">Indonesian v1 Default (id)</option>
          </select>
        </div>
        <div>
          <label for="temp">Temperature (<span id="temp-val">0.65</span>)</label>
          <input id="temp" type="range" min="0.45" max="0.90" step="0.05" value="0.65">
        </div>
      </div>

      <label for="ref">Opsional: Upload Sampel Audio 5-10 Detik untuk Voice Cloning (.wav / .ogg / .mp3)</label>
      <input id="ref" type="file" accept="audio/*">

      <button id="go" type="button">Buat Suara Sekarang</button>

      <div id="loader" class="loader" role="status" aria-live="polite">
        <div class="spinner" aria-hidden="true"></div>
        <div>
          <div id="loader-title" class="loader-title">Sedang memproses suara...</div>
          <div id="loader-sub" class="loader-sub">Waktu berjalan: <span id="timer">0</span> detik · Mohon tunggu sebentar</div>
        </div>
      </div>

      <div id="out" class="out">
        <div id="meta" class="meta"></div>
        <audio id="player" controls></audio>
      </div>
    </div>
  </div>
  <script>
    const tempEl = document.getElementById("temp");
    const tempVal = document.getElementById("temp-val");
    tempEl.addEventListener("input", () => { tempVal.textContent = tempEl.value; });

    function insertSSML(kind) {
      const el = document.getElementById("text");
      if (kind === "sample") {
        el.value = '<speak>Assalamualaikum. <break time="600ms"/> <prosody rate="0.85" volume="+15%">Kode verifikasi Anda adalah</prosody> <say-as interpret-as="digits">407</say-as>.</speak>';
        return;
      }
      const snippets = {
        break: ' <break time="600ms"/> ',
        prosody: '<prosody rate="0.85" volume="+15%">teks pelan dan tegas</prosody>',
        digits: '<say-as interpret-as="digits">407</say-as>',
        ar: '<lang xml:lang="ar">بسم الله</lang>',
        whisper: '[whisper]rahasia sebentar ya[/whisper]',
        excited: '[excited]Alhamdulillah berhasil![/excited]',
        calm: '[calm]Tenang, mari kita bahas pelan-pelan.[/calm]',
        laugh: ' [laugh] '
      };
      const add = snippets[kind] || "";
      const start = el.selectionStart || el.value.length;
      const end = el.selectionEnd || el.value.length;
      el.value = el.value.slice(0, start) + add + el.value.slice(end);
      el.focus();
    }

    fetch("/api/voices").then(r => r.json()).then(d => {
      const sel = document.getElementById("voice");
      (d.local_voices || []).forEach(v => {
        const opt = document.createElement("option");
        opt.value = v; opt.textContent = "Profil Lokal: " + v;
        sel.appendChild(opt);
      });
    }).catch(() => {});

    document.getElementById("go").addEventListener("click", async () => {
      const btn = document.getElementById("go");
      const out = document.getElementById("out");
      const loader = document.getElementById("loader");
      const loaderTitle = document.getElementById("loader-title");
      const timerEl = document.getElementById("timer");
      const meta = document.getElementById("meta");
      const player = document.getElementById("player");

      btn.disabled = true; btn.textContent = "Sedang Memproses...";
      out.style.display = "none";
      loader.classList.add("show");
      let secs = 0;
      timerEl.textContent = "0";
      loaderTitle.textContent = "Menyiapkan teks & sampel suara...";
      const iv = setInterval(() => {
        secs++;
        timerEl.textContent = String(secs);
        if (secs === 2) loaderTitle.textContent = "Menyintesis audio 24 kHz di CPU...";
        if (secs === 8) loaderTitle.textContent = "Hampir selesai, merapikan & menormalkan audio...";
      }, 1000);

      let refB64 = null, refName = null;
      const file = document.getElementById("ref").files[0];
      if (file) {
        refName = file.name;
        const buf = await file.arrayBuffer();
        const bytes = new Uint8Array(buf);
        let bin = "";
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        refB64 = btoa(bin);
      }

      try {
        const res = await fetch("/api/synthesize", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            text: document.getElementById("text").value,
            voice: document.getElementById("voice").value,
            temp: parseFloat(tempEl.value),
            ref_b64: refB64,
            ref_name: refName
          })
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.error || "Gagal menyintesis");
        player.src = "data:audio/wav;base64," + data.wav_b64;
        meta.textContent = `Teks ternormalisasi: "${data.normalized_text}" · Durasi ${data.audio_sec}s dalam ${data.gen_sec}s (${data.rtf_x}x RT)`;
        out.style.display = "block";
        player.play().catch(() => {});
      } catch (e) {
        alert("Error: " + e.message);
      } finally {
        clearInterval(iv);
        loader.classList.remove("show");
        btn.disabled = false; btn.textContent = "Buat Suara Sekarang";
      }
    });
  </script>
</body>
</html>
"""


class VoiceHandler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, obj: dict):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/" or self.path.startswith("/?"):
            body = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/voices":
            local = sorted(p.stem for p in VOICES_DIR.glob("*.npy")) if VOICES_DIR.is_dir() else []
            self._send_json(200, {"local_voices": local})
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path != "/api/synthesize":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        text = (payload.get("text") or "").strip()
        if not text:
            self._send_json(400, {"error": "Teks tidak boleh kosong"})
            return

        voice = payload.get("voice") or "id"
        temp = float(payload.get("temp") or 0.65)
        tmp_ref = None
        try:
            if payload.get("ref_b64"):
                ext = Path(payload.get("ref_name") or "ref.wav").suffix or ".wav"
                with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                    tf.write(base64.b64decode(payload["ref_b64"]))
                    tmp_ref = tf.name
                voice = tmp_ref

            eng = get_engine()
            res = eng.synthesize(text, lang="id", voice=voice, temp=temp)
            buf = io.BytesIO()
            sf.write(buf, res["wav"], res["sample_rate"], format="WAV")
            self._send_json(200, {
                "normalized_text": res["normalized_text"],
                "audio_sec": res["audio_sec"],
                "gen_sec": res["gen_sec"],
                "rtf_x": res["rtf_x"],
                "wav_b64": base64.b64encode(buf.getvalue()).decode("ascii"),
            })
        except Exception as e:
            self._send_json(500, {"error": str(e)})
        finally:
            if tmp_ref and os.path.exists(tmp_ref):
                os.remove(tmp_ref)


def main():
    print(f"[Akal-Voice-Web] Studio aktif di http://127.0.0.1:{PORT}")
    HTTPServer(("0.0.0.0", PORT), VoiceHandler).serve_forever()


if __name__ == "__main__":
    main()

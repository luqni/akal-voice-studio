# Akal-Voice-Studio

Studio **Text-to-Speech Bahasa Indonesia & Islami + 5-Second Voice Cloning** yang berjalan **100% offline di CPU tanpa GPU** — cukup di laptop biasa (Linux, macOS, atau Windows).

- **Model Hugging Face:** [huggingface.co/akal-lm/Akal-Voice-ID](https://huggingface.co/akal-lm/Akal-Voice-ID)
- **Galeri Contoh Suara (HF Spaces):** [huggingface.co/spaces/akal-lm/Akal-Voice-ID-Demo](https://huggingface.co/spaces/akal-lm/Akal-Voice-ID-Demo)
- **Paper Riset Vol. 6 (PDF):** [Akal_Vol6_Voice_ID_Research_Paper.pdf](https://huggingface.co/akal-lm/Akal-Voice-ID/resolve/main/Akal_Vol6_Voice_ID_Research_Paper.pdf)
- **Portal Resmi Ekosistem Akal LM:** [luqni.github.io/akal-lm-web](https://luqni.github.io/akal-lm-web/)

---

## Fitur Utama

- **100% Offline & CPU-Only:** Tidak butuh GPU dan tidak mengirim audio ke server cloud (RAM ~500 MB–1 GB).
- **Web Studio Lokal (`http://localhost:8010`):** Tinggal ketik teks, upload sampel suara 5–10 detik, lalu dengarkan atau unduh hasilnya langsung di browser.
- **5-Second Zero-Shot Voice Cloning:** Mendukung input `.wav`, `.mp3`, `.ogg`, maupun Voice Note (membutuhkan `ffmpeg` untuk format non-WAV) + simpan profil suara lokal (`--save-voice`).
- **Indonesian & Islamic Normalizer:** Otomatis membacakan angka Rupiah (`Rp 250.000`), jam (`09:30 WIB`), suhu (`28°C`), persen (`65%`), serta sitasi Islami (`QS. Al-Baqarah: 255`, `HR. Bukhari`, `SAW`, `SWT`).

---

## Cara Menjalankan (1 Perintah)

### Linux / macOS
```bash
git clone https://github.com/luqni/akal-voice-studio.git
cd akal-voice-studio
bash run.sh
```
Lalu buka browser ke **`http://localhost:8010`**.

### Windows
```powershell
git clone https://github.com/luqni/akal-voice-studio.git
cd akal-voice-studio
.\run.bat
```
Atau cukup **klik dua kali `run.bat`**, lalu buka **`http://localhost:8010`**.

---

## Cara Pakai Lewat Terminal (CLI)

**1. Ubah teks Bahasa Indonesia menjadi suara:**
```bash
bash run.sh --cli "Assalamualaikum, suhu ruangan 28°C dengan kelembaban 65%." -o hasil.wav
```

**2. Voice Cloning dari rekaman 5–10 detik (+ simpan profil suara):**
```bash
bash run.sh --cli "Halo, ini suara hasil cloning offline." -v sampel_5detik.wav --save-voice suara_saya -o cloned.wav
```

**3. Pakai ulang profil suara yang sudah disimpan:**
```bash
bash run.sh --cli "Selamat pagi, pesanan Rp 250.000 sudah kami terima." -v suara_saya -o balasan.wav
```

---

## Tips Agar Hasil Voice Cloning Maksimal
- Gunakan rekaman jernih berdurasi **5–10 detik** di ruangan minim noise/gema.
- Langsung bicara dengan intonasi natural & stabil tanpa jeda diam panjang di awal.
- Gunakan fitur *voice cloning* secara etis dan hanya dengan izin pemilik suara asli.

---

## Lisensi
Dirilis di bawah lisensi **Apache-2.0** oleh **Muhammad Luqni Baehaqi** (*Independent Researcher, Indonesia*).

"""Unit tests for Akal-Voice-ID SSML Level 1 & Level 2 parser."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ssml_parser import has_ssml, parse_ssml  # noqa: E402


class TestSSMLParser(unittest.TestCase):
    def test_plain_text_passthrough(self) -> None:
        self.assertFalse(has_ssml("Halo Baginda, hari ini cerah."))
        items = parse_ssml("Halo Baginda, hari ini cerah.", default_lang="id")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].kind, "text")
        self.assertEqual(items[0].text, "Halo Baginda, hari ini cerah.")

    def test_break_prosody_lang_and_say_as(self) -> None:
        ssml = (
            '<speak>'
            'Selamat datang. <break time="600ms"/> '
            '<prosody rate="0.85" volume="+20%">Kode OTP anda adalah</prosody> '
            '<say-as interpret-as="digits">407</say-as>. '
            '<lang xml:lang="ar">بسم الله</lang>'
            '</speak>'
        )
        items = parse_ssml(ssml, default_lang="id")
        brk = next(it for it in items if it.kind == "break")
        self.assertEqual(brk.pause_ms, 600)

        pros = next(it for it in items if "Kode OTP" in it.text)
        self.assertAlmostEqual(pros.rate, 0.85, places=2)
        self.assertAlmostEqual(pros.volume_gain, 1.2, places=2)

        otp = next(it for it in items if "empat" in it.text)
        self.assertEqual(otp.text, "empat nol tujuh")

        ar = next(it for it in items if "بسم الله" in it.text)
        self.assertEqual(ar.lang, "ar")

    def test_level2_bracket_emotions_and_events(self) -> None:
        txt = "[whisper]Rahasia ya.[/whisper] [laugh] [excited]Selamat pagi![/excited]"
        self.assertTrue(has_ssml(txt))
        items = parse_ssml(txt, default_lang="id")
        whisp = next(it for it in items if "Rahasia" in it.text)
        self.assertEqual(whisp.emotion, "whisper")

        ev = next(it for it in items if it.kind == "event")
        self.assertEqual(ev.event_name, "laugh")

        exc = next(it for it in items if "Selamat pagi" in it.text)
        self.assertEqual(exc.emotion, "excited")

    def test_malformed_ssml_strips_tags_safely(self) -> None:
        items = parse_ssml("<speak>Halo <unclosed> dunia", default_lang="id")
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].text, "Halo dunia")


if __name__ == "__main__":
    unittest.main()

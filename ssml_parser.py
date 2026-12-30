"""SSML Level 1 parser for Akal-Voice-ID (zero retrain required).

Supports <speak>, <break>, <prosody rate/volume>, <emphasis>, <say-as>,
<lang xml:lang="...">, and safely strips unsupported tags so they are never
spoken aloud.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

_BREAK_TIME_RE = re.compile(r"^\s*([\d.]+)\s*(ms|s)?\s*$", re.IGNORECASE)
_TAG_LIKE_RE = re.compile(r"<[^>]+>")

_STRENGTH_MS = {
    "none": 0,
    "x-weak": 120,
    "weak": 250,
    "medium": 500,
    "strong": 850,
    "x-strong": 1200,
}

_RATE_NAMED = {
    "x-slow": 0.72,
    "slow": 0.85,
    "medium": 1.0,
    "fast": 1.15,
    "x-fast": 1.32,
}

_VOLUME_NAMED = {
    "silent": 0.0,
    "x-soft": 0.45,
    "soft": 0.70,
    "medium": 1.0,
    "loud": 1.25,
    "x-loud": 1.50,
}

_DIGIT_ID = {
    "0": "nol",
    "1": "satu",
    "2": "dua",
    "3": "tiga",
    "4": "empat",
    "5": "lima",
    "6": "enam",
    "7": "tujuh",
    "8": "delapan",
    "9": "sembilan",
}


@dataclass(frozen=True)
class SSMLItem:
    kind: str  # "text" | "break"
    text: str = ""
    lang: str | None = None
    rate: float = 1.0
    volume_gain: float = 1.0
    pause_ms: int = 0


def has_ssml(text: str) -> bool:
    return bool(text and "<" in text and ">" in text and _TAG_LIKE_RE.search(text))


def _parse_break_ms(attrib: dict[str, str]) -> int:
    if "time" in attrib:
        m = _BREAK_TIME_RE.match(attrib["time"])
        if m:
            val = float(m.group(1))
            unit = (m.group(2) or "s").lower()
            ms = val if unit == "ms" else val * 1000.0
            return int(max(0, min(5000, round(ms))))
    strength = attrib.get("strength", "medium").strip().lower()
    return _STRENGTH_MS.get(strength, 500)


def _parse_rate(raw: str | None, current: float) -> float:
    if not raw:
        return current
    val = raw.strip().lower()
    if val in _RATE_NAMED:
        return _RATE_NAMED[val]
    if val.endswith("%"):
        try:
            pct = float(val[:-1])
            return max(0.6, min(1.6, pct / 100.0))
        except ValueError:
            return current
    try:
        return max(0.6, min(1.6, float(val)))
    except ValueError:
        return current


def _parse_volume(raw: str | None, current: float) -> float:
    if not raw:
        return current
    val = raw.strip().lower()
    if val in _VOLUME_NAMED:
        return _VOLUME_NAMED[val]
    if val.endswith("%"):
        try:
            num = float(val[:-1])
            if val.startswith(("+", "-")):
                return max(0.3, min(2.0, 1.0 + num / 100.0))
            return max(0.3, min(2.0, num / 100.0))
        except ValueError:
            return current
    return current


def _apply_say_as(text: str, interpret_as: str) -> str:
    kind = interpret_as.strip().lower()
    if kind in {"digits", "telephone"}:
        return " ".join(_DIGIT_ID.get(ch, ch) for ch in text if not ch.isspace())
    if kind == "characters":
        return " ".join(ch for ch in text if not ch.isspace())
    return text


def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1].lower()


def _walk_node(
    node: ET.Element,
    *,
    lang: str | None,
    rate: float,
    volume_gain: float,
    out: list[SSMLItem],
) -> None:
    tag = _local_tag(node.tag)

    if tag == "break":
        out.append(SSMLItem(kind="break", pause_ms=_parse_break_ms(node.attrib)))
        if node.tail and node.tail.strip():
            out.append(SSMLItem(kind="text", text=node.tail.strip(), lang=lang, rate=rate, volume_gain=volume_gain))
        return

    cur_lang = lang
    cur_rate = rate
    cur_vol = volume_gain

    if tag == "prosody":
        cur_rate = _parse_rate(node.attrib.get("rate"), rate)
        cur_vol = _parse_volume(node.attrib.get("volume"), volume_gain)
    elif tag == "emphasis":
        lvl = node.attrib.get("level", "moderate").strip().lower()
        cur_vol = min(2.0, volume_gain * (1.18 if lvl == "strong" else 1.08))
    elif tag == "lang":
        raw_lang = (
            node.attrib.get("{http://www.w3.org/XML/1998/namespace}lang")
            or node.attrib.get("xml:lang")
            or node.attrib.get("lang")
            or ""
        ).strip().lower()
        if raw_lang:
            cur_lang = raw_lang.split("-")[0]

    if tag == "say-as":
        inner = "".join(node.itertext()).strip()
        if inner:
            spoken = _apply_say_as(inner, node.attrib.get("interpret-as", ""))
            out.append(SSMLItem(kind="text", text=spoken, lang=cur_lang, rate=cur_rate, volume_gain=cur_vol))
        if node.tail and node.tail.strip():
            out.append(SSMLItem(kind="text", text=node.tail.strip(), lang=lang, rate=rate, volume_gain=volume_gain))
        return

    if node.text and node.text.strip():
        out.append(SSMLItem(kind="text", text=node.text.strip(), lang=cur_lang, rate=cur_rate, volume_gain=cur_vol))

    for child in node:
        _walk_node(child, lang=cur_lang, rate=cur_rate, volume_gain=cur_vol, out=out)

    if node.tail and node.tail.strip():
        out.append(SSMLItem(kind="text", text=node.tail.strip(), lang=lang, rate=rate, volume_gain=volume_gain))


def parse_ssml(text: str, default_lang: str | None = None) -> list[SSMLItem]:
    """Parse SSML text into ordered text/break items; falls back safely on malformed XML."""
    raw = (text or "").strip()
    if not raw:
        return []
    if not has_ssml(raw):
        return [SSMLItem(kind="text", text=raw, lang=default_lang)]

    wrapped = raw if re.match(r"^\s*<speak\b", raw, re.IGNORECASE) else f"<speak>{raw}</speak>"
    try:
        root = ET.fromstring(wrapped)
        items: list[SSMLItem] = []
        _walk_node(root, lang=default_lang, rate=1.0, volume_gain=1.0, out=items)
        return [it for it in items if (it.kind == "break" or it.text)]
    except ET.ParseError:
        stripped = _TAG_LIKE_RE.sub(" ", raw)
        stripped = re.sub(r"\s+", " ", stripped).strip()
        return [SSMLItem(kind="text", text=stripped, lang=default_lang)] if stripped else []

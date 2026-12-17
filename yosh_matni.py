# -*- coding: utf-8 -*-
"""Bemor yoshi: chaqaloq va yosh bolalar uchun kun/oy bilan (egasi, 2026-12-17).

Ilgari Monoblok yoshni faqat butun yilda ko'rsatardi — chaqaloqda «Yosh: 0».
Bilirubin (sariqlik) va umumiy qon tahlilida yosh KUNLARDA muhim: chaqaloq
normasi birinchi kunlarda har kuni o'zgaradi. Shu modul:

* ``yosh_kun(tug, sana)``    — tahlil kunidagi yosh, kunlarda (int | None);
* ``yosh_matni(tug, sana)``  — «12 kunlik», «1 oy 3 kunlik», «7 oylik»,
                               «1 yosh 4 oylik», «35 yosh»;
* ``bilirubin_chaqaloq_norma(kun)`` — umumiy bilirubin chaqaloq normasi
  (Tietz, to'liq muddatli chaqaloq), faqat hayotning dastlabki 6 kunida.

Yosh TAHLIL kuniga nisbatan hisoblanadi (bugunga emas) — eski natija qayta
ochilganda ham o'sha kundagi yosh chiqadi. Faqat tkinter'siz sof funksiyalar.
"""
import re
from datetime import date, datetime

# Umumiy bilirubin, mkmol/l — to'liq muddatli chaqaloq (Tietz Clinical Guide to
# Laboratory Tests): 1-sutka 1.4–8.7, 2-sutka 3.4–11.5, 3–5-sutka 1.5–12.0 mg/dl.
# (kun_dan, kun_gacha, norma) — kun = tahlil kuni − tug'ilgan kun (0 = birinchi sutka).
# 6-kundan boshlab laboratoriyaning oddiy normasi ishlatiladi. Laboratoriya
# o'z normasini (yoshli kategoriyalar bilan) kiritsa — shu jadval ishlatilmaydi.
BILIRUBIN_CHAQALOQ = (
    (0, 0, "24-149"),
    (1, 1, "58-197"),
    (2, 5, "26-205"),
)

# «Normani o'zgartirish» oynasidagi tugma shu namunani qo'yadi (laboratoriya tahrirlaydi).
BILIRUBIN_CHAQALOQ_NAMUNA = "0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205"


def sana_parse(val):
    """date | datetime | 'YYYY-MM-DD[...]' | 'DD.MM.YYYY[...]' | 'YYYYMMDD[hhmmss]' |
    'DDMMYYYY' → date. Faqat yil ('1993') yoki tushunarsiz → None."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if not s:
        return None
    try:
        m = re.match(r"^(\d{4})[-./](\d{1,2})[-./](\d{1,2})", s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.match(r"^(\d{1,2})[./-](\d{1,2})[./-](\d{4})", s)
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        if re.match(r"^\d{8}", s):
            y4 = int(s[:4])
            if 1900 <= y4 <= 2100:                       # YYYYMMDD (HL7)
                return date(y4, int(s[4:6]), int(s[6:8]))
            if len(s) == 8:                              # DDMMYYYY
                return date(int(s[4:8]), int(s[2:4]), int(s[:2]))
    except (ValueError, TypeError):
        return None
    return None


def yosh_kun(tug, sana=None):
    """Tahlil kunidagi yosh, KUNLARDA. Tug'ilgan sana yo'q/xato → None.
    Tahlil sanasi tug'ilgan kundan oldin chiqsa (xato kiritilgan) → None."""
    t = sana_parse(tug)
    if t is None:
        return None
    s = sana_parse(sana) or date.today()
    d = (s - t).days
    return d if d >= 0 else None


def _oy_va_kun(t, s):
    """To'liq kalendar oylar soni va qolgan kunlar (t ≤ s)."""
    oy = (s.year - t.year) * 12 + (s.month - t.month)
    if s.day < t.day:
        oy -= 1
    # t + oy (oy oxiri bo'lsa — o'sha oyning oxirgi kuni)
    y, m = divmod(t.month - 1 + oy, 12)
    y += t.year
    m += 1
    import calendar
    d = min(t.day, calendar.monthrange(y, m)[1])
    qoldiq = (s - date(y, m, d)).days
    return oy, qoldiq


def yosh_matni(tug=None, sana=None, yosh_yil=None):
    """Ko'rsatish uchun yosh matni (qavssiz).

    * 0 kun          → «tug'ilgan kuni»
    * 1 oygacha      → «12 kunlik»
    * 1–2 oy         → «1 oy 3 kunlik» (kunlar 0 bo'lsa «2 oylik»)
    * 3–11 oy        → «7 oylik»
    * 1–2 yosh       → «1 yosh 4 oylik» (oylar 0 bo'lsa «2 yosh»)
    * 3 yoshdan      → «35 yosh»
    Tug'ilgan sana bo'lmasa — ``yosh_yil`` dan: 0 → «1 yoshgacha», N → «N yosh»,
    hech narsa yo'q → ''."""
    t = sana_parse(tug)
    s = sana_parse(sana) or date.today()
    if t is not None and (s - t).days >= 0:
        kun = (s - t).days
        if kun == 0:
            return "tug'ilgan kuni"
        oy, qoldiq = _oy_va_kun(t, s)
        if oy < 1:
            return f"{kun} kunlik"
        if oy < 3:
            return f"{oy} oy {qoldiq} kunlik" if qoldiq else f"{oy} oylik"
        if oy < 12:
            return f"{oy} oylik"
        yil, oy_q = divmod(oy, 12)
        if yil < 3:
            return f"{yil} yosh {oy_q} oylik" if oy_q else f"{yil} yosh"
        return f"{yil} yosh"
    if yosh_yil is None or str(yosh_yil).strip() == "":
        return ""
    try:
        y = int(float(str(yosh_yil).strip()))
    except (ValueError, TypeError):
        return str(yosh_yil).strip()
    if y <= 0:
        return "1 yoshgacha"
    return f"{y} yosh"


def yosh_yil(tug, sana=None, zaxira=None):
    """Butun yil (norma jadvallari uchun). Tug'ilgan sana bo'lsa — undan, aks holda
    ``zaxira`` (bazadagi ``bemorlar.yosh``) int ga o'giriladi; bo'lmasa None."""
    k = yosh_kun(tug, sana)
    if k is not None:
        t = sana_parse(tug)
        s = sana_parse(sana) or date.today()
        return s.year - t.year - ((s.month, s.day) < (t.month, t.day))
    try:
        return int(float(str(zaxira).strip())) if zaxira not in (None, "") else None
    except (ValueError, TypeError):
        return None


# Analizator (HL7 OBX 30525-0) yosh birligi → kunlar
_BIRLIK_KUN = (
    (("mo", "mon", "ой", "oy", "мес"), 30.4375),
    (("w", "нед", "haf"), 7),
    (("d", "дн", "kun", "сут"), 1),
    (("h", "час", "soat"), 0),
)


def analizator_yosh_matni(qiymat, birlik):
    """Analizator yuborgan yosh ('7','mo' / '12','d') → «7 oylik» / «12 kunlik».
    Yil birligida yoki tushunarsiz bo'lsa — '' (oddiy yil ko'rsatilaveradi)."""
    try:
        v = float(str(qiymat).strip())
    except (ValueError, TypeError):
        return ""
    u = (birlik or "").strip().lower()
    for prefikslar, _k in _BIRLIK_KUN:
        if u.startswith(prefikslar):
            n = int(v)
            if prefikslar[0] == "mo":
                if n >= 12:
                    y, o = divmod(n, 12)
                    return f"{y} yosh {o} oylik" if o else f"{y} yosh"
                return f"{n} oylik"
            if prefikslar[0] == "w":
                return f"{n} haftalik"
            if prefikslar[0] == "d":
                return "tug'ilgan kuni" if n == 0 else f"{n} kunlik"
            return "tug'ilgan kuni"
    return ""


def bilirubin_chaqaloq_norma(kun):
    """Umumiy bilirubin chaqaloq normasi (mkmol/l) yoki None (6 kundan katta / noma'lum)."""
    if kun is None:
        return None
    for lo, hi, n in BILIRUBIN_CHAQALOQ:
        if lo <= kun <= hi:
            return n
    return None


# Norma matnida yoshga oid kategoriya bormi (laboratoriya o'zi kiritganmi)
_YOSHLI_KAT_RE = re.compile(
    r"\d\s*(kun|кун|дн|сут|day|hafta|ҳафта|нед|week|oy|ой|мес|month|yosh|ёш|yil|лет|год|year)"
    r"|yangi|tug'ilgan|tug‘ilgan|chaqaloq|neonat|newborn|kattal|adult|взросл|новорож",
    re.IGNORECASE)


def norma_yoshli(norma_text):
    """Norma matnida yoshli kategoriya («0 kun: …», «Kattalar: …») bormi."""
    t = str(norma_text or "")
    return ":" in t and bool(_YOSHLI_KAT_RE.search(t))

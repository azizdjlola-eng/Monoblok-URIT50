# -*- coding: utf-8 -*-
"""Pepsinogen I / II natijasining taxminiy talqini (egasi, 2026-12-18) — GTT xulosasi kabi.

Har doim «ehtimoli» — TASHXIS EMAS. Blanka chiqarilayotganda PG I va PG II dan hisoblanadi,
bazaga yozilmaydi (eski natijalarda ham chiqadi, natija tahrirlansa eskirib qolmaydi).

* PG I ≤ 30 va nisbat ≤ 2 — atrofik gastrit ehtimoli yuqori;
* PG I ≤ 70 va nisbat ≤ 3 — atrofik gastrit ehtimoli bor;
* PG II normadan yuqori — yallig'lanish (H. pylori) ehtimoli;
* PG I normadan yuqori — kislotalilik oshishi ehtimoli;
* boshqa chetga chiqish (masalan PG I past, nisbat normada) — «shifokor bahosi kerak»
  («normada» deb yozilmaydi).
PG I / PG II / nisbat normalari «Maxsus jadvallar» sozlamasidan (blankada ko'rinadigan norma).
Sof funksiyalar: bazasiz, tkintersiz.
"""
import re

NORMA = {"pg1": "30-130", "pg2": "4-22", "pg_ratio": "3-20"}

QIZIL, SARIQ, YASHIL = "qizil", "sariq", "yashil"
RANG_HEX = {QIZIL: "C62828", SARIQ: "E65100", YASHIL: "2E7D32"}     # GTT xulosasi ranglari

# matn → ruscha (ikki tilli blanka; blanka_ruscha.TARJIMA ga qo'shiladi)
ATROFIYA_YUQORI = ("⚠ XULOSA: Atrofik gastrit (oshqozon tanasi) ehtimoli yuqori — "
                   "gastroskopiya tavsiya etiladi")
ATROFIYA = "⚠ XULOSA: Atrofik gastrit ehtimoli bor"
YALLIGLANISH = ("⚠ XULOSA: Oshqozon shilliq qavati yallig'lanishi ehtimoli (H. pylori bilan bog'liq "
                "bo'lishi mumkin) — H. pylori tekshiruvi tavsiya etiladi")
KISLOTA = "⚠ XULOSA: Oshqozon kislotaliligi oshishi ehtimoli"
NORMADA = "✔ XULOSA: Pepsinogen ko'rsatkichlari norma doirasida"
CHETDA = {
    ("pg1", "past"): "⚠ XULOSA: Pepsinogen I normadan past — shifokor bahosi kerak",
    ("pg2", "past"): "⚠ XULOSA: Pepsinogen II normadan past — shifokor bahosi kerak",
    ("pg_ratio", "past"): "⚠ XULOSA: PG I / PG II nisbati normadan past — shifokor bahosi kerak",
    ("pg_ratio", "yuqori"): "⚠ XULOSA: PG I / PG II nisbati normadan yuqori — shifokor bahosi kerak",
}
IZOH = ("Talqin taxminiy, tashxis emas. Omeprazol kabi dorilar natijaga ta'sir qiladi. "
        "Yakuniy xulosani shifokor beradi.")

RUSCHA = {
    ATROFIYA_YUQORI: "Высокая вероятность атрофического гастрита (тело желудка) — рекомендуется гастроскопия",
    ATROFIYA: "Возможен атрофический гастрит",
    YALLIGLANISH: ("Возможно воспаление слизистой желудка (может быть связано с H. pylori) — "
                   "рекомендуется обследование на H. pylori"),
    KISLOTA: "Возможна повышенная кислотность желудка",
    NORMADA: "Показатели пепсиногена в пределах нормы",
    CHETDA[("pg1", "past")]: "Пепсиноген I ниже нормы — требуется оценка врача",
    CHETDA[("pg2", "past")]: "Пепсиноген II ниже нормы — требуется оценка врача",
    CHETDA[("pg_ratio", "past")]: "Соотношение PG I / PG II ниже нормы — требуется оценка врача",
    CHETDA[("pg_ratio", "yuqori")]: "Соотношение PG I / PG II выше нормы — требуется оценка врача",
    IZOH: ("Интерпретация ориентировочная, не диагноз. Препараты типа омепразола влияют на результат. "
           "Окончательное заключение даёт врач."),
}


def son(x):
    """«25,4» → 25.4; bo'sh / matn / «>200» — None (taxmin qilinmaydi)."""
    try:
        v = float(str(x).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    return v if 0 <= v < float("inf") else None


def chegara(norma):
    """Norma matni → (quyi, yuqori): «30-130», «3,0 – 20», «<22», «7,8 dan kam», «>3»."""
    s = str(norma or "").replace(",", ".")
    n = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
    if len(n) >= 2:
        return n[0], n[1]
    if len(n) == 1:
        if re.search(r"[<≤]|gacha|\bkam\b|kichik|past|oshmas", s):
            return None, n[0]
        if re.search(r"[>≥]|dan", s):
            return n[0], None
    return None, None


def holat(kalit, qiymat, normalar=None):
    """'past' / 'yuqori' / '' — ko'rsatkich normadan qaysi tomonda."""
    v = son(qiymat)
    lo, hi = chegara((normalar or {}).get(kalit) or NORMA.get(kalit))
    if v is None:
        return ""
    if lo is not None and v < lo:
        return "past"
    if hi is not None and v > hi:
        return "yuqori"
    return ""


def nisbat(pg1, pg2):
    a, b = son(pg1), son(pg2)
    return round(a / b, 2) if a is not None and b else None


def xulosa(pg1, pg2, normalar=None):
    """[(matn, rang)] — PG I va PG II ikkalasi ham son bo'lmasa []."""
    a, r = son(pg1), nisbat(pg1, pg2)
    if r is None:
        return []
    if a <= 30 and r <= 2:
        return [(ATROFIYA_YUQORI, QIZIL)]
    if a <= 70 and r <= 3:
        return [(ATROFIYA, SARIQ)]
    h = {"pg1": holat("pg1", a, normalar), "pg2": holat("pg2", pg2, normalar),
         "pg_ratio": holat("pg_ratio", r, normalar)}
    out = []
    if h["pg2"] == "yuqori":
        out.append((YALLIGLANISH, SARIQ))
    if h["pg1"] == "yuqori":
        out.append((KISLOTA, SARIQ))
    if not out:
        out = [(CHETDA[(k, v)], SARIQ) for k, v in h.items() if v]
    return out or [(NORMADA, YASHIL)]

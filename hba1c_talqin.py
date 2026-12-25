# -*- coding: utf-8 -*-
"""Glikirlangan gemoglobin (HbA1c) izohi — egasi, 2026-12-25 (GTT va pepsinogen kabi).

Natija foizda qoladi (bazada ham oddiy son: «6.5»). Blanka chiqarilayotganda shu sondan:
  * oxirgi 2–3 oydagi o'rtacha qand, mmol/l — ADAG formulasi: (28.7 × HbA1c − 46.7) / 18;
  * oraliqlar jadvali va bitta qatorli xulosa hisoblanadi.
TASHXIS EMAS: «qandli diabetga xos daraja», tashxisni shifokor qo'yadi.

Oraliqlar: norma (yuqori chegarasi «Maxsus jadvallar» sozlamasidan), undan keyin 6.4 gacha
prediabet, 6.5 dan qandli diabetga xos. 6.5 — tashxis mezoni, norma bilan o'zgarmaydi.
18 yoshgacha bolalar va homiladorlarda bu oraliqlar qo'llanmaydi — faqat natija va norma.
Sof funksiyalar: bazasiz, tkintersiz.
"""
import re

from pepsinogen_talqin import chegara, son

NORMA = "4.0-5.9"
_ESKI_STANDART = "4.0-6.0"       # 1.0.86 gacha katalogdagi norma — 6.0 ham norma, ham prediabet edi
DIABET = 6.5
ENG_KAM, ENG_KOP = 3.0, 20.0      # shundan tashqarisi — xato yozilgan yoki boshqa birlik (mmol/mol)

PAST, NORMADA, PREDIABET, XOS = "past", "norma", "prediabet", "diabet"
RANG_HEX = {PAST: "1565C0", NORMADA: "2E7D32", PREDIABET: "B34700", XOS: "B71C1C"}
FON_HEX = {NORMADA: "E8F5E9", PREDIABET: "FFF0DC", XOS: "FBE3E0"}

SARLAVHA = "GLIKIRLANGAN GEMOGLOBIN (HbA1c)"
NOMI = "Glikirlangan gemoglobin (HbA1c)"
ORTACHA = "Oxirgi 2–3 oydagi o'rtacha qand (hisoblangan)"
JADVAL_SARLAVHA = "Natija nimani bildiradi"
USTUNLAR = ("HbA1c, %", "O'rtacha qand, mmol/l", "Izoh")
IZOHLAR = {
    NORMADA: "Norma",
    PREDIABET: "Prediabet: diabet xavfi yuqori",
    XOS: "Qandli diabetga xos daraja",
}
BELGI = " ◄ sizning natijangiz"
XULOSA = {
    PAST: "XULOSA: HbA1c normadan past. Shifokor bahosi kerak.",
    NORMADA: "XULOSA: HbA1c norma doirasida.",
    PREDIABET: "XULOSA: Prediabetga xos daraja. Shifokor ko'rigi tavsiya etiladi.",
    XOS: "XULOSA: Qandli diabetga xos daraja. Endokrinolog ko'rigi va takroriy tahlil tavsiya etiladi.",
}
IZOH = ("Bu tashxis emas, tashxisni shifokor qo'yadi. Kamqonlik, yaqinda qon ketishi yoki qon "
        "quyilishi va homiladorlik natijaga ta'sir qilishi mumkin.")
IZOH_MAXSUS = "Bolalar va homiladorlarda bu natijani shifokor alohida baholaydi."

_RU_IZOH = {
    NORMADA: "Норма",
    PREDIABET: "Преддиабет: высокий риск диабета",
    XOS: "Уровень, характерный для сахарного диабета",
}
RUSCHA = {                  # sarlavha ham shu kalit bilan topiladi (harf kattaligi farqsiz)
    NOMI: "Гликированный гемоглобин (HbA1c)",
    "Glikirlangan gemoglobin": "Гликированный гемоглобин",
    "HbA1c ekspress-test": "Экспресс-тест HbA1c",
    ORTACHA: "Средний сахар за последние 2–3 месяца (расчётный)",
    JADVAL_SARLAVHA: "Что означает результат",
    USTUNLAR[1]: "Средний сахар, ммоль/л",
    USTUNLAR[2]: "Пояснение",
    XULOSA[PAST]: "ЗАКЛЮЧЕНИЕ: HbA1c ниже нормы. Требуется оценка врача.",
    XULOSA[NORMADA]: "ЗАКЛЮЧЕНИЕ: HbA1c в пределах нормы.",
    XULOSA[PREDIABET]: "ЗАКЛЮЧЕНИЕ: Уровень, характерный для преддиабета. Рекомендуется консультация врача.",
    XULOSA[XOS]: ("ЗАКЛЮЧЕНИЕ: Уровень, характерный для сахарного диабета. Рекомендуются консультация "
                  "эндокринолога и повторный анализ."),
    IZOH: ("Это не диагноз, диагноз ставит врач. На результат могут влиять анемия, недавняя кровопотеря "
           "или переливание крови и беременность."),
    IZOH_MAXSUS: "У детей и беременных этот результат врач оценивает отдельно.",
}
for _k, _v in IZOHLAR.items():
    RUSCHA[_v] = _RU_IZOH[_k]
    RUSCHA[_v + BELGI] = _RU_IZOH[_k] + " ◄ ваш результат"

_RU_QOLIP = ((re.compile(r"^(\d+[.,]\d) dan past$"), "ниже {}"),
             (re.compile(r"^(\d+[.,]\d) va yuqori$"), "{} и выше"))


def ruscha(matn):
    """Chegarasi normaga qarab o'zgaradigan kataklar: «6.0 dan past» → «ниже 6.0». Boshqasi — None."""
    for rx, ru in _RU_QOLIP:
        m = rx.match(str(matn or "").strip())
        if m:
            return ru.format(m.group(1))
    return None


def nomi_mos(test_name) -> bool:
    """Tahlil nomi HbA1c mi (lotin / kirill / rus)."""
    t = str(test_name or "").lower()
    if "hba1c" in re.sub(r"[\s\-]", "", t):
        return True
    return ("gemoglobin" in t and any(k in t for k in ("glikir", "glikoz", "glikat", "glyukoz"))) or \
           ("гемоглобин" in t and "глик" in t)


def qiymat(x):
    """«6,5» / «6.5 %» → 6.5; bo'sh, matn yoki mumkin bo'lmagan son (48 mmol/mol) — None."""
    v = son(str(x if x is not None else "").replace("%", ""))
    return v if v is not None and ENG_KAM <= v <= ENG_KOP else None


def ortacha_qand(x):
    """O'rtacha qand, mmol/l («7.8») yoki «»."""
    v = qiymat(x)
    return "" if v is None else f"{(28.7 * v - 46.7) / 18:.1f}"


def _prediabet_boshi(norma):
    hi = chegara(norma)[1]
    if hi is None:
        hi = chegara(NORMA)[1]
    return min(round(hi + 0.1, 1), DIABET)


def daraja(x, norma=NORMA):
    """past / norma / prediabet / diabet yoki «» (natija son emas)."""
    v = qiymat(x)
    if v is None:
        return ""
    if v >= DIABET:
        return XOS
    if v >= _prediabet_boshi(norma):
        return PREDIABET
    lo = chegara(norma)[0]
    return PAST if lo is not None and v < lo else NORMADA


def strelka(x, norma=NORMA):
    return {PAST: "↓", PREDIABET: "↑", XOS: "↑"}.get(daraja(x, norma), "")


def oraliqlar(norma=NORMA):
    """Izoh jadvali: [(daraja, HbA1c matni, o'rtacha qand matni, izoh)]."""
    p = _prediabet_boshi(norma)
    out = [(NORMADA, f"{p:.1f} dan past", f"{ortacha_qand(p)} dan past", IZOHLAR[NORMADA])]
    if p < DIABET:
        oxiri = round(DIABET - 0.1, 1)
        a, b = ortacha_qand(p), ortacha_qand(oxiri)
        out.append((PREDIABET, f"{p:.1f}–{oxiri:.1f}" if p < oxiri else f"{p:.1f}",
                    f"{a}–{b}" if p < oxiri else a, IZOHLAR[PREDIABET]))
    out.append((XOS, f"{DIABET:.1f} va yuqori", f"{ortacha_qand(DIABET)} va yuqori", IZOHLAR[XOS]))
    return out


def _yozuv(norma):
    return str(norma or "").replace("–", "-").replace(",", ".").replace(" ", "")


def bazadagi_norma(satrlar, hozirgi=NORMA):
    """Bazadagi (tahlillar_norma) va natija oynasidagi norma bir xil bo'lsin — qaysi biri qoladi.
    satrlar: [(id, nomi, norma)]. Bazada mijozning o'z normasi bo'lsa — o'sha; eski standart, bo'sh
    yoki tushunarsiz bo'lsa — hozirgi. Laborator tahlil satri ekspressdan ustun."""
    for _i, nomi, norma in sorted(satrlar, key=lambda q: "ekspress" in str(q[1]).lower()):
        lo, hi = chegara(norma)
        if lo is None or hi is None or not lo < hi < DIABET or _yozuv(norma) == _yozuv(_ESKI_STANDART):
            continue
        return hozirgi if _yozuv(norma) == _yozuv(hozirgi) else str(norma).strip()
    return hozirgi


def maxsus_bemor(bemor, yosh=None) -> bool:
    """18 yoshgacha yoki homilador — oraliqlar va xulosa chiqarilmaydi."""
    b = bemor or {}
    try:
        if yosh is None:
            yosh = b.get("yosh")
        if yosh not in (None, "") and int(float(str(yosh).strip())) < 18:
            return True
    except (TypeError, ValueError):
        pass
    try:
        if int(b.get("homiladorlik_hafta") or 0) > 0:
            return True
    except (TypeError, ValueError):
        pass
    izoh = str(b.get("cycle_note") or "").lower()
    return "homilador" in izoh and "emas" not in izoh

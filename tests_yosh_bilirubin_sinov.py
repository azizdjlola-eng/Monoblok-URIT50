# -*- coding: utf-8 -*-
"""Sinov: chaqaloq yoshi (kun/oy) va bilirubin normasini yoshga moslash (2026-12-17).

Ishga tushirish:  python tests_yosh_bilirubin_sinov.py
"""
from datetime import date

import monoblok_dastur as m
import yosh_matni as ym
import gemo_protokol as gp

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


T = date(2026, 12, 17)

# ── Yosh matni ────────────────────────────────────────────────────────────
tekshir("rasmdagi bemor (14.11 → 17.12)", ym.yosh_matni("2026-11-14", T), "1 oy 3 kunlik")
tekshir("kun soni", ym.yosh_kun("14.11.2026", "17.12.2026"), 33)
tekshir("tug'ilgan kuni", ym.yosh_matni(date(2026, 12, 17), T), "tug'ilgan kuni")
tekshir("3 kunlik", ym.yosh_matni("2026-12-14", T), "3 kunlik")
tekshir("27 kunlik", ym.yosh_matni("2026-11-20", T), "27 kunlik")
tekshir("aniq 2 oylik", ym.yosh_matni("2026-10-17", T), "2 oylik")
tekshir("7 oylik", ym.yosh_matni("2026-05-10", T), "7 oylik")
tekshir("1 yosh 4 oylik", ym.yosh_matni("2025-08-01", T), "1 yosh 4 oylik")
tekshir("2 yosh", ym.yosh_matni("2024-12-01", T), "2 yosh")
tekshir("katta", ym.yosh_matni("1990-05-04", T), "36 yosh")
tekshir("sanasiz yosh 0", ym.yosh_matni(None, T, 0), "1 yoshgacha")
tekshir("sanasiz yosh 35", ym.yosh_matni("", T, 35), "35 yosh")
tekshir("hech narsa yo'q", ym.yosh_matni(None, T, None), "")
tekshir("HL7 sana", ym.yosh_kun("20261210000000", T), 7)
tekshir("tahlil tug'ilishdan oldin", ym.yosh_kun("2026-12-20", T), None)
tekshir("31-yanvar → 28-fevral", ym.yosh_matni("2026-01-31", date(2026, 2, 28)), "28 kunlik")
tekshir("31-yanvar → 1-mart", ym.yosh_matni("2026-01-31", date(2026, 3, 1)), "1 oy 1 kunlik")
tekshir("yosh_yil chaqaloq", ym.yosh_yil("2026-11-14", T, 0), 0)
tekshir("yosh_yil sanasiz", ym.yosh_yil(None, T, "42"), 42)

# ── Analizator yosh birligi ─────────────────────────────────────────────────
tekshir("7 mo", ym.analizator_yosh_matni("7", "mo"), "7 oylik")
tekshir("12 d", ym.analizator_yosh_matni("12", "d"), "12 kunlik")
tekshir("18 mo", ym.analizator_yosh_matni("18", "mo"), "1 yosh 6 oylik")
tekshir("3 wk", ym.analizator_yosh_matni("3", "wk"), "3 haftalik")
tekshir("42 yr", ym.analizator_yosh_matni("42", "yr"), "")
tekshir("gemo: tug'ilgan sanadan", gp._age_text_from_birth("20261127000000", "17.12.2026 10:00"), "20 kunlik")
tekshir("gemo: kattaga bo'sh", gp._age_text_from_birth("19930101000000", "17.12.2026 10:00"), "")

# ── Kun/hafta/oy kategoriyalari ─────────────────────────────────────────────
pk = m._parse_age_days_condition
tekshir("0 kun", pk("0 kun"), (0, 0))
tekshir("2-5 kun", pk("2-5 kun"), (2, 5))
tekshir("<7 kun", pk("<7 kun"), (None, 6))
tekshir("1-3 oy", pk("1-3 oy"), (30, 120))
tekshir("2-4 hafta", pk("2-4 hafta"), (14, 34))
tekshir("yoshli — eski yo'l", pk("1 oy-2 yosh"), None)
tekshir("Kattalar emas", pk("Kattalar"), None)

NORMA = "0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205; Kattalar: 3.4-20.5"
s = m.select_norma_by_patient
tekshir("1-sutka", s(NORMA, "Erkak", 0, age_days=0), "24-149")
tekshir("2-sutka", s(NORMA, "Erkak", 0, age_days=1), "58-197")
tekshir("4-kun", s(NORMA, "Ayol", 0, age_days=4), "26-205")
tekshir("33 kun → kattalar", s(NORMA, "Erkak", 0, age_days=33), "3.4-20.5")
tekshir("katta odam", s(NORMA, "Erkak", 40, age_days=40 * 365), "3.4-20.5")
tekshir("vergul bilan ham", s(NORMA.replace(";", ","), "Erkak", 0, age_days=1), "58-197")
# Eski normalar o'zgarmasin
tekshir("eski: Erkak/Ayol", s("Erkak: 62-115, Ayol: 53-97", "Ayol", 30), "53-97")
tekshir("eski: <3 yosh", s("<3 yosh: 2.2-2.7, Kattalar: 2.15-2.6", "Erkak", 2), "2.2-2.7")

# ── Bilirubin normasi bemorga ───────────────────────────────────────────────
b = m.bilirubin_normasi_bemorga
tekshir("oddiy norma, 0 kunlik", b("3.4-20.5", "umumiy", "Erkak", 0, 0), "24-149")
tekshir("oddiy norma, 3 kunlik", b("3.4-20.5", "umumiy", "Erkak", 0, 3), "26-205")
tekshir("oddiy norma, 6 kunlik", b("3.4-20.5", "umumiy", "Erkak", 0, 6), "3.4-20.5")
tekshir("oddiy norma, 33 kunlik", b("3.4-20.5", "umumiy", "Erkak", 0, 33), "3.4-20.5")
tekshir("tug'ilgan sana yo'q", b("3.4-20.5", "umumiy", "Erkak", 0, None), "3.4-20.5")
tekshir("bog'langanga tegilmaydi", b("0.86-5.3", "bog_langan", "Erkak", 0, 1), "0.86-5.3")
tekshir("lab o'z normasi ustun", b("0 kun: 10-100; Kattalar: 5-21", "umumiy", "", 0, 0), "10-100")
tekshir("lab normasi, katta", b("0 kun: 10-100; Kattalar: 5-21", "umumiy", "", 30, 30 * 365), "5-21")
tekshir("ruscha bir kategoriya", b("Умумий: 3,4-20,5", "umumiy", "", 0, 1), "58-197")

# ── Bemor lug'atidan ────────────────────────────────────────────────────────
d = {"tugilgan_sana": date(2026, 11, 14), "yosh": 0, "sana_vaqt": "2026-12-17 09:30:00",
     "sample_id": "261217129202"}
tekshir("bemor_yosh_malumoti", m.bemor_yosh_malumoti(d), (0, 33, "1 oy 3 kunlik"))
d2 = {"tugilgan_sana": "2026-12-15", "yosh": 0, "sample_id": "261217129202"}
tekshir("sana sample_id dan", m.bemor_yosh_malumoti(d2), (0, 2, "2 kunlik"))
tekshir("blanka qavsi chaqaloq", m._blanka_yosh_matni(d, "0"), "1 oy 3 kunlik")
tekshir("blanka qavsi katta", m._blanka_yosh_matni({"yosh": 35}, "35"), "35 yosh")
tekshir("norma_yoshli oddiy", ym.norma_yoshli("3.4-20.5"), False)
tekshir("norma_yoshli kategoriya", ym.norma_yoshli(NORMA), True)

print()
print("XATO YO'Q" if not xato else f"{xato} ta XATO")
raise SystemExit(1 if xato else 0)

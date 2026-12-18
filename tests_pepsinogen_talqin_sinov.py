# -*- coding: utf-8 -*-
"""Sinov: pepsinogen taxminiy xulosasi (pepsinogen_talqin.py + blanka), 2026-12-18.

Ishga tushirish:  python tests_pepsinogen_talqin_sinov.py
Bazaga yozmaydi («Maxsus jadvallar» sozlamasi xotirada almashtiriladi).
"""
import json

from docx import Document

import blanka_ruscha as br
import maxsus_jadval as mj
import monoblok_dastur as m
import pepsinogen_talqin as pt

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


def matnlar(a, b, n=None):
    return [x for x, _r in pt.xulosa(a, b, n)]


# ── Chegaralar (egasi tasdiqlagan jadval) ────────────────────────────────────
tekshir("30 / 15 (nisbat 2) — yuqori", pt.xulosa("30", "15"), [(pt.ATROFIYA_YUQORI, "qizil")])
tekshir("30 / 14 (2.14) — ehtimol", pt.xulosa("30", "14"), [(pt.ATROFIYA, "sariq")])
tekshir("31 / 16 (1.94) — ehtimol", matnlar("31", "16"), [pt.ATROFIYA])
tekshir("70 / 23.4 (2.99) — atrofiya PG II dan ustun", matnlar("70", "23,4"), [pt.ATROFIYA])
tekshir("75 / 25 (3.0), PG I > 70 — yallig'lanish", matnlar("75", "25"), [pt.YALLIGLANISH])
tekshir("100 / 25 (4) — yallig'lanish", pt.xulosa("100", "25"), [(pt.YALLIGLANISH, "sariq")])
tekshir("140 / 15 — kislotalilik", pt.xulosa("140", "15"), [(pt.KISLOTA, "sariq")])
tekshir("160 / 30 — ikkalasi", matnlar("160", "30"), [pt.YALLIGLANISH, pt.KISLOTA])
tekshir("80 / 10 — norma", pt.xulosa("80", "10"), [(pt.NORMADA, "yashil")])
tekshir("130 / 22 — chegarada norma", matnlar("130", "22"), [pt.NORMADA])
# Jadvalga tushmaydigan, lekin normada ham emas — «norma» deb yozilmasin
tekshir("25 / 5 — PG I past", matnlar("25", "5"), [pt.CHETDA[("pg1", "past")]])
tekshir("40 / 3 — PG II past", matnlar("40", "3"), [pt.CHETDA[("pg2", "past")]])
tekshir("110 / 4.5 — nisbat yuqori", matnlar("110", "4.5"), [pt.CHETDA[("pg_ratio", "yuqori")]])
# To'liq panjara: normadan chetda bo'lsa hech qachon yashil emas; matn har doim bor
yomon = []
for a in range(0, 220):
    for b10 in range(5, 600, 5):
        b = b10 / 10
        x = pt.xulosa(a, b)
        r = pt.nisbat(a, b)
        normada = 30 <= a <= 130 and 4 <= b <= 22 and 3 <= r <= 20
        if not x or (not normada and x[0][1] == "yashil"):
            yomon.append((a, b, x))
tekshir("panjara: normadan chetda yashil yo'q", yomon[:3], [])
# Son emas / yarim kiritilgan
for a, b in (("", ""), ("50", ""), ("", "10"), (">200", "10"), ("50", "0"), (None, None), ("abc", "5"), ("nan", "5")):
    tekshir(f"xulosasiz {a!r}/{b!r}", pt.xulosa(a, b), [])
# Lab normasi o'zgarsa — PG I/PG II chegarasi ham
N = {"pg1": "40 – 165", "pg2": "3 – 15", "pg_ratio": ">3"}
tekshir("lab normasi: 140/12 — norma", matnlar("140", "12", N), [pt.NORMADA])
tekshir("lab normasi: 100/18 — yallig'lanish", matnlar("100", "18", N), [pt.YALLIGLANISH])
tekshir("chegara shakllari", [pt.chegara(x) for x in ("30-130", "3,0 – 20", "<22", "≥3", "22 gacha", "")],
        [(30.0, 130.0), (3.0, 20.0), (None, 22.0), (3.0, None), (None, 22.0), (None, None)])
tekshir("hamma xulosada «ehtimoli»", all("ehtimoli" in x for x in
        (pt.ATROFIYA_YUQORI, pt.ATROFIYA, pt.YALLIGLANISH, pt.KISLOTA)), True)

# ── Ruscha (ikki tilli blanka) ───────────────────────────────────────────────
hammasi = [pt.ATROFIYA_YUQORI, pt.ATROFIYA, pt.YALLIGLANISH, pt.KISLOTA, pt.NORMADA, pt.IZOH, *pt.CHETDA.values()]
tekshir("hamma matnning ruschasi bor", [x for x in hammasi if not br.tarjima(x)], [])

# ── Blanka ───────────────────────────────────────────────────────────────────
SOZ = {}
mj.sozlama = lambda force=False: SOZ


def blanka(d):
    doc = Document()
    m.create_pepsinogen_table_in_doc(doc, json.dumps(d), {})
    qat = [[c.text for c in r.cells] for r in doc.tables[0].rows[1:]]
    rang = [str(r.cells[1].paragraphs[0].runs[0].font.color.rgb) if r.cells[1].text else "" for r in doc.tables[0].rows[1:]]
    return qat, rang, [p.text for p in doc.paragraphs if p.text.strip()][1:]


q, r, p = blanka({"pg1": "25", "pg2": "14", "pg_ratio": "1.79"})
tekshir("blanka: qiymat va strelka", [x[1] for x in q], ["25 ↓", "14", "1.79 ↓"])
tekshir("blanka: rang", (r[0], r[2]), ("0000FF", "0000FF"))
tekshir("blanka: xulosa + izoh", p, [pt.ATROFIYA_YUQORI, pt.IZOH])
q, r, p = blanka({"pg1": "100", "pg2": "25", "pg_ratio": "4.0"})
tekshir("blanka: PG II ↑", ([x[1] for x in q], p[0]), (["100", "25 ↑", "4.0"], pt.YALLIGLANISH))
q, r, p = blanka({"pg1": "100", "pg2": "", "pg_ratio": ""})
tekshir("blanka: faqat PG I — xulosasiz", ([x[1] for x in q], p), (["100", "", ""], []))
tekshir("blanka: bo'sh natija yiqilmaydi", blanka({})[2], [])
SOZ["pepsinogen"] = {"qatorlar": [{"kod": "pg2", "nom": "", "normalar": ["3-15"], "korsat": "auto"}]}
q, r, p = blanka({"pg1": "100", "pg2": "18", "pg_ratio": "5.56"})
tekshir("blanka: sozlamadagi norma ishlaydi", p[0], pt.YALLIGLANISH)

print()
print("XATOLAR:", xato)
raise SystemExit(1 if xato else 0)

# -*- coding: utf-8 -*-
"""Sinov: HbA1c izohi, blanka bo'limi, ruschasi va kiritish oynasi (2026-12-25).

Ishga tushirish:  python -X utf8 tests_hba1c_sinov.py [PAPKA — namuna blankalar saqlansin]
Bazaga ulanmaydi, sozlama xotirada. Oynalar ko'rinmaydi.
"""
import json
import os
import re
import sys
import tkinter as tk
from tkinter import messagebox

import blanka_ruscha as br
import hba1c_talqin as hb
import maxsus_jadval as mj
import monoblok_dastur as m
import tahlil_turlari as tt

xato = 0


def tekshir(nom, haqiqiy, kutilgan=True):
    global xato
    ok = haqiqiy == kutilgan
    xato += not ok
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


SOZ = {}
OGOH = []
mj.sozlama = lambda force=False: json.loads(json.dumps(SOZ))
mj.saqla = lambda s: (SOZ.clear(), SOZ.update(mj._toza(s)), True)[-1]
tt.turi = lambda n: None
m.db_conn = lambda: None
OLDINGI = {}
m._oldingi_topish = lambda oi, tahlil_id=None, nomi=None, **k: OLDINGI.get(tahlil_id)
m._oldingi_yoqilganmi = lambda g: g == "GEM"

# ── Hisob ───────────────────────────────────────────────────────────────────
tekshir("o'rtacha qand (ADA jadvali)", [hb.ortacha_qand(x) for x in ("6", "6.5", "7", "8", "9", "10")],
        ["7.0", "7.8", "8.6", "10.2", "11.8", "13.4"])
tekshir("daraja chegaralari", [hb.daraja(x) for x in ("3.9", "4.0", "5.9", "5.99", "6.0", "6.4", "6.49", "6.5", "12,1")],
        ["past", "norma", "norma", "norma", "prediabet", "prediabet", "prediabet", "diabet", "diabet"])
tekshir("strelka daraja bilan bir xil", [hb.strelka(x) for x in ("3.5", "5.95", "6.0", "7")], ["↓", "", "↑", "↑"])
tekshir("son emas / boshqa birlik", [hb.daraja(x) for x in ("", None, "48", "gemoliz", "0", ">14")], [""] * 6)
tekshir("izoh jadvali", [r[1:3] for r in hb.oraliqlar()],
        [("6.0 dan past", "7.0 dan past"), ("6.0–6.4", "7.0–7.6"), ("6.5 va yuqori", "7.8 va yuqori")])
tekshir("norma 4.0-5.6 bo'lsa", [r[1] for r in hb.oraliqlar("4.0-5.6")], ["5.7 dan past", "5.7–6.4", "6.5 va yuqori"])
tekshir("norma 4,0-6,4 bo'lsa prediabet qatori yo'q", [r[1] for r in hb.oraliqlar("4,0-6,4")],
        ["6.5 dan past", "6.5 va yuqori"])
tekshir("nomlar", [hb.nomi_mos(x) for x in (
    "Glikirlangan gemoglobin (HbA1c)", "HbA1c ekspress-test", "Hb A1c", "Гликированный гемоглобин",
    "Glikozillangan gemoglobin", "Gemoglobin", "Gemoglobin elektroforezi", "Glyukoza",
    "Glyukozaga tolerantlik testi", "Umumiy qon tahlili")], [True] * 5 + [False] * 5)
tekshir("bola / homilador", [hb.maxsus_bemor(b) for b in (
    {"yosh": 10}, {"yosh": 30, "homiladorlik_hafta": 20}, {"yosh": 30, "cycle_note": "Homilador"},
    {"yosh": 18}, {"yosh": None}, {})], [True, True, True, False, False, False])

# ── Bazadagi norma bilan tenglashtirish ─────────────────────────────────────
BAZA = {}


class _Kur:
    def execute(self, q, p=None):
        if q.startswith("UPDATE"):
            BAZA[p[1]][1] = p[0]

    def fetchall(self):
        return [(i, n, x) for i, (n, x) in BAZA.items()]

    def close(self):
        pass


class _Ul:
    cursor = lambda self: _Kur()
    commit = lambda self: None


def tenglash(lab, eks, soz=""):
    SOZ.clear()
    if soz:
        SOZ.update(mj.norma_qoy({}, "hba1c", {"hba1c": [soz]}))
    BAZA.clear()
    BAZA.update({2: ["HbA1c ekspress-test", eks], 1: ["Glikirlangan gemoglobin (HbA1c)", lab],
                 3: ["Gemoglobin", "120-160"]})
    m.db_conn = lambda: _Ul()
    m.hba1c_normasini_tenglashtir()
    m.db_conn = lambda: None
    return BAZA[1][1], BAZA[2][1], BAZA[3][1], m._hba1c_norma()


H = "120-160"
tekshir("eski standart yangilanadi", tenglash("4.0-6.0", "4,0 – 6,0"), (hb.NORMA, hb.NORMA, H, hb.NORMA))
tekshir("mijozning o'z normasi saqlanadi", tenglash("4.0-5.6", "4.0-6.0"), ("4.0-5.6", "4.0-5.6", H, "4.0-5.6"))
tekshir("oynada yozilgan norma eski standartdan ustun", tenglash("4.0-6.0", "", "4.0-5.7"), ("4.0-5.7", "4.0-5.7", H, "4.0-5.7"))
tekshir("tushunarsiz / xavfli norma olinmaydi", tenglash("Manfiy", "4-7"), (hb.NORMA, hb.NORMA, H, hb.NORMA))
SOZ.clear()
tekshir("saqlash ilgagi ulangan", len(mj.SAQLANGACH), 1)

# ── Blanka ──────────────────────────────────────────────────────────────────
KATTA = {"fish": "Misol Uchun", "jins": "Erkak", "yosh": 26, "tugilgan_sana": "2000-01-01",
         "sana_vaqt": "2026-12-25 09:00", "sample_id": "261225130096"}
A1C = {"id": 1, "tahlil_id": 77, "nomi": "Glikirlangan gemoglobin (HbA1c)", "test_type": "GEM"}


def blanka(tests, natija, bemor=KATTA):
    org = {"with_templates": {}, "by_group": {}}
    for t in tests:
        org["by_group"].setdefault(t["test_type"], []).append(t)
    return m.create_unified_blank(1, dict(bemor), org, natija)


def matn(doc):
    return "\n".join([p.text for p in doc.paragraphs] +
                     [c.text for t in doc.tables for r in t.rows for c in r.cells])


def jadval(doc, bosh):
    return next(([[c.text for c in r.cells] for r in t.rows] for t in doc.tables if t.cell(0, 0).text == bosh), None)


d = blanka([A1C], {1: "6.5"})
s = matn(d)
tekshir("blanka: natija jadvali", jadval(d, "Tahlil nomi")[1:],
        [["Glikirlangan gemoglobin (HbA1c)", "6.5 ↑", "4.0-5.9", "%"], [hb.ORTACHA, "7.8", "–", "mmol/l"]])
tekshir("blanka: bemor qatori belgilangan", [r[2] for r in jadval(d, "HbA1c, %")[1:]],
        ["Norma", "Prediabet: diabet xavfi yuqori", "Qandli diabetga xos daraja" + hb.BELGI])
tekshir("blanka: xulosa va izoh", (hb.XULOSA[hb.XOS] in s, hb.IZOH in s), (True, True))
tekshir("blanka: bo'sh guruh sarlavhasi yo'q", "TEKSHIRUVLAR" in s, False)
s = matn(blanka([A1C], {1: "5.4"}))
tekshir("blanka 5.4: norma, strelkasiz", (hb.XULOSA[hb.NORMADA] in s, "↑" in s, "Norma" + hb.BELGI in s), (True, False, True))
s = matn(blanka([A1C], {1: "3.6"}))
tekshir("blanka 3.6: past, hech qator belgilanmaydi", (hb.XULOSA[hb.PAST] in s, "3.6 ↓" in s, hb.BELGI in s), (True, True, False))
s = matn(blanka([A1C], {1: json.dumps({"result": "6.2", "source": "BK-280"})}))
tekshir("analizator JSON natijasi", ("6.2 ↑" in s, hb.XULOSA[hb.PREDIABET] in s), (True, True))
for nom, b in (("bola", {**KATTA, "tugilgan_sana": "2015-01-01", "yosh": 11}),
               ("homilador", {**KATTA, "jins": "Ayol", "homiladorlik_hafta": 20})):
    s = matn(blanka([A1C], {1: "6.5"}, b))
    tekshir(f"{nom}: xulosasiz", ("6.5 ↑" in s, "XULOSA" in s, hb.ORTACHA in s, hb.IZOH_MAXSUS in s),
            (True, False, False, True))
s = matn(blanka([A1C], {1: "gemoliz"}))
tekshir("matnli natija oddiy jadvalda qoladi", ("gemoliz" in s, hb.JADVAL_SARLAVHA in s, "GEMATOLOGIK" in s), (True, False, True))
ESR = {"id": 2, "tahlil_id": 5, "nomi": "Retikulotsitlar", "test_type": "GEM"}
d = blanka([A1C, ESR], {1: "6.5", 2: "1.1"})
tekshir("boshqa tahlil bilan: HbA1c bir marta", (matn(d).count("6.5 ↑"), "Retikulotsitlar" in matn(d)), (1, True))
EKS = {"id": 3, "tahlil_id": 78, "nomi": "HbA1c ekspress-test", "test_type": "EXPRESS"}
s = matn(blanka([EKS], {3: "6.1"}))
tekshir("ekspress ham shu ko'rinishda", ("HbA1c ekspress-test" in s, "EKSPRESS TESTLAR" in s, hb.XULOSA[hb.PREDIABET] in s),
        (True, False, True))
OLDINGI[77] = {"qiymat": "7.4", "sana": "2026-09-20"}
q = jadval(blanka([A1C], {1: "6.5"}), "Tahlil nomi")
tekshir("oldingi natija ustuni", (q[0][2], q[1]), ("Oldingi natija\n(20.09.2026)",
                                                  ["Glikirlangan gemoglobin (HbA1c)", "6.5 ↑", "7.4 ↑", "4.0-5.9", "%"]))
OLDINGI.clear()

# ── Ruscha ──────────────────────────────────────────────────────────────────
tekshir("hamma matnning ruschasi bor", [x for x in [hb.SARLAVHA, hb.NOMI, hb.ORTACHA, hb.JADVAL_SARLAVHA, *hb.USTUNLAR[1:],
        *hb.IZOHLAR.values(), *(v + hb.BELGI for v in hb.IZOHLAR.values()), *hb.XULOSA.values(), hb.IZOH,
        hb.IZOH_MAXSUS] if not br.tarjima(x)], [])
d = br.ruscha_qoshish(blanka([A1C], {1: "6.5"}))
s = matn(d)
tekshir("ruscha blanka", [x for x in ("Гликированный", "Средний сахар за последние", "ниже 6.0", "6.5 и выше",
        "ваш результат", "ЗАКЛЮЧЕНИЕ", "Это не диагноз", "Преддиабет") if x not in s], [])

if len(sys.argv) > 1:
    blanka([A1C], {1: "6.5"}).save(os.path.join(sys.argv[1], "hba1c_uz.docx"))
    d.save(os.path.join(sys.argv[1], "hba1c_ru.docx"))

# ── Oyna ────────────────────────────────────────────────────────────────────
messagebox.askyesno = lambda *a, **k: (OGOH.append(a[1]), False)[1]
root = tk.Tk()
root.withdraw()
_ASL = tk.Toplevel


def _yashirin(*a, **k):
    w = _ASL(*a, **k)
    w.withdraw()
    return w


tk.Toplevel = _yashirin
tk.Misc.grab_set = lambda self: None
tk.Misc.focus_set = lambda self: None
Klass = next(v for v in vars(m).values() if isinstance(v, type) and "show_hba1c_form" in vars(v))
app = Klass.__new__(Klass)
app.root, app.current_bemor_data, app.current_order_id = root, dict(KATTA), None
app.current_tests, app.test_results = [dict(A1C)], {1: "6.5"}
app.status_var = tk.StringVar(root)
app.load_tests = lambda *a, **k: None
app._forget_pending_result = lambda *a: None
SAQ = {}
app._save_test_result_to_tree = lambda tid, j, n: SAQ.__setitem__(tid, (j, n))


def hamma(w, tur):
    out = [w] if isinstance(w, tur) else []
    for c in w.winfo_children():
        out += hamma(c, tur)
    return out


def och(natija):
    app.test_results = {1: natija} if natija else {}
    app.show_result_input_dialog(1)
    dl = [w for w in root.winfo_children() if isinstance(w, _ASL)][-1]
    return dl, hamma(dl, tk.Entry)[0], lambda: " | ".join(str(x.cget("text")) for x in hamma(dl, tk.Label))


def bos(dl, soz):
    next(b for b in hamma(dl, tk.Button) if soz in b.cget("text")).invoke()


dl, e, t = och("6.5")
tekshir("oyna: qiymat, qand, xulosa", (e.get(), "7.8" in t(), hb.XULOSA[hb.XOS] in t(), "4.0-5.9" in t()),
        ("6.5", True, True, True))
e.delete(0, "end")
e.insert(0, "5,8")
tekshir("oyna: yozganda yangilanadi", ("6.7" in t(), hb.XULOSA[hb.NORMADA] in t()), (True, True))
bos(dl, "Normani o'zgartirish")
nw = [w for w in dl.winfo_children() if isinstance(w, _ASL)][-1]
next(iter(nw.maydonlar.values()))[0].set("4.0-5.6")
nw.saqla_fn()
tekshir("norma tugmasi: oyna darhol yangilanadi", ("4.0-5.6" in t(), hb.XULOSA[hb.PREDIABET] in t(), e.get()), (True, True, "5,8"))
tekshir("norma: jadval va blankada ham", (m.get_test_norma(A1C["nomi"])["norma"], "5.8 ↑" in matn(blanka([A1C], {1: "5.8"}))),
        ("4.0-5.6", True))
bos(dl, "Saqlash")
tekshir("saqlash: oddiy son", SAQ, {1: ("5.8", "5.8")})
SOZ.clear()
dl, e, t = och("")
e.insert(0, "48")
tekshir("48 (mmol/mol) ogohlantiradi", "foizda yozing" in t())
bos(dl, "Saqlash")
tekshir("48 tasdiqsiz saqlanmaydi", (SAQ[1][0], len(OGOH)), ("5.8", 1))
dl.destroy()
app.current_bemor_data = {**KATTA, "tugilgan_sana": "2015-01-01"}
dl, e, t = och("6.5")
tekshir("oyna: bolada xulosasiz", (hb.IZOH_MAXSUS in t(), "XULOSA" in t()), (True, False))
dl.destroy()
tekshir("o'ng tugma ham shu normaga", app._maxsus_norma_jadvallari(A1C["nomi"]), ("hba1c",))
root.destroy()

print("\nXATOLAR:", xato)
raise SystemExit(1 if xato else 0)

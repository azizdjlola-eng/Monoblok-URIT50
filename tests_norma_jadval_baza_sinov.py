# -*- coding: utf-8 -*-
"""Sinov: norma oynada saqlanadi → blankada bemorga mos chiqadi (2026-12-18).

VAQTINCHALIK jadvallar: lab_tizim_sinov bazasida bitta ulanishning TEMPORARY jadvallari
(tahlillar_norma, tahlillar, birliklar) — doimiy jadvallarni faqat shu ulanish uchun
yashiradi, ulanish yopilganda o'zi yo'qoladi. Haqiqiy lab_tizim ga ulanilmaydi.
Har bir yozuv so'rovi (INSERT/UPDATE/ALTER ...) tekshiriladi: faqat shu 3 jadvalga.
Blanka sozlamasi (markaziy_sozlama) — xotiradagi nusxa (bio_blanka.sozlama/saqla).
Oyna ko'rinmaydi (withdraw), klaviatura/fokus olinmaydi.

Ishga tushirish:  python tests_norma_jadval_baza_sinov.py
"""
import json
import re
import tkinter as tk
from tkinter import messagebox

import mysql.connector
from docx import Document

import monoblok_dastur as m
import bio_blanka as bb
import norma_jadval as nj
from monoblok_db_config import DB_CONFIG

SINOV_DB = "lab_tizim_sinov"          # sinov bazasi (lims faqat shu ikkitasiga ruxsatli)
VAQTINCHA = ("tahlillar_norma", "tahlillar", "birliklar")
xato = 0
YOZUVLAR = []


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


_srv = {k: v for k, v in DB_CONFIG.items() if k != "database"}
assert SINOV_DB != DB_CONFIG.get("database") or DB_CONFIG.get("database") != "lab_tizim"
_YOZ_RE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE|ALTER|CREATE|DROP|TRUNCATE|RENAME)\b", re.I)


class _Kursor:
    """Har so'rovni yozib boradi (yozuv qaysi jadvalga ketganini tekshirish uchun)."""
    def __init__(self, cur):
        self._c = cur

    def execute(self, q, params=None, *a, **k):
        if _YOZ_RE.match(q or ""):
            YOZUVLAR.append(" ".join(str(q).split()))
        return self._c.execute(q, params, *a, **k) if params is not None else self._c.execute(q, *a, **k)

    def executemany(self, q, seq):
        YOZUVLAR.append(" ".join(str(q).split()))
        return self._c.executemany(q, seq)

    def __getattr__(self, n):
        return getattr(self._c, n)


class _Ulanish:
    """Bitta haqiqiy ulanish: close() — hech narsa qilmaydi (TEMPORARY jadvallar yo'qolmasin)."""
    def __init__(self, c):
        self._c = c

    def cursor(self, *a, **k):
        return _Kursor(self._c.cursor(*a, **k))

    def close(self):
        pass

    def __getattr__(self, n):
        return getattr(self._c, n)


_ASL = mysql.connector.connect(database=SINOV_DB, **_srv)
_ASL.autocommit = True
ULANISH = _Ulanish(_ASL)


def _ulan():
    return ULANISH


def _doimiy_soni():
    """lab_tizim_sinov dagi DOIMIY tahlillar_norma qatorlari (boshqa ulanishdan)."""
    c = mysql.connector.connect(database=SINOV_DB, **_srv)
    cur = c.cursor()
    cur.execute("SELECT COUNT(*), COALESCE(MAX(id), 0) FROM tahlillar_norma")
    r = cur.fetchone()
    c.close()
    return r


DOIMIY_OLDIN = _doimiy_soni()
BB_SOZLAMA = {"s": bb._toza({})}
BB_SAQLANDI = []

try:
    cur = _ASL.cursor()
    for t in VAQTINCHA:
        # «LIKE» bir xil nomda ishlamaydi — tuzilmani SHOW CREATE dan (tashqi kalitlarsiz)
        cur.execute(f"SHOW CREATE TABLE {t}")
        ddl = cur.fetchone()[1]
        qatorlar = [q for q in ddl.split("\n") if "FOREIGN KEY" not in q]
        ddl = re.sub(r",\s*\)", "\n)", "\n".join(qatorlar))
        cur.execute(ddl.replace("CREATE TABLE", "CREATE TEMPORARY TABLE", 1))
    cur.execute("SHOW COLUMNS FROM tahlillar")
    ustunlar = [r[0] for r in cur.fetchall()]
    assert "id" in ustunlar and "nomi" in ustunlar and "sample" in ustunlar, ustunlar
    for tid, nom in ((55, "Bilirubin (umumiy, bog'langan, erkin)"), (90, "REVMOPROBA to'liq (qo'lda)")):
        cur.execute("INSERT INTO tahlillar (id, nomi, sample) VALUES (%s, %s, 'BIO')", (tid, nom))
    cur.execute("SELECT COUNT(*) FROM tahlillar_norma")
    tekshir("vaqtinchalik tahlillar_norma bo'sh", cur.fetchone()[0], 0)

    # ── Haqiqiy bazadan uzish ──────────────────────────────────────────────
    m.db_conn = _ulan
    bb.sozlama = lambda force=False: json.loads(json.dumps(BB_SOZLAMA["s"]))
    bb.saqla = lambda s: (BB_SAQLANDI.append(s), BB_SOZLAMA.__setitem__("s", s), True)[-1]
    messagebox.askyesno = lambda *a, **k: True
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showwarning = lambda *a, **k: None
    m._xabar = lambda *a, **k: None
    m._eslatma = lambda *a, **k: None

    root = tk.Tk()
    root.withdraw()

    def oyna_saqla(nom, qiymatlar):
        win = tk.Toplevel(root)
        win.withdraw()
        o = m.TahlilKiritishOynasi(win, tahlil_nomi=nom)
        o.guruh_var.set("BIO")
        for k, v in qiymatlar.items():
            o.sub_norma_vars[k].set(v)
        o.save_or_update()
        return o

    # ── 1) Bilirubin: jadvaldan yozilgan yoshli norma ─────────────────────────
    BILI_TAB = [
        {"birlik": "kun", "dan": "0", "gacha": "0", "jins": "Hammasi", "norma": "24-149"},
        {"birlik": "kun", "dan": "1", "gacha": "1", "jins": "Hammasi", "norma": "58-197"},
        {"birlik": "kun", "dan": "2", "gacha": "5", "jins": "Hammasi", "norma": "26-205"},
        {"birlik": nj.KATTALAR, "jins": "Hammasi", "norma": "3.4-20.5"},
    ]
    BILI = nj.matnga(BILI_TAB)
    tekshir("jadval → matn", BILI, "0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205; Kattalar: 3.4-20.5")

    # Blanka sozlamasida eski norma — ogohlantirish bilan o'chirilishi kerak
    BB_SOZLAMA["s"]["panellar"]["bilirubin"]["qatorlar"][0]["norma"] = "3,4 – 21,0"
    oyna_saqla("Bilirubin (umumiy, bog'langan, erkin)", {"umumiy": BILI, "bog_langan": "0.86-5.3"})

    c = _ulan()
    cur = c.cursor(dictionary=True)
    cur.execute("SELECT result_template FROM tahlillar_norma WHERE tahlil_nomi LIKE %s", ("%Bilirubin%",))
    rt = json.loads(cur.fetchone()["result_template"])
    c.close()
    comps = {x["key"]: x["norma"] for x in rt["components"]}
    tekshir("bazada umumiy", comps.get("umumiy"), BILI)
    tekshir("bazada bog'langan", comps.get("bog_langan"), "0.86-5.3")
    tekshir("blanka sozlamasidagi eski norma o'chirildi",
            BB_SOZLAMA["s"]["panellar"]["bilirubin"]["qatorlar"][0]["norma"], "")

    def bili_blanka(order_info, natija):
        doc = Document()
        tests = [{"id": 1, "tahlil_id": 55, "nomi": "Bilirubin (umumiy, bog'langan, erkin)"}]
        m._panel_oldingi = lambda *a, **k: None
        m._create_bilirubin_section(doc, tests, {1: json.dumps(natija)}, order_info)
        t = doc.tables[-1]
        out = {}
        for row in t.rows[1:]:
            nom = row.cells[0].text.strip()
            runs = [(r.text, bool(r.bold)) for r in row.cells[2].paragraphs[0].runs if r.text.strip()]
            out[nom] = (row.cells[1].text.strip(), runs)
        return out

    # 3 kunlik chaqaloq, natija 180 (chaqaloq normasida — strelkasiz)
    bola = {"jins": "Erkak", "yosh": 0, "tugilgan_sana": "2026-12-15", "sana_vaqt": "2026-12-18 09:00"}
    b = bili_blanka(bola, {"umumiy": 180, "bog_langan": 4})
    um = b.get("Umumiy Bilirubin")
    tekshir("chaqaloq: hamma qatorlar", [r[0] for r in um[1]],
            ["0 kun: 24-149", "1 kun: 58-197", "2-5 kun: 26-205", "Kattalar: 3.4-20.5"])
    tekshir("chaqaloq: 2-5 kun qalin", [r[1] for r in um[1]], [False, False, True, False])
    tekshir("chaqaloq: 180 normada (strelkasiz)", um[0], "180")

    # Kattalar: faqat oddiy norma, 180 → ↑
    katta = {"jins": "Ayol", "yosh": 35, "tugilgan_sana": "1991-03-02", "sana_vaqt": "2026-12-18 09:00"}
    b = bili_blanka(katta, {"umumiy": 180, "bog_langan": 4})
    um = b.get("Umumiy Bilirubin")
    tekshir("katta: faqat kattalar normasi", um[1], [("3.4-20.5", False)])
    tekshir("katta: 180 ↑", um[0].startswith("180") and "↑" in um[0], True)

    # ── 2) Revmoproba: ASLO bolalar/kattalar ──────────────────────────────────
    ASLO = nj.matnga([
        {"birlik": "yosh", "dan": "", "gacha": "14", "jins": "Hammasi", "norma": "0-150"},
        {"birlik": nj.KATTALAR, "jins": "Hammasi", "norma": "0-200"},
    ])
    tekshir("ASLO matni", ASLO, "0-14 yosh: 0-150; Kattalar: 0-200")
    oyna_saqla("REVMOPROBA to'liq (qo'lda)", {"rf": "0-14", "crp": "0-6", "aslo": ASLO})

    def revmo_blanka(order_info, natija):
        doc = Document()
        tests = [{"id": 2, "tahlil_id": 90, "nomi": "REVMOPROBA to'liq (qo'lda)"}]
        m._create_revmoproba_qolda_section(doc, tests, {2: json.dumps(natija)}, order_info)
        t = doc.tables[-1]
        return {row.cells[0].text.strip(): (row.cells[1].text.strip(),
                                            [(r.text, bool(r.bold)) for r in row.cells[2].paragraphs[0].runs
                                             if r.text.strip()]) for row in t.rows[1:]}

    bola8 = {"jins": "Ayol", "yosh": 8, "tugilgan_sana": "2018-05-01", "sana_vaqt": "2026-12-18 09:00"}
    r = revmo_blanka(bola8, {"rf": 5, "crp": 2, "aslo": 180})
    a = r.get("ASLO (Antistreptolizin-O)")
    tekshir("bola ASLO: ikkala qator, bolalari qalin", a[1],
            [("0-14 yosh: 0-150", True), ("Kattalar: 0-200", False)])
    tekshir("bola ASLO 180 ↑ (bolalar normasidan)", "↑" in a[0], True)
    tekshir("RF oddiy norma o'zgarmadi", r.get("RF (Revmatoidniy faktor)")[1], [("0-14", False)])

    r = revmo_blanka(katta, {"rf": 5, "crp": 2, "aslo": 180})
    a = r.get("ASLO (Antistreptolizin-O)")
    tekshir("katta ASLO: faqat kattalar", a[1], [("0-200", False)])
    tekshir("katta ASLO 180 normada", a[0], "180")

    # ── 3) Natija jadvali uchun tanlov (select_norma_by_patient) ─────────────
    tekshir("Natija jadvali: chaqaloq 3 kun",
            m.bilirubin_normasi_bemorga(BILI, "umumiy", "Erkak", 0, 3), "26-205")
    tekshir("Natija jadvali: katta",
            m.bilirubin_normasi_bemorga(BILI, "umumiy", "Erkak", 35, None), "3.4-20.5")
    tekshir("select: kun+jins", m.select_norma_by_patient(
        "0-5 kun Erkak: 10-20; 0-5 kun Ayol: 12-22; Kattalar: 1-5", "Ayol", 0, age_days=2), "12-22")
    tekshir("select: ≥18 yosh (18 kiradi)", m.select_norma_by_patient(
        "0-17 yosh: 1-2; ≥18 yosh: 3-4", "Erkak", 18), "3-4")

    # Oddiy norma (yoshsiz) — blankada oldingidek
    tekshir("oddiy norma: bilirubin katta (eski)", m.bilirubin_normasi_bemorga("3.4-20.5", "umumiy", "", 35, None),
            "3.4-20.5")
    tekshir("oddiy norma: chaqaloqqa dastur namunasi",
            m.bilirubin_normasi_bemorga("3.4-20.5", "umumiy", "", 0, 1), "58-197")

    root.destroy()
finally:
    try:
        _ASL.close()          # TEMPORARY jadvallar shu bilan yo'qoladi
    except Exception:
        pass
    print("(vaqtinchalik jadvallar yopildi)")

# Faqat vaqtinchalik jadvallarga yozilganmi
begona = []
for q in YOZUVLAR:
    m_ = re.search(r"\b(?:INTO|UPDATE|TABLE(?:\s+IF\s+NOT\s+EXISTS)?|FROM)\s+`?(\w+)`?", q, re.I)
    jadval = m_.group(1).lower() if m_ else "?"
    if jadval not in VAQTINCHA:
        begona.append(q[:120])
tekshir("yozuvlar faqat vaqtinchalik jadvallarga", begona, [])
tekshir("yozuv so'rovlari bo'ldi", len(YOZUVLAR) > 0, True)
tekshir("doimiy tahlillar_norma o'zgarmadi", _doimiy_soni(), DOIMIY_OLDIN)

print()
print("XATOLAR:", xato)
raise SystemExit(1 if xato else 0)

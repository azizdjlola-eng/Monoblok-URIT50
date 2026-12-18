# -*- coding: utf-8 -*-
"""Sinov: alohida oynada kiritiladigan tahlillarning normasi «✏ Normani o'zgartirish» bilan
o'zgaradi va natija oynasi, strelka, blanka bir xil normani oladi (2026-12-18).

Baza: lab_tizim_sinov dagi bitta ulanishning TEMPORARY jadvallari (tests_norma_jadval_baza_sinov
kabi) — doimiy jadvallarga yozilmaydi. maxsus_jadvallar / bio_blanka sozlamasi — xotirada.
Oynalar ko'rinmaydi, klaviatura/fokus olinmaydi.

Ishga tushirish:  python tests_norma_tahrir_oyna_sinov.py
"""
import json
import re
import tkinter as tk
from tkinter import messagebox

import mysql.connector
from docx import Document

import bio_blanka as bb
import maxsus_jadval as mj
import monoblok_dastur as m
from monoblok_db_config import DB_CONFIG

SINOV_DB = "lab_tizim_sinov"
VAQTINCHA = ("tahlillar_norma", "tahlillar", "birliklar")
YOZ_RE = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE|ALTER|CREATE|DROP|TRUNCATE|RENAME)\b", re.I)
YOZUVLAR = []
xato = 0


def tekshir(nom, haqiqiy, kutilgan=True):
    global xato
    ok = haqiqiy == kutilgan
    xato += not ok
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


class _Kursor:
    def __init__(self, cur):
        self._c = cur

    def execute(self, q, params=None, *a, **k):
        if YOZ_RE.match(q or ""):
            YOZUVLAR.append(" ".join(str(q).split()))
        return self._c.execute(q, params, *a, **k) if params is not None else self._c.execute(q, *a, **k)

    def __getattr__(self, n):
        return getattr(self._c, n)


class _Ulanish:
    def __init__(self, c):
        self._c = c

    def cursor(self, *a, **k):
        k["buffered"] = True
        return _Kursor(self._c.cursor(*a, **k))

    def close(self):
        pass

    def __getattr__(self, n):
        return getattr(self._c, n)


_ASL = mysql.connector.connect(database=SINOV_DB, **{k: v for k, v in DB_CONFIG.items() if k != "database"})
_ASL.autocommit = True
ULANISH = _Ulanish(_ASL)
BB = {"s": bb._toza({})}
MJ = {"s": {}}
OGOH = []

KATALOG = [(55, "Bilirubin", "BIO", "", ""), (126, "LIPID SPEKTRI", "BIO", "", ""),
           (127, "BUYRAK PANELI", "BIO", "", ""), (41, "Kreatinin", "BIO", "Erkak: 44-115, Ayol: 44-97", "mkmol/l"),
           (74, "Protrombin Time (PTI, PT/MNO)", "COAG", "", ""), (76, "ACHTV", "COAG", "25.4-36.9", "sek"),
           (136, "Buyrak UZI", "TEST", "", "")]
PT_SHABLON = {"type": "multi_component", "components": [
    {"name": "PT sekundalarda", "key": "pt_sek", "unit": "sek", "norma": "13-15", "readonly": False},
    {"name": "PT bo'yicha Kviku (%)", "key": "pt_kviku", "unit": "%", "norma": "70.0-100.0", "readonly": False},
    {"name": "MNO / INR", "key": "pt_mno", "unit": "INR", "norma": "0.90-1.15", "readonly": False}]}
UZI_SHABLON = {"type": "uzi", "components": [{"key": "chap", "name": "Chap buyrak", "guruh": "O'lcham"}]}

try:
    cur = _ASL.cursor()
    for t in VAQTINCHA:
        cur.execute(f"SHOW CREATE TABLE {t}")
        ddl = "\n".join(q for q in cur.fetchone()[1].split("\n") if "FOREIGN KEY" not in q)
        cur.execute(re.sub(r",\s*\)", "\n)", ddl).replace("CREATE TABLE", "CREATE TEMPORARY TABLE", 1))
    for tid, nom, gr, norma, birlik in KATALOG:
        cur.execute("INSERT INTO tahlillar (id, nomi, sample) VALUES (%s, %s, %s)", (tid, nom, gr))
        sh = {74: PT_SHABLON, 136: UZI_SHABLON}.get(tid)
        cur.execute("INSERT INTO tahlillar_norma (tahlil_id, tahlil_nomi, guruh, norma, birlik, result_template) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (tid, nom, gr, norma, birlik, json.dumps(sh, ensure_ascii=False) if sh else None))

    m.db_conn = lambda: ULANISH
    bb.sozlama = lambda force=False: json.loads(json.dumps(BB["s"]))
    bb.saqla = lambda s: (BB.__setitem__("s", s), True)[-1]
    mj.sozlama = lambda force=False: json.loads(json.dumps(MJ["s"]))
    mj.saqla = lambda s: (MJ.__setitem__("s", mj._toza(s)), True)[-1]
    messagebox.askyesno = lambda *a, **k: True
    messagebox.showinfo = lambda *a, **k: None
    messagebox.showwarning = lambda t="", x="", **k: OGOH.append(x)
    messagebox.showerror = lambda t="", x="", **k: OGOH.append("XATO: " + str(x))
    m._xabar = m._eslatma = lambda *a, **k: None
    m._panel_oldingi = lambda *a, **k: None

    root = tk.Tk()
    root.withdraw()
    ASL_TOPLEVEL = tk.Toplevel

    def _yashirin(*a, **k):                # oynalar ekranga chiqmasin
        w = ASL_TOPLEVEL(*a, **k)
        w.withdraw()
        w.deiconify = lambda: None
        return w
    tk.Toplevel = _yashirin
    tk.Misc.grab_set = lambda self: None
    tk.Misc.focus_set = lambda self: None

    KATTA = {"jins": "Erkak", "yosh": 35, "tugilgan_sana": "1991-03-02", "sana_vaqt": "2026-12-18 09:00"}
    CHAQALOQ = {"jins": "Erkak", "yosh": 0, "tugilgan_sana": "2026-12-15", "sana_vaqt": "2026-12-18 09:00"}
    Klass = next(v for v in vars(m).values() if isinstance(v, type) and "show_gtt_form" in vars(v))
    app = Klass.__new__(Klass)
    app.root, app.current_order_id, app.current_bemor_data = root, None, dict(KATTA)
    app.test_results, app.current_tests, app.is_saved = {}, [], True
    app.status_var = tk.StringVar(root)
    app.load_tests = lambda *a, **k: None
    app._mark_result_pending = lambda *a, **k: None
    SAQLANGAN = {}
    app._save_test_result_to_tree = lambda tid, j, n: SAQLANGAN.__setitem__(tid, (j, n))

    def hamma(w, tur):
        out = [w] if isinstance(w, tur) else []
        for c in w.winfo_children():
            out += hamma(c, tur)
        return out

    def matnlar(w):
        return [str(x.cget("text")) for x in hamma(w, (tk.Label, m.ttk.Label))]

    def tugma(w, matn):
        return next(b for b in hamma(w, (tk.Button, m.ttk.Button)) if matn in str(b.cget("text")))

    def oxirgi(ota=root):
        return [w for w in ota.winfo_children() if isinstance(w, ASL_TOPLEVEL)][-1]

    # ── 1) Maxsus jadvalli oynalar: har birida tugma, o'zgarish → oyna + blanka ──────
    HOLATLAR = [   # (tahlil nomi, oyna, jadval, kalit, ustun, yangi norma, blanka, natija)
        ("Mujskoy mazok (Erkaklar surtmasi)", "show_urologik_form", "urologik", "leykot", 0, "0-7",
         m.create_urologik_table_in_doc, {"leykot": "3"}),
        ("Brutselyoz (Reaktsiya Xedelson +  Rayta)", "show_brusellez_form", "brusellez", "rayta", 0, "< 1:50",
         m.create_brusellez_table_in_doc, {"rayta_natija": "Manfiy (-)"}),
        ("Najas tahlili (Gijja uchun)", "show_najas_form", "najas", "sutkalik_miqdori", 0, "90-260 gr",
         m.create_najas_table_in_doc, {"sutkalik_miqdori": "120"}),
        ("Siydikning Nechiporenko tahlili", "show_nechiporenko_form", "nechiporenko", "leykot", 1, "1500 gacha",
         m.create_nechiporenko_table_in_doc, {"leykot": "1800"}),
        ("Glyukozaga tolerantlik testi", "show_gtt_form", "gtt", "natoshchak", 0, "3,9-5,5",
         m.create_gtt_table_in_doc, {"natoshchak": 5.8}),
        ("Spermogramma", "show_spermogramma_form", "spermogramma", "xajmi", 0, "1.5-6 ml",
         m.create_spermogramma_table_in_doc, {"xajmi": "2"}),
        ("Pepsinogen I", "show_pepsinogen_form", "pepsinogen", "pg1", 0, "40-120",
         m.create_pepsinogen_table_in_doc, {"pg1": "125", "pg2": "20", "pg_ratio": "6.25"}),
        ("Qondan mazok (morfologiya) ko'rish", "show_qondan_mazok_form", "qondan_mazok", "segment", 0, "45-70",
         m.create_qondan_mazok_table_in_doc, {"segment": "50"}),
    ]
    for nom, forma, jadval, kalit, ustun, yangi, blanka, natija in HOLATLAR:
        app.current_tests = [{"id": 5, "nomi": nom, "tahlil_id": None}]
        app.test_results = {5: json.dumps(natija)}
        tekshir(f"{jadval}: nomdan topildi", app._maxsus_norma_jadvallari(nom), (jadval,))
        getattr(app, forma)(5, nom, app.current_tests[0])
        d = oxirgi()
        std = mj.normalar(jadval)
        tekshir(f"{jadval}: oynada blankadagi standart norma",
                all(any(n[0] in x for x in matnlar(d)) for n in std.values()))
        tugma(d, "Normani o'zgartirish").invoke()
        w = oxirgi(d)
        maydon = w.maydonlar[(jadval, kalit)][ustun]
        tekshir(f"{jadval}: maydonda hozirgi norma", maydon.get(), std[kalit][ustun])
        maydon.set(yangi)
        w.saqla_fn()
        tekshir(f"{jadval}: oyna darhol yangilandi", any(yangi in x for x in matnlar(d)))
        saq = {q["kod"]: q["normalar"] for q in MJ["s"][jadval]["qatorlar"]}
        tekshir(f"{jadval}: faqat o'zgargan norma saqlandi",
                [k for k, v in saq.items() if any(v)], [kalit])
        doc = Document()
        blanka(doc, json.dumps(natija), KATTA)
        kataklar = [c.text for t in doc.tables for r in t.rows for c in r.cells]
        tekshir(f"{jadval}: blankada yangi norma", yangi in kataklar)
        if jadval == "gtt":
            tekshir("gtt blanka: 5.8 endi ↑", any("5.8 ↑" in x for x in kataklar))
            ms = matnlar(d)
            tekshir("gtt oyna: 5.8 Yuqori", any("Yuqori" in x for x in ms))
            xul = [v for v in (d.tk.globalgetvar(x.cget("textvariable")) for x in hamma(d, tk.Label)
                               if str(x.cget("textvariable"))) if "soat" in str(v) or "Natoshchak" in str(v)]
            tekshir("gtt xulosa yangi chegaradan", "buzilgan (5.5–7.0)" in xul[0])
        if jadval == "pepsinogen":
            tekshir("pepsinogen blanka: 125 ↑", any("125 ↑" in x for x in kataklar))
        if jadval == "nechiporenko":
            lim = next(r for r in mj.moslash("nechiporenko", m.NECHIPORENKO_ROWS) if r[1] == "leykot")
            tekshir("nechiporenko: rang chegarasi 1500", lim[5], 1500)
        d.destroy()
    tekshir("boshqa jadvallar saqlanib qoldi", sorted(MJ["s"]), sorted(h[2] for h in HOLATLAR))

    # Tushunarsiz norma — saqlanmaydi; standartga qaytarish; nom/yashirish saqlanadi
    w = mj.norma_oyna(root, ("gtt",))
    w.maydonlar[("gtt", "bir_soat")][0].set("9,4")
    OGOH.clear()
    w.saqla_fn()
    tekshir("gtt «9,4» — ogohlantirish", any("tushunarsiz" in x for x in OGOH))
    w.maydonlar[("gtt", "bir_soat")][0].set("")
    w.maydonlar[("gtt", "natoshchak")][0].set("3,2 – 6,1")
    MJ["s"]["gtt"]["qatorlar"][2].update(nom="2 soatdan keyin", korsat="yashirin")
    w.saqla_fn()
    q = {x["kod"]: x for x in MJ["s"]["gtt"]["qatorlar"]}
    tekshir("standart norma «» bo'lib saqlanadi", (q["natoshchak"]["normalar"], q["bir_soat"]["normalar"]),
            (["", ""], ["", ""]))
    tekshir("nom va yashirish o'zgarmadi", (q["ikki_soat"]["nom"], q["ikki_soat"]["korsat"]),
            ("2 soatdan keyin", "yashirin"))
    tekshir("yashirilgan qator ham normalarda", mj.normalar("gtt")["ikki_soat"][0], "≤7,8")
    for s_, kut in (("<9,4", (None, 9.4)), ("7,8 dan kam", (None, 7.8)), (">3", (3.0, None)),
                    ("≤9,4", (None, 9.4)), ("3,2 – 6,1", (3.2, 6.1))):
        tekshir(f"chegara {s_}", m._pt.chegara(s_), kut)
    for nom in ("Ginekologik surtma", "TORCH test IgM va IgG (to'liq)", "Kreatinin", "Buyrak UZI"):
        tekshir(f"oddiy norma oynasi: {nom}", app._maxsus_norma_jadvallari(nom), ())

    # ── 2) Bazadagi shablonli panellar ────────────────────────────────────────────────
    def shablon(nom):
        c = ULANISH.cursor(dictionary=True)
        c.execute("SELECT result_template FROM tahlillar_norma WHERE tahlil_nomi = %s", (nom,))
        r = c.fetchone()["result_template"]
        return json.loads(r) if r else None

    def norma_oynasi(nom, **qiymat):
        win = tk.Toplevel(root)
        o = m.TahlilKiritishOynasi(win, tahlil_nomi=nom)
        oldin = {k: v.get() for k, v in o.sub_norma_vars.items()}
        for k, v in qiymat.items():
            o.sub_norma_vars[k].set(v)
        OGOH.clear()
        o.save_or_update()
        tekshir(f"{nom}: saqlashda xato yo'q", OGOH, [])
        return oldin

    def oyna_normalari(nom, tid, bemor):
        app.current_bemor_data = dict(bemor)
        app.test_results = {}
        app.current_tests = [{"id": 5, "nomi": nom, "tahlil_id": tid}]
        app.show_result_input_dialog(5)
        d = oxirgi()
        ns = [x[7:] for x in matnlar(d) if x.startswith("Norma: ")]
        bor = any("Normani o'zgartirish" in str(b.cget("text")) for b in hamma(d, tk.Button))
        return d, ns, bor

    def blanka(fn, nom, tid, natija, bemor):
        doc = Document()
        fn(doc, [{"id": 2, "tahlil_id": tid, "nomi": nom}], {2: json.dumps(natija)}, bemor)
        return [(r.cells[1].text, r.cells[2].text) for r in doc.tables[-1].rows[1:]]

    # Bilirubin: shablon yo'q → standart ko'rinib turadi, Erkin ham o'zgaradi
    d, ns, bor = oyna_normalari("Bilirubin", 55, KATTA)
    tekshir("bilirubin oynasida tugma", bor)
    tekshir("bilirubin standart normalar", ns, ["3,4 – 20,5", "0,86 – 5,3", "1,7 – 17,1"])
    OLD = norma_oynasi("Bilirubin", erkin="2-5 kun: 20-200; Kattalar: 1.7-16.0", umumiy="3.4-21.0")
    tekshir("norma oynasida hozirgi normalar", OLD,
            {"umumiy": "3.4-20.5", "bog_langan": "0.86-5.3", "erkin": "1.7-17.1"})
    tekshir("natija oynasi yangilanadi", app._komponent_normalari(
        "Bilirubin", {"tahlil_id": 55}, {"components": [{"key": "umumiy"}, {"key": "erkin"}]}),
        {"umumiy": "3.4-21.0", "erkin": "1.7-16.0"})
    d.destroy()
    b = blanka(m._create_bilirubin_section, "Bilirubin", 55, {"umumiy": 20.8, "bog_langan": 4, "erkin": 16.8}, KATTA)
    tekshir("blanka katta", b, [("20.8", "3.4-21.0"), ("4", "0,86 – 5,3"), ("16.8 ↑", "1.7-16.0")])
    b = blanka(m._create_bilirubin_section, "Bilirubin", 55, {"umumiy": 180, "bog_langan": 4, "erkin": 176}, CHAQALOQ)
    tekshir("blanka 3 kunlik: Erkin o'z normasi, strelkasiz", b[2], ("176", "2-5 kun: 20-200\nKattalar: 1.7-16.0"))

    # Lipid: hisoblanadigan qatorlar ham
    OLD = norma_oynasi("LIPID SPEKTRI", vldl="0.2-0.9", ka="< 2.8")
    tekshir("lipid: 10 ta maydon, hammasi to'lgan", (len(OLD), [k for k, v in OLD.items() if not v]), (10, []))
    b = blanka(m._create_lipid_spektri_section, "LIPID SPEKTRI", 126,
               {"tc": 5, "hdl": 1.1, "ldl": 3, "tg": 1, "vldl": 0.95, "ka": 2.9}, {**KATTA, "jins": "Ayol"})
    tekshir("lipid blanka: VLDL, KA yangi norma", (b[4], b[6]), (("0.95 ↑", "0.2-0.9"), ("2.9 ↑", "< 2.8")))
    tekshir("lipid blanka: HDL jinsga qarab (ayol ↓)", b[1][0], "1.1 ↓")
    d, ns, bor = oyna_normalari("LIPID SPEKTRI", 126, KATTA)
    tekshir("lipid oynasi", (bor, "0.2-0.9" in ns, "< 2.8" in ns), (True, True, True))
    d.destroy()

    # Buyrak: Kreatinin — o'z tahlilidan; BUN — paneldan
    OLD = norma_oynasi("BUYRAK PANELI", bun="1.0-3.5", umumiy_azot="1.0-4.0")
    tekshir("buyrak: Kreatinin yakka tahlil normasi", OLD["kreatinin"], "Erkak: 44-115, Ayol: 44-97")
    b = blanka(m._create_buyrak_paneli_section, "BUYRAK PANELI", 127,
               {"mochevina": 8, "kreatinin": 100}, KATTA)
    tekshir("buyrak blanka: BUN yangi norma", b[4], ("3.73 ↑", "1.0-3.5"))
    tekshir("buyrak blanka: Kreatinin", b[1], ("100", "Erkak: 44-115\nAyol: 44-97"))
    tekshir("buyrak blanka: nisbat standart", b[5], ("12.5", "10 – 20"))
    d, ns, bor = oyna_normalari("BUYRAK PANELI", 127, KATTA)
    tekshir("buyrak oynasi", (bor, "1.0-3.5" in ns), (True, True))
    d.destroy()

    # Protrombin: maydonlari bor, shablon yo'qolmaydi
    OLD = norma_oynasi("Protrombin Time (PTI, PT/MNO)", pt_sek="11-14")
    tekshir("protrombin maydonlari", OLD, {"pt_sek": "13-15", "pt_kviku": "70.0-100.0", "pt_mno": "0.90-1.15"})
    tekshir("protrombin shabloni", [c["norma"] for c in shablon("Protrombin Time (PTI, PT/MNO)")["components"]],
            ["11-14", "70.0-100.0", "0.90-1.15"])
    d, ns, bor = oyna_normalari("Protrombin Time (PTI, PT/MNO)", 74, KATTA)
    tekshir("protrombin oynasi", (bor, ns[0]), (True, "11-14"))
    d.destroy()
    norma_oynasi("Buyrak UZI")
    tekshir("UZI shabloni norma saqlanganda o'chmaydi", shablon("Buyrak UZI"), UZI_SHABLON)

    # ── 3) Asosiy jadvaldagi «Norma» ustuni — blankadagi bilan bir xil ────────────────
    del app.load_tests
    app.tests_tree = m.ttk.Treeview(root, columns=("n", "nomi", "holat", "natija", "norma"))
    app._close_active_popup = lambda *a, **k: None
    app._get_pending_results = lambda *a, **k: {}
    app.load_siydik_list = lambda *a, **k: None
    app._history_mode, app._history_orders_meta, app.current_order_id = True, {}, 1
    MJ["s"] = mj.norma_qoy({}, "gtt", {"natoshchak": ["3,9-5,5", "mmol/L"]})
    app.test_results, app.current_bemor_data = {}, dict(KATTA)
    app.current_tests = [{"id": i, "nomi": n, "tahlil_id": t, "order_id": 1} for i, (n, t) in enumerate((
        ("Bilirubin", 55), ("LIPID SPEKTRI", 126), ("BUYRAK PANELI", 127), ("KOAGULOGRAMMA to'liq", 73),
        ("Glyukozaga tolerantlik testi", 38)), start=1)]
    app.load_tests()
    jad = {}
    for it in app.tests_tree.get_children():
        v = app.tests_tree.item(it)
        jad[str(v["tags"][0])] = v["values"][4]
    tekshir("jadval: bilirubin", [jad.get(f"1_{k}") for k in ("umumiy", "bog_langan", "erkin")],
            ["3.4-21.0 mkmol/l", "0,86 – 5,3 mkmol/l", "1.7-16.0 mkmol/l"])
    tekshir("jadval: lipid", [jad.get(f"2_{k}") for k in ("vldl", "ka")], ["0.2-0.9 mmol/L", "< 2.8"])
    tekshir("jadval: buyrak", [jad.get(f"3_{k}") for k in ("kreatinin", "bun")],
            ["Erkak: 44-115, Ayol: 44-97 mkmol/l", "1.0-3.5 mmol/L"])
    tekshir("jadval: koagulogramma", jad.get("4_tt"), "11 – 18 sek")
    tekshir("jadval: GTT", [jad.get(f"5_{k}") for k in ("natoshchak", "ikki_soat")], ["3,9-5,5", "≤7,8"])

    # Yakka ACHTV — katalogdagi o'z normasi
    r = dict((x[1], x[2]) for x in m._shablon_normasini_qoy(m.KOAGULOGRAMMA_ROWS, 76, "ACHTV"))
    tekshir("ACHTV: o'z normasi, qolganlari standart", (r["achtv"], r["tt"]), ("25.4-36.9", "11 – 18"))
    tekshir("norma farqi: «<5» → «>5»", m._norma_farqli("<5", ">5"))
    tekshir("norma farqi: yozilishi", m._norma_farqli("13-15", "13 – 15"), False)

    # «🧾 Blanka ko'rinishi» dagi norma — oynada ham ko'rinadi
    BB["s"]["panellar"]["bilirubin"]["qatorlar"][1]["norma"] = "0-5"
    tekshir("blanka sozlamasi ustun", m._panel_normalari("Bilirubin", 55)["bog_langan"][0], "0-5")
    root.destroy()
finally:
    _ASL.close()

begona = [q[:100] for q in YOZUVLAR
          if (re.search(r"\b(?:INTO|UPDATE|TABLE(?:\s+IF\s+NOT\s+EXISTS)?|FROM)\s+`?(\w+)`?", q, re.I) or
              [0, "?"])[1].lower() not in VAQTINCHA]
tekshir("yozuvlar faqat vaqtinchalik jadvallarga", begona, [])
print("\nXATOLAR:", xato)
raise SystemExit(1 if xato else 0)

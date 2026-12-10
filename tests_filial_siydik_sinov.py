# -*- coding: utf-8 -*-
"""2026-12-10 o'zgarishlari sinovi (bazaga TEGMAYDI):
  1) vrachga xabar oynasi chiqmaydi;
  2) siydikda ko'p qon (foizda) / ko'p leykotsit — kiritish oynasi, Word blanka;
  3) analizator avto-blankasi: LEU/BLD darajalari (eng kuchlisi norma bo'lib chiqardi);
  4) filial analizi: qizil belgi, F2 → baza + blanka, qog'ozsiz.

    python tests_filial_siydik_sinov.py [--rasm papka]
"""
import ast
import json
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.environ["ProgramData"] = tempfile.mkdtemp()      # haqiqiy db_config o'qilmasin
import tkinter as tk  # noqa: E402
from tkinter import scrolledtext  # noqa: E402
import monoblok_dastur as M  # noqa: E402
import siydik_blanka as SB  # noqa: E402
import filial_belgi as FB  # noqa: E402
from docx import Document  # noqa: E402

RASM = sys.argv[sys.argv.index("--rasm") + 1] if "--rasm" in sys.argv else ""
jami = xato = 0


def tek(nom, shart, izoh=""):
    global jami, xato
    jami += 1
    xato += 0 if shart else 1
    print(("[OK]   " if shart else "[XATO] ") + nom + (f"   → {izoh}" if izoh and not shart else ""))


def daraxt(w):
    yield w
    for c in w.winfo_children():
        yield from daraxt(c)


S = SB._toza(None)
SB.sozlama = lambda force=False: S
cls = M.MonoblokApp
app = cls.__new__(cls)
app.root = tk.Tk()
app.root.geometry("420x330+40+40")
app.status_var = tk.StringVar()

# ── 1) Kritik qiymat — oyna YO'Q ─────────────────────────────────────────
app.test_results = {1: "8.5"}
app.current_tests = [{"id": 1, "tahlil_id": 48, "nomi": "Kaliy K"}]
app.current_bemor_data = {"fish": "Sinov"}
app.current_order_id = 1
app._fetch_norma_db_overrides = lambda: ([], [], [])
M.lab_quality.load_config = lambda force=False: json.loads(json.dumps(M.lab_quality.DEFAULT_CONFIG))
oynalar = len(app.root.winfo_children())
m = app._check_panic_values_after_save()
tek("kritik: oyna ochilmadi", len(app.root.winfo_children()) == oynalar)
tek("kritik: holat qatorida ko'rinadi", "KRITIK" in app.status_var.get() and "Kaliy" in m, app.status_var.get())
app.test_results = {1: "4.2"}
tek("norma: matn bo'sh", app._check_panic_values_after_save() == "" and app._kritik_matn == "")

# ── 2) siydik_blanka ─────────────────────────────────────────────────────
def qator(mk, kod, s=S):
    return next((q for q in SB.mikro_qatorlar(mk, s) if q["kod"] == kod), None)


tek("QON bo'sh — blankada yo'q", qator({"QON": "-"}, "QON") is None and qator({}, "QON") is None)
q = qator({"QON": "0.01"}, "QON")
tek("QON 0.01 → 0.01%, foiz, qizil", (q["natija"], q["birlik"], q.get("qizil")) == ("0.01%", "foiz", True), q)
for v in ("70%", "0.5 %"):
    q = qator({"RBC-D": v}, "RBC-D")
    tek(f"RBC-D {v} → foiz, qizil, norma '-'", (q["birlik"], q.get("qizil"), q["norma"]) == ("foiz", True, "-"), q)
tek("RBC-U 0% — qizil emas", not qator({"RBC-U": "0%"}, "RBC-U").get("qizil"))
for v in (SB.MLN_LEYKOTSIT, "1 million", "2 mln"):
    q = qator({"WBC": v}, "WBC")
    tek(f"WBC «{v}» → qizil, ko'ruv maydonida emas", q.get("qizil") and q["birlik"] == "-", q)
q = qator({"WBC": SB.TOLIQ_QOPLAGAN}, "WBC")
tek("WBC to'liq qoplagan → qizil", q.get("qizil") and q["birlik"] == "ko'ruv maydonida", q)
for kod, v in (("WBC", "4-5"), ("RBC-D", "1-2"), ("RBC-U", "10-20"), ("SEC", "2-3")):
    q = qator({kod: v}, kod)
    tek(f"oddiy {kod} {v} — o'zgarmagan", "qizil" not in q and q["birlik"] == "ko'ruv maydonida")
eski = {"mikroskopiya": [dict(x) for x in SB.DEFAULT_MIKRO if x["kod"] != "QON"]}
kodlar = [x["kod"] for x in SB._toza(eski)["mikroskopiya"]]
tek("eski sozlama: QON eritrotsit oldiga tushadi", kodlar.index("QON") == kodlar.index("RBC-D") - 1, kodlar)
tek("eski sozlama: qaytalanmaydi", kodlar.count("QON") == 1 and
    [x["kod"] for x in SB._toza(SB._toza(eski))["mikroskopiya"]] == kodlar)

# Word blanka
doc = Document()
M.create_urine_full_table_in_doc(doc, json.dumps({
    "type": "urine", "all_analytes": {"LEU": "+3 (500)", "BLD": "+3 (200)"}, "abnormal_params": ["LEU", "BLD"],
    "mikroskopiya": {"QON": "0.01%", "RBC-D": "70%", "RBC-U": "30%", "WBC": SB.MLN_LEYKOTSIT, "SEC": "2-3"}}), {},
    blanka_sozlama=S)
blanka = {r.cells[1].text: r for t in doc.tables for r in t.rows}


def rang(r):
    c = [x.font.color.rgb for x in r.cells[2].paragraphs[0].runs if x.text]
    return str(c[0]) if c and c[0] is not None else ""


for kod, matn in (("QON", "0.01%"), ("RBC-D", "70%"), ("RBC-U", "30%"), ("WBC", SB.MLN_LEYKOTSIT)):
    tek(f"blanka {kod} = {matn}, qizil", kod in blanka and blanka[kod].cells[2].text == matn
        and rang(blanka[kod]) == "FF0000", kod in blanka and (blanka[kod].cells[2].text, rang(blanka[kod])))
tek("blanka SEC 2-3 qora", rang(blanka["SEC"]) in ("", "000000"))
if RASM:
    doc.save(os.path.join(RASM, "siydik_kop_qon.docx"))

# Kiritish oynasi
app._mark_result_pending = lambda *a: None
app.tests_tree = type("T", (), {"get_children": lambda s: []})()
app.test_results = {}
rd = {"type": "urine", "all_analytes": {"LEU": "+3 500 CELL/µL", "BLD": "+3 200 CELL/µL"}}
app._show_urine_mikroskopiya_popup(5, "Siydikning umumiy tahlili", rd)
app.root.update()
pop = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
tugma = {w.cget("text").strip(): w for w in daraxt(pop) if isinstance(w, tk.Button)}
tek("oynada «%» tugmasi bor", "%" in tugma, list(tugma))


def surat(w, nom):
    if RASM:
        from PIL import ImageGrab
        w.lift(); w.attributes("-topmost", True); w.update(); w.after(400, lambda: w.setvar("_s", 1)); w.wait_variable("_s")
        x, y = w.winfo_rootx(), w.winfo_rooty()
        ImageGrab.grab((x, y, x + w.winfo_width(), y + w.winfo_height()), all_screens=True).save(os.path.join(RASM, nom))


pop.geometry("+60+40")
tugma["%"].invoke()
app.root.update()
fo = [w for w in pop.winfo_children() if isinstance(w, tk.Toplevel)][-1]
ent = [w for w in daraxt(fo) if isinstance(w, tk.Entry)]
ftug = {w.cget("text").strip(): w for w in daraxt(fo) if isinstance(w, tk.Button)}
tek("foiz oynasi: qon 0.01 tayyor turadi", ent[0].get() == "0.01")
ftug["Tasdiqlash"].invoke()
tek("foizsiz tasdiqlanmaydi", fo.winfo_exists())
ent[1].insert(0, "70")
app.root.update()
tek("o'zgarmagan = 100 − 70 = 30", ent[2].get() == "30", ent[2].get())
surat(pop, "siydik_oyna.png")
ftug["Tasdiqlash"].invoke()
app.root.update()
tek("foiz oynasi yopildi, siydik oynasi yana modal", not fo.winfo_exists() and app.root.grab_current() is pop)
surat(pop, "siydik_oyna2.png")
tugma["Saqlash"].invoke()
sq = json.loads(app.test_results[5])["mikroskopiya"]
tek("saqlandi: QON/RBC-D/RBC-U", (sq["QON"], sq["RBC-D"], sq["RBC-U"]) == ("0.01%", "70%", "30%"), sq)

# ── 3) analizator avto-blankasi ──────────────────────────────────────────
src = open(os.path.join(ROOT, "urit50_service.py"), encoding="utf-8").read()
fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "get_microscopy_values")
G = {"re": __import__("re")}
exec(ast.get_source_segment(src, fn), G)
W = ["4-5", "10-15", "50-60", "100-125", "300-400"]
D = ["1-2", "8-10", "15-20", "40-50", "100-120"]
leu = [["0 CELL/µL", "-", "", "manfiy", "NEG"], ["+-     15 CELL/µL", "+/- 15", "± (15)"],
       ["+1     70 CELL/µL", "+1 (70)", "70", "1+"], ["+2    125 CELL/µL", "125"], ["+3    500 CELL/µL", "500", "3+"]]
bld = [["0 CELL/µL", "-", ""], ["+-   10 CELL/µL", "+/-   10 CELL/µL"], ["+      25 CELL/µL", "+1 (25)", "+1      25 CELL/µL"],
       ["+2      80 CELL/µL", "80"], ["+3      200 CELL/µL", "200"]]
for i in range(5):
    for x in leu[i]:
        r = G["get_microscopy_values"](x, "0 CELL/µL")["WBC"]["value"]
        tek(f"LEU «{x}» → {W[i]}", r == W[i], r)
    for x in bld[i]:
        r = G["get_microscopy_values"]("0 CELL/µL", x)["RBC-D"]["value"]
        tek(f"BLD «{x}» → {D[i]}", r == D[i], r)

# ── 4) filial ────────────────────────────────────────────────────────────
FB.filial_nomi = lambda c, f: "Yangi bolnitsa"
for mahalliy, buyurtma, frozen, kut in ((None, 2, False, True), (None, 1, False, False), (None, None, False, False),
                                        (None, 2, True, False), (1, 2, True, True), (2, 2, True, False), (1, 2, False, True)):
    FB.mahalliy_filial_id = lambda m=mahalliy: m
    FB.buyurtma_filial_id = lambda c, o, b=buyurtma: b
    sys.frozen = frozen
    tek(f"filial: kompyuter={mahalliy} buyurtma={buyurtma} exe={frozen} → {kut}", FB.boshqa_filial(1, 1)[0] is kut)
sys.frozen = False

app.patient_info = scrolledtext.ScrolledText(app.root, width=34, height=17, font=("Arial", 10))
app.patient_info.pack(fill="both", expand=True)
app._save_print_btn = tk.Button(app.root)
app._save_print_btn.pack()
app.tahrirlash_btn = tk.Button(app.root)
bemor = {"order_id": 7, "fish": "Sinov Bemor", "yosh": 30, "sana_vaqt": "2026-12-10"}
M.filial_mijozi_tekshir = lambda oid: (True, "Yangi bolnitsa")
app.display_patient_info(bemor)
t = app.patient_info.get("1.0", "end")
tek("chap panel: eng tepada FILIAL ANALIZI", t.strip().startswith("🏥 FILIAL ANALIZI") and "Yangi bolnitsa" in t, t[:80])
tek("qizil fon", app.patient_info.tag_cget("filial_tag", "background") == "#C0392B" and app.patient_info.tag_ranges("filial_tag"))
tek("F2 tugmasi: Saqlash + Blanka", "Blanka" in app._save_print_btn.cget("text"))
surat(app.root, "filial_panel.png")
M.filial_mijozi_tekshir = lambda oid: (False, "")
app.display_patient_info(bemor)
tek("o'z bemori: belgi yo'q, F2 eski", "FILIAL" not in app.patient_info.get("1.0", "end")
    and "Chop Etish" in app._save_print_btn.cget("text"))

# F2 oqimi
izla = []
app.test_results = {1: "5"}
app._confirm_incomplete_tests = lambda a: True
app._confirm_unsaved_before_blank = lambda a: izla.append("SOROV") or True
app.save_to_db = lambda: izla.append("baza") or True
app._qogozga_chiqar = lambda p: izla.append("QOGOZ") or "P"
soxta = os.path.join(tempfile.mkdtemp(), "b.docx")
open(soxta, "w").close()
M.create_blanks_for_order = lambda oid, tr=None, file_exists_callback=None: izla.append("blanka") or (
    __import__("time").sleep(0.3) if __import__("threading").current_thread().name == "blanka_yaratish" else None) or [soxta]
M.save_pdf_to_onedrive = lambda fp, s=None: izla.append("pdf") or fp
M.os.startfile = lambda *a: izla.append("WORD")
import oyna_xabar  # noqa: E402
tugmalar = []
oyna_xabar.toast = lambda parent, matn, davomiylik_ms=0, fon=None, tugmalar=None: globals().update(
    tugmalar=list(tugmalar or []), toast_matn=matn)
M.filial_mijozi_tekshir = lambda oid: (True, "Yangi bolnitsa")


def kut(ms=1200):
    app.root.after(ms, app.root.quit)      # fon oqimi after() si uchun haqiqiy mainloop kerak
    app.root.mainloop()


app.save_and_print()
kut()
tek("filial F2: baza → blanka → pdf, qog'ozsiz, Word'siz, so'rovsiz", izla == ["baza", "blanka", "pdf"], izla)
tek("xabarda FILIAL ANALIZI", "FILIAL ANALIZI" in globals().get("toast_matn", ""))
tek("bayroqlar keyingi bemorga o'tmaydi", not getattr(app, "_skip_next_incomplete_check", False)
    and not getattr(app, "_skip_next_print_validation", False))
dict(tugmalar)["🖨 Qog'ozga chiqarish"]()
tek("zarur bo'lsa tugma bilan qog'ozga chiqadi", izla[-1] == "QOGOZ")
izla.clear()
app.print_results()
kut()
tek("filial Ctrl+P: blanka + pdf, qog'ozsiz", izla == ["SOROV", "blanka", "pdf"], izla)
izla.clear()
M.filial_mijozi_tekshir = lambda oid: (False, "")
app.save_and_print()
kut()
tek("o'z bemori F2: avvalgidek qog'ozga chiqadi", izla[:3] == ["baza", "blanka", "QOGOZ"] and "pdf" in izla, izla)

print(f"\nJAMI: {jami - xato}/{jami}" + ("  HAMMASI OK" if not xato else f"  — {xato} XATO"))
try:
    app.root.destroy()
except tk.TclError:
    pass
sys.exit(1 if xato else 0)

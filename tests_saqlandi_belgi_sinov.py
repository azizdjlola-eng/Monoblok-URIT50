# -*- coding: utf-8 -*-
"""Forma (brutsellyoz ...) natijasi saqlangach jadvalda «Saqlandi» chiqishi (2026-12-10).
Baza SOXTA — hech qayerga yozilmaydi.      python tests_saqlandi_belgi_sinov.py"""
import os
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ["ProgramData"] = tempfile.mkdtemp()
import tkinter as tk  # noqa: E402
from tkinter import ttk  # noqa: E402
sys.modules["baza_sinxron"] = None          # sinxronga hech narsa ketmasin
import monoblok_dastur as M  # noqa: E402

jami = xato = 0


def tek(nom, shart, izoh=""):
    global jami, xato
    jami += 1
    xato += 0 if shart else 1
    print(("[OK]   " if shart else "[XATO] ") + nom + (f"   → {izoh}" if izoh and not shart else ""))


class Kur:
    lastrowid = 1
    def execute(self, *a): pass
    def fetchone(self): return None
    def fetchall(self): return []
    def close(self): pass


class Conn:
    def cursor(self, **k): return Kur()
    def commit(self): pass
    def rollback(self): pass
    def close(self): pass


app = M.MonoblokApp.__new__(M.MonoblokApp)
app.root = tk.Tk()
app.root.geometry("500x200+-3000+0")
app.status_var = tk.StringVar()
app.tests_tree = ttk.Treeview(app.root, columns=("n", "nom", "st", "nat", "nor"), show="headings")
app.current_order_id = 9
app.current_bemor_data = {"fish": "Sinov", "jins": "Ayol", "yosh": 3}
app.current_tests = [{"id": 11, "nomi": "Brutselyoz (Reaktsiya Xedelson + Rayta)", "tahlil_id": 1},
                     {"id": 12, "nomi": "Pepsinogen", "tahlil_id": 2}]
app.test_results = {}
for i, t in enumerate(app.current_tests, 1):
    app.tests_tree.insert("", "end", values=(i, t["nomi"], "Kutilmoqda", "", "-"),
                          tags=(t["id"], "kutilmoqda", "row_odd"))
app._validate_results_before_save = lambda *a, **k: True
app._create_fresh_connection = lambda: Conn()
app._check_panic_values_after_save = lambda: ""
M.get_test_norma = lambda *a, **k: {}
xabarlar = []
M._xabar = lambda *a, **k: xabarlar.append(a)
M.messagebox.showerror = lambda *a, **k: xabarlar.append(("XATO",) + a)


def qator(i):
    it = app.tests_tree.item(app.tests_tree.get_children()[i])
    return it["values"][2], [str(t) for t in it["tags"]]


def forma_saqla():
    app.show_brusellez_form(11, "Brutselyoz", app.current_tests[0])
    dlg = [w for w in app.root.winfo_children() if isinstance(w, tk.Toplevel)][-1]
    stack, btn = [dlg], None
    while stack:
        w = stack.pop()
        stack += w.winfo_children()
        if isinstance(w, tk.Button) and w.cget("text") == "Saqlash":
            btn = w
    btn.invoke()


forma_saqla()
st, tg = qator(0)
tek("forma: Tayyor, test_id tegi SAQLANDI", st == "[OK] Tayyor" and tg == ["11", "tayyor", "row_odd"], (st, tg))
tek("forma yozuvi aldamaydi (bazaga F2)", "kiritildi" in app.status_var.get(), app.status_var.get())
app.faqat_saqlash()
st, tg = qator(0)
tek("BIR bosishda «Saqlandi»", st == "Saqlandi" and tg == ["11", "saqlandi", "row_odd"], (st, tg))
tek("yashil xabar chiqdi", len(xabarlar) == 1 and "saqlandi" in xabarlar[0][1].lower(), xabarlar)
tek("kiritilmagan qator o'zgarmadi", qator(1)[0] == "Kutilmoqda", qator(1))
forma_saqla()
tek("qayta tahrir: yana Tayyor", qator(0)[0] == "[OK] Tayyor", qator(0))
app.faqat_saqlash()
tek("qayta saqlash: yana Saqlandi", qator(0)[0] == "Saqlandi" and qator(0)[1][0] == "11", qator(0))
xabarlar.clear()
app._validate_results_before_save = lambda *a, **k: False
app.faqat_saqlash()
tek("saqlanmasa yashil xabar YO'Q", not xabarlar, xabarlar)
app._validate_results_before_save = lambda *a, **k: True
app.test_results = {999: "5"}
app.faqat_saqlash()
tek("0 ta natija saqlansa yashil xabar YO'Q", not xabarlar, xabarlar)
print(f"\nJAMI: {jami - xato}/{jami}")
app.root.destroy()
sys.exit(1 if xato else 0)

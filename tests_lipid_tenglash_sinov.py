# -*- coding: utf-8 -*-
"""Sinov: «Tenglashtirish» tugmasi (bazaga yozilmaydi — saqlash soxta).

Ishga tushirish:  python tests_lipid_tenglash_sinov.py
"""
import copy
import json
import tkinter as tk
from unittest import mock

import monoblok_dastur as m
import result_validator as rv

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    xato += not ok
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


BALAND = {"tc": 5.52, "hdl": 1.19, "ldl": 3.97, "tg": 6.8, "vldl": 3.09, "ldl_hdl": 3.34}
ODDIY = {"tc": 6.81, "hdl": 1.44, "ldl": 5.8, "tg": 2.1, "vldl": 0.95, "ldl_hdl": 4.03}
y, _ = m.lipid_tenglash(BALAND)
tekshir("TG 6.8: tenglanmaydi", y, None)
V = lambda d: rv.validate_result(126, "LIPID SPEKTRI", json.dumps(d))
tekshir("TG 6.8 (eski VLDL 3.09 bilan ham): ogohlantirish yo'q", V(BALAND), [])
tekshir("TG 6.8, HDL+LDL > TC: ogohlantiradi", len(V({**BALAND, "ldl": 5.8})), 1)
tekshir("TG 2.1: ogohlantiradi", len(V(ODDIY)), 1)
tekshir("VLDL olib tashlanadi / qoladi", ("vldl" in m.lipid_vldlsiz(BALAND), "vldl" in m.lipid_vldlsiz(ODDIY)), (False, True))
tekshir("chegara 4.49 / 4.5", (m.lipid_tg_baland("4,49"), m.lipid_tg_baland(4.5), m.lipid_tg_baland("")), (False, True, False))

# Blanka
from docx import Document
for nom, d, bor in (("6.8", BALAND, False), ("2.1", ODDIY, True)):
    with mock.patch.object(m, "_panel_oldingi", lambda *a, **k: None):
        doc = Document()
        m._create_lipid_spektri_section(doc, [{"id": 1, "tahlil_id": 126, "nomi": "LIPID SPEKTRI"}],
                                        {1: json.dumps(d)}, {"jins": "Erkak"})
    matn = " ".join(c.text for q in doc.tables[0].rows for c in q.cells)
    tekshir(f"blanka TG {nom}: VLDL qatori", "VLDL" in matn, bor)
    tekshir(f"blanka TG {nom}: TG chiqadi", str(d["tg"]) in matn, True)
y, _ = m.lipid_tenglash(ODDIY)
tekshir("TG 2.1: LDL Fridvald", y, {**ODDIY, "ldl": 4.42, "ldl_hdl": 3.07})
tekshir("HDL+LDL > TC: mumkin emas", m.lipid_tenglash({**BALAND, "ldl": 5.0})[0], None)
tekshir("TG yo'q: mumkin emas", m.lipid_tenglash({"tc": 5, "hdl": 1, "ldl": 3})[0], None)

# ── Haqiqiy oynalar ──
root = tk.Tk()
root.geometry("900x700+50+50")


def tugmalar(w):
    for c in w.winfo_children():
        if c.winfo_class() in ("Button", "TButton"):
            yield c
        yield from tugmalar(c)


class Soxta:
    def __init__(self, data):
        self.root = root
        self.current_order_id = 1
        self.current_bemor_data = {}
        self.current_tests = [{"id": 1, "tahlil_id": 126, "nomi": "LIPID SPEKTRI"}]
        self.test_results = {1: json.dumps(data)}
        self.saqlangan = []
        self.status_var = tk.StringVar(root)
        self.load_tests = lambda: None
    _komponent_normalari = lambda s, *a: {}
    _norma_tugma = lambda s, *a, **k: None
    _mark_result_pending = lambda s, *a: None
    _fetch_norma_db_overrides = lambda s: ([], [], [])
    _delta_check_issues = lambda s, rows: []
    _build_validation_rows = None

    def save_test_result(self, o, n, data, t):
        self.saqlangan.append(copy.deepcopy(data))
        return True


Ilova = next(v for v in vars(m).values() if isinstance(v, type) and hasattr(v, "show_template_based_dialog"))
for n in ("show_template_based_dialog", "_build_validation_rows", "_validate_results_before_save",
          "_lipid_tenglash_taklifi", "_lipid_tenglashni_qoy"):
    setattr(Soxta, n, getattr(Ilova, n))

korindi = []


def bos(matn):
    """Ochiq ogohlantirish oynasida `matn` li tugmani bosadi."""
    def ish():
        def oynalar(w):
            for c in w.winfo_children():
                if isinstance(c, tk.Toplevel):
                    yield c
                yield from oynalar(c)
        for o in oynalar(root):
            if "XATOLIK EHTIMOLI" in o.title():
                o.update()
                t = {b.cget("text"): b for b in tugmalar(o)}
                korindi.append([k for k in t])
                o_eni = o.winfo_width()
                tekshir("tugmalar oynaga sig'adi", all(
                    b.winfo_rootx() + b.winfo_width() <= o.winfo_rootx() + o_eni
                    and b.winfo_width() >= b.winfo_reqwidth() for b in t.values()), True)
                next((b for k, b in t.items() if matn in k), next(iter(t.values()))).invoke()
                return
        root.after(100, ish)
    root.after(200, ish)


def oyna(data):
    s = Soxta(data)
    s.show_template_based_dialog(1, "LIPID SPEKTRI", s.current_tests[0],
                                 copy.deepcopy(m._LIPID_ZAXIRA_SHABLON))
    d = [c for c in root.winfo_children() if isinstance(c, tk.Toplevel)][-1]
    return s, d, next(b for b in tugmalar(d) if "SAQLASH" in b.cget("text"))


with mock.patch.object(rv, "_play_sound", lambda c: None):
    for nom, data, kut in (("TG 2.1", ODDIY, (4.42, 0.95)),):
        korindi.clear()
        s, d, saqla = oyna(data)
        bos("Tenglashtirish")
        saqla.invoke()
        r = s.saqlangan[-1]
        tekshir(f"oyna {nom}: LDL, VLDL", (r["ldl"], r["vldl"]), kut)
        tekshir(f"oyna {nom}: o'lchanganlar", [r[k] for k in ("tc", "hdl", "tg")], [data[k] for k in ("tc", "hdl", "tg")])
        tekshir(f"oyna {nom}: bir marta so'raldi", len(korindi), 1)
        # Qayta ochib saqlash — oyna yana chiqmasin
        s2, d2, saqla2 = oyna(r)
        korindi.clear()
        saqla2.invoke()
        tekshir(f"qayta ochish {nom}: so'ralmaydi", (korindi, s2.saqlangan[-1]["vldl"]), ([], kut[1]))

    korindi.clear()
    s, d, saqla = oyna(BALAND)
    saqla.invoke()
    r = s.saqlangan[-1]
    tekshir("oyna TG 6.8: so'ralmaydi, VLDL yo'q", (korindi, r.get("vldl"), r["ldl"], r["tg"]), ([], None, 3.97, 6.8))

    s, d, saqla = oyna(ODDIY)
    bos("Tuzataman")
    saqla.invoke()
    tekshir("Tuzataman: saqlanmaydi", (s.saqlangan, bool(d.winfo_exists())), ([], True))
    d.destroy()

    s = Soxta(ODDIY)
    bos("Tenglashtirish")
    tekshir("F2/Ctrl+S yo'li davom etadi", s._validate_results_before_save("t"), True)
    tekshir("F2 yo'li: LDL", json.loads(s.test_results[1])["ldl"], 4.42)

    korindi.clear()
    s = Soxta({**BALAND, "ldl": 5.8})
    bos("Tuzataman")
    s._validate_results_before_save("t")
    tekshir("mumkin bo'lmasa tugma yo'q", any("Tenglash" in k for k in korindi[0]), False)

root.destroy()
print(f"\n{'HAMMASI OK' if not xato else str(xato) + ' ta XATO'}")
raise SystemExit(1 if xato else 0)

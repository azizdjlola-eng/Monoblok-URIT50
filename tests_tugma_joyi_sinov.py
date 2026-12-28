# -*- coding: utf-8 -*-
"""Sinov: alohida ochiladigan natija oynalarida tugmalar joyi (egasi, 2026-12-27):
«✏ Normani o'zgartirish» chapda, «Bekor» uning yonida, «Saqlash» o'ng chetda; hammasi
oynaga sig'adi va ustma-ust tushmaydi.

Oynalar alohida Windows ish stolida chiziladi (ekranda ko'rinmaydi), bazaga ulanilmaydi,
hech qanday «Saqlash» bosilmaydi.

Ishga tushirish:  python tests_tugma_joyi_sinov.py [rasm papkasi]
"""
import ctypes
import os
import sys
import time
import tkinter as tk
from ctypes import wintypes
from tkinter import messagebox, ttk

u32, g32 = ctypes.windll.user32, ctypes.windll.gdi32
u32.CreateDesktopW.restype = wintypes.HANDLE
u32.CreateDesktopW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p,
                               wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
u32.SetThreadDesktop.argtypes = [wintypes.HANDLE]

import maxsus_jadval as mj
import monoblok_dastur as m

stol = u32.CreateDesktopW("tugma_joyi_sinov", None, None, 0, 0x10000000, None)
if not stol or not u32.SetThreadDesktop(stol):
    raise SystemExit("Alohida ish stoli ochilmadi — sinov egasining ekranida yuritilmaydi")

RASM = sys.argv[1] if len(sys.argv) > 1 else None
xato = 0


def tekshir(nom, ok, izoh=""):
    global xato
    xato += not ok
    print(("OK    " if ok else "XATO  ") + nom + (f"  {izoh}" if izoh else ""))


m.db_conn = lambda *a, **k: None        # bazaga ulanilmaydi
mj.sozlama = lambda force=False: {}
for _n in ("showinfo", "showwarning", "showerror"):
    setattr(messagebox, _n, lambda t="", x="", **k: print("   xabar:", t, "|", str(x)[:150]))
messagebox.askyesno = messagebox.askokcancel = messagebox.askyesnocancel = lambda *a, **k: False


def hamma(w, tur):
    out = [w] if isinstance(w, tur) else []
    for c in w.winfo_children():
        if not isinstance(c, tk.Toplevel):
            out += hamma(c, tur)
    return out


def rasm(win, nom):
    from PIL import Image
    h = u32.GetParent(win.winfo_id()) or win.winfo_id()
    r = wintypes.RECT()
    u32.GetWindowRect(h, ctypes.byref(r))
    w, b = r.right - r.left, r.bottom - r.top
    for f in (u32.GetWindowDC, g32.CreateCompatibleDC, g32.CreateCompatibleBitmap, g32.SelectObject):
        f.restype = ctypes.c_void_p
    dc = ctypes.c_void_p(u32.GetWindowDC(h))
    mdc = ctypes.c_void_p(g32.CreateCompatibleDC(dc))
    bmp = ctypes.c_void_p(g32.CreateCompatibleBitmap(dc, w, b))
    g32.SelectObject(mdc, bmp)
    u32.PrintWindow(h, mdc, 2)
    bi = (ctypes.c_uint32 * 10)(40, w, ctypes.c_uint32(-b).value, 1 | (32 << 16), 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * b * 4)
    g32.GetDIBits(mdc, bmp, 0, b, buf, bi, 0)
    Image.frombuffer("RGB", (w, b), buf, "raw", "BGRX", 0, 1).save(os.path.join(RASM, nom + ".png"))


root = tk.Tk()
root.geometry("1200x700+0+0")
root.update()
Klass = next(v for v in vars(m).values() if isinstance(v, type) and "show_gtt_form" in vars(v))
app = Klass.__new__(Klass)
app.root, app.current_order_id = root, None
app.current_bemor_data = {"jins": "Erkak", "yosh": 35, "tugilgan_sana": "1991-03-02",
                          "sana_vaqt": "2026-12-18 09:00", "fish": "Sinov"}
app.is_saved = True
app.status_var = tk.StringVar(root)
app.load_tests = lambda *a, **k: None
UZI = {"type": "uzi", "components": [{"key": "chap", "name": "Chap buyrak", "guruh": "O'lcham"}]}
app._result_template_bazadan = lambda nom: UZI if "UZI" in nom else None

HOLAT = [   # (tahlil nomi, forma, norma tugmasi bormi)
    ("HbA1c", "show_hba1c_form", True),
    ("Glyukozaga tolerantlik testi", "show_gtt_form", True),
    ("Spermogramma", "show_spermogramma_form", True),
    ("Pepsinogen I", "show_pepsinogen_form", True),
    ("Qondan mazok (morfologiya) ko'rish", "show_qondan_mazok_form", True),
    ("Mujskoy mazok (Erkaklar surtmasi)", "show_urologik_form", True),
    ("Brutselyoz (Reaktsiya Xedelson +  Rayta)", "show_brusellez_form", True),
    ("Najas tahlili (Gijja uchun)", "show_najas_form", True),
    ("Siydikning Nechiporenko tahlili", "show_nechiporenko_form", True),
    ("Siydikning Zimnitskiy tahlili", "show_zimnitskiy_form", False),
    ("Ginekologik surtma", "show_ginekologik_form", False),
    ("TORCH test IgM va IgG (to'liq)", "show_torch_form", False),
    ("Buyrak UZI", "show_uzi_protokol_form_v2", False),
    ("Qon guruhi", "show_blood_group_dialog", False),
    ("Bilirubin", None, True),
    ("LIPID SPEKTRI", None, True),
    ("BUYRAK PANELI", None, True),
    ("KOAGULOGRAMMA to'liq", None, True),
]
for i, (nom, forma, normali) in enumerate(HOLAT, 1):
    t = {"id": 5, "nomi": nom, "tahlil_id": None}
    app.current_tests, app.test_results = [t], {}
    oldin = set(root.winfo_children())
    if forma and not hasattr(app, forma):
        tekshir(nom, False, f"{forma} yo'q")
        continue
    if forma:
        getattr(app, forma)(5, nom, t)
    else:
        app.show_result_input_dialog(5)
    yangi = [w for w in root.winfo_children() if w not in oldin and isinstance(w, tk.Toplevel)]
    if not yangi:
        tekshir(nom, False, "oyna ochilmadi")
        continue
    d = yangi[-1]
    for _ in range(3):
        d.update()
    tg = {}
    for b in hamma(d, (tk.Button, ttk.Button)):
        for kalit in ("Saqlash", "Bekor", "Normani o'zgartirish"):
            if kalit in str(b.cget("text")):
                tg[kalit] = b

    def chet(b):
        x = b.winfo_rootx() - d.winfo_rootx()
        y = b.winfo_rooty() - d.winfo_rooty()
        return x, x + b.winfo_width(), y, y + b.winfo_height()
    en, boy = d.winfo_width(), d.winfo_height()
    q = [chet(tg[k]) for k in ("Normani o'zgartirish", "Bekor", "Saqlash") if k in tg]
    tekshir(f"{nom}: tugmalar to'liq", ("Normani o'zgartirish" in tg) == normali and len(q) == 2 + normali, str(list(tg)))
    tekshir(f"{nom}: tartib Norma | Bekor | Saqlash, ustma-ust emas",
            all(a[1] <= b[0] for a, b in zip(q, q[1:])), str([x[:2] for x in q]))
    tekshir(f"{nom}: oynaga sig'adi", all(x[0] >= 0 and x[1] <= en and x[3] <= boy for x in q)
            and all(b.winfo_width() >= b.winfo_reqwidth() for b in tg.values()), f"{en}x{boy} {q}")
    tekshir(f"{nom}: Saqlash o'ng chetda", en - q[-1][1] <= 60, f"o'ngdan {en - q[-1][1]} px")
    tekshir(f"{nom}: Saqlash yashil", str(tg["Saqlash"].cget("bg")) == "#28a745"
            if isinstance(tg["Saqlash"], tk.Button) else False)
    if RASM:
        time.sleep(0.4)
        d.update()
        rasm(d, f"{i:02d}")
    try:
        d.grab_release()
    except tk.TclError:
        pass
    d.destroy()
root.destroy()
print("\nXATOLAR:", xato)
raise SystemExit(1 if xato else 0)

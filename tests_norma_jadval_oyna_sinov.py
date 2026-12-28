# -*- coding: utf-8 -*-
"""Sinov: «📋 Yosh/jins jadvali» oynasi (norma_jadval.ochish_oyna), 2026-12-18.

Oyna 1-2 soniya ochiladi, tugmalar dasturdan bosiladi (invoke) — klaviatura/SendKeys yo'q,
bazaga ham, ProgramData ga ham hech narsa yozilmaydi.
  python tests_norma_jadval_oyna_sinov.py [rasm.png]   — rasm berilsa oyna surati saqlanadi
"""
import sys
import tkinter as tk
from tkinter import ttk, messagebox

import norma_jadval as nj

xato = 0
RASM = sys.argv[1] if len(sys.argv) > 1 else None


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


def _hammasi(w):
    for c in w.winfo_children():
        yield c
        yield from _hammasi(c)


def _tugma(win, matn):
    return next(c for c in _hammasi(win) if isinstance(c, (tk.Button, ttk.Button)) and c.cget("text") == matn)


def _oyna():
    return next(c for c in root.winfo_children() if isinstance(c, tk.Toplevel))


messagebox.askyesno = lambda *a, **k: True
B = "0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205; Kattalar: 3.4-20.5"
root = tk.Tk()
if RASM:
    # transient oyna yashirin ota bilan ko'rinmaydi — rasm uchun ota 1x1 piksel, ramkasiz
    root.overrideredirect(True)
    root.geometry("1x1+0+0")
else:
    root.withdraw()
holat = {}


# 1) Ochib, o'zgartirmay saqlash — matn o'zgarmaydi; tekshirish qatori 3 kunlik o'g'ilga 26-205
def _1():
    win = _oyna()
    win.update()
    labels = [c.cget("text") for c in _hammasi(win) if isinstance(c, ttk.Label)]
    holat["sinov"] = [c for c in _hammasi(win) if isinstance(c, ttk.Label)
                      and str(c.cget("textvariable"))]
    holat["sinov_matn"] = [win.getvar(str(c.cget("textvariable"))) for c in holat["sinov"]]
    if RASM:
        try:
            from PIL import ImageGrab
            import time
            win.lift()
            for _ in range(10):                  # wait_visibility EMAS — ekran yo'q bo'lsa osilib qoladi
                win.update()
                time.sleep(0.05)
            if not win.winfo_viewable():
                raise RuntimeError("oyna ekranda ko'rinmayapti (ekransiz sessiya)")
            x, y = win.winfo_rootx(), win.winfo_rooty()
            ImageGrab.grab((x, y, x + win.winfo_width(), y + win.winfo_height())).save(RASM)
            print("rasm:", RASM)
        except Exception as e:
            print("rasm olinmadi:", e)
    _tugma(win, "💾 Saqlash").invoke()


root.after(700, _1)
natija = nj.ochish_oyna(root, B, "Umumiy bilirubin", "mkmol/l")
tekshir("o'zgarmay saqlash", natija, B)
tekshir("tekshirish: 3 kunlik o'g'il", any(s.startswith("26-205") for s in holat["sinov_matn"]), True)
tekshir("bazaga yozilishi ko'rinadi", B in holat["sinov_matn"], True)


# 2) Qator qo'shib, «Erkak, 6-14 kun» normasi yozish
def _2():
    win = _oyna()
    _tugma(win, "➕ Qator qo'shish").invoke()
    win.update()
    entries = [c for c in _hammasi(win) if isinstance(c, ttk.Entry) and not isinstance(c, ttk.Combobox)]
    combos = [c for c in _hammasi(win) if isinstance(c, ttk.Combobox)]
    # oxirgi qator: dan, gacha, kat, norma (Entry) | birlik, jins (Combobox); oxirgi 3 ta Entry —
    # tekshirish maydoni (yosh) ham Entry — u eng oxirida yaratilgan emas (oldin), shuning uchun
    # jadval Entry'larini ota-frame bo'yicha ajratamiz
    jad = entries[0].master
    jad_e = [e for e in entries if e.master is jad]
    dan, gacha, _kat, norma = jad_e[-4:]
    dan.insert(0, "6")
    gacha.insert(0, "14")
    norma.insert(0, "10-150")
    jad_c = [c for c in combos if c.master is jad]
    jad_c[-1].set("Erkak")            # jins
    win.update()
    _tugma(win, "💾 Saqlash").invoke()


root.after(700, _2)
natija = nj.ochish_oyna(root, B, "Umumiy bilirubin", "mkmol/l")
tekshir("yangi qator qo'shildi", natija, B + "; 6-14 kun Erkak: 10-150")
tekshir("yangi qator tanlanadi (8 kunlik o'g'il)", nj.tanla(natija, "Erkak", 0, 8), "10-150")
tekshir("qiz bolaga emas (8 kunlik qiz)", nj.tanla(natija, "Ayol", 0, 8), "3.4-20.5")


# 3) Xato: «Yoshdan» > «Yoshgacha» — saqlanmaydi (xato oynasi), «Bekor» → None
def _3():
    win = _oyna()
    xatolar = []
    messagebox.showerror = lambda t, m, **k: xatolar.append(m)
    jad = [c for c in _hammasi(win) if isinstance(c, ttk.Entry)][0].master
    e = [c for c in _hammasi(jad) if isinstance(c, ttk.Entry) and not isinstance(c, ttk.Combobox)]
    e[0].delete(0, "end")
    e[0].insert(0, "9")             # 1-qator: 9-0 kun
    win.update()
    _tugma(win, "💾 Saqlash").invoke()
    holat["xatolar"] = xatolar
    win.update()
    _tugma(win, "Bekor").invoke()


root.after(700, _3)
natija = nj.ochish_oyna(root, B, "Umumiy bilirubin", "mkmol/l")
tekshir("xatoda saqlanmadi", natija, None)
tekshir("xato xabari", bool(holat.get("xatolar")) and "1-qator" in holat["xatolar"][0], True)

root.destroy()
print()
print("XATOLAR:", xato)
raise SystemExit(1 if xato else 0)

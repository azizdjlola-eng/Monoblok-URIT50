# -*- coding: utf-8 -*-
"""
Bloklamaydigan bildirishnoma (toast) — Registratsiya va Natija oynalari uchun.

NEGA KERAK (egasi talabi, 2026-08-15): siydik / gemotologiya / bioximiya
analizatoridan natija asosiy oynaga o'tkazilganda har safar modal oyna chiqib,
laborant sichqonchani olib borib OK bosishi kerak edi. Bu kuniga o'nlab marta
takrorlanadi va sof vaqt yo'qotish — chunki xabar hech qanday QAROR
talab qilmaydi, shunchaki "bo'ldi" deydi.

2026-12-04 (egasi): «juda ko'p oynalarda tasdiqlovchi so'rovlar… hech kim
o'qimaydi, shunchaki OK bosib yopib ketadi… oyna orqada qolib ketsa xalaqit
beradi». Shu sababli (docs/XABAR_OYNALARI_TAHLIL.md):
  • xabar()   — messagebox.showinfo o'rniga (yashil, o'zi yo'qoladi);
  • eslatma() — «Avval tanlang» kabi ogohlantirishlar o'rniga (sariq);
  • ota_oynani_tuzat() — parent= berilmagan messagebox endi ustidagi
    (grab / fokusdagi) oynaga bog'lanadi va uning ORQASIDA QOLMAYDI.

⚠️ FAQAT MUVAFFAQIYAT va «hech narsa qilinmadi» xabarlari uchun. Xato va
haqiqiy ogohlantirishlar MODAL bo'lib qolishi SHART — ular ko'rilmay o'tib
ketmasligi kerak. Bugungi kunning eng qimmat xatolari aynan "jim o'tib
ketgan" xatolar edi.
"""

import tkinter as tk

YASHIL = "#1b5e20"
SARIQ = "#e65100"

# Hozir ekrandagi toastlar — yangisi eskisining USTIGA taxlanadi
_faol = []


def _tirikmi(w):
    try:
        return bool(w is not None and w.winfo_exists())
    except Exception:
        return False


def _ega_oyna(parent=None):
    """Toast / messagebox qaysi oynaga tegishli: berilgan parent → grab
    qilgan oyna (modal dialog) → fokusdagi oyna → asosiy oyna."""
    if _tirikmi(parent):
        try:
            return parent.winfo_toplevel()
        except Exception:
            return parent
    root = getattr(tk, "_default_root", None)
    if not _tirikmi(root):
        return None
    try:
        g = root.grab_current()
        if _tirikmi(g) and g.winfo_viewable():
            return g.winfo_toplevel()
    except Exception:
        pass
    try:
        f = root.focus_get()
        if _tirikmi(f):
            t = f.winfo_toplevel()
            if t.winfo_viewable():
                return t
    except Exception:
        # focus_get() ochiq Combobox ro'yxatida KeyError beradi
        pass
    return root


def toast(parent, matn: str, davomiylik_ms: int = 3500, fon: str = YASHIL,
          tugmalar=None):
    """Bloklamaydigan xabar. Ustiga bosilsa darhol yopiladi.

    parent — Tk oynasi (Toplevel yoki root): xabar shu oynaning pastki-o'ng
    burchagida chiqadi. Oyna xabardan oldin yopilsa ham xabar yo'qolmaydi
    (asosiy oynaga bog'lanadi). Xato bo'lsa jimgina hech narsa qilmaydi:
    bildirishnoma tufayli asosiy ish buzilmasin.
    tugmalar — ixtiyoriy [(matn, funksiya), ...]: xabar ichida tugma
    (masalan «📂 Ochish»). Bosilsa funksiya bajariladi va xabar yopiladi.
    """
    try:
        joy = _ega_oyna(parent)
        if joy is None:
            return None
        try:
            ega = joy._root()
        except Exception:
            ega = joy
        win = tk.Toplevel(ega)
        win.overrideredirect(True)
        try:
            win.attributes("-topmost", True)
            win.attributes("-alpha", 0.96)
        except Exception:
            pass

        ramka = tk.Frame(win, bg=fon, bd=0, highlightthickness=1,
                         highlightbackground="#ffffff")
        ramka.pack(fill="both", expand=True)
        tk.Label(ramka, text=matn, bg=fon, fg="white",
                 font=("Segoe UI", 11, "bold"), justify="left",
                 padx=18, pady=12, wraplength=420).pack()

        tugma_qatori = None
        if tugmalar:
            tugma_qatori = tk.Frame(ramka, bg=fon)
            tugma_qatori.pack(anchor="e", padx=12, pady=(0, 10))
            for t_matn, t_funk in tugmalar:
                def _bos(f=t_funk):
                    _yop(win)
                    try:
                        f()
                    except Exception:
                        pass
                tk.Button(tugma_qatori, text=t_matn, command=_bos,
                          bg="white", fg=fon, activebackground="#c8e6c9",
                          font=("Segoe UI", 10, "bold"), relief="flat",
                          cursor="hand2", padx=12, pady=2).pack(side="left", padx=(6, 0))

        win.update_idletasks()
        # Egasi oynasining PASTKI-O'NG burchagi
        try:
            px, py = joy.winfo_rootx(), joy.winfo_rooty()
            pw, ph = joy.winfo_width(), joy.winfo_height()
            if pw < 50 or ph < 50:
                raise ValueError
        except Exception:
            px = py = 0
            pw, ph = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = win.winfo_reqwidth(), win.winfo_reqheight()
        y = py + ph - h - 60
        # Oldingi toastlar hali turgan bo'lsa — ularning ustiga
        _faol[:] = [t for t in _faol if _tirikmi(t)]
        for t in _faol:
            try:
                y = min(y, t.winfo_y() - h - 8)
            except Exception:
                pass
        win.geometry(f"+{max(0, px + pw - w - 30)}+{max(0, y)}")
        _faol.append(win)

        if tugma_qatori is None:
            win.bind("<Button-1>", lambda _e: _yop(win))
            for bola in (ramka, *ramka.winfo_children()):
                bola.bind("<Button-1>", lambda _e: _yop(win))
        else:
            ramka.bind("<Button-1>", lambda _e: _yop(win))

        win.after(davomiylik_ms, lambda: _yop(win))
        return win
    except Exception:
        return None


def _yop(win):
    try:
        win.destroy()
    except Exception:
        pass
    try:
        _faol.remove(win)
    except ValueError:
        pass


def _matn(sarlavha, matn):
    m = (matn or "").strip()
    return m if m else (sarlavha or "").strip()


def xabar(sarlavha=None, matn="", parent=None, davomiylik_ms=3000,
          tugmalar=None, **_qolgan):
    """messagebox.showinfo(sarlavha, matn, parent=...) o'rniga — imzosi bir xil.

    OK bosish shart emas, fokus olinmaydi, 3 soniyada o'zi yo'qoladi.
    Uzun matn (ko'p qatorli) bo'lsa ko'proq turadi — o'qishga ulgurilsin.
    """
    m = _matn(sarlavha, matn)
    qator = m.count("\n") + 1
    davom = max(davomiylik_ms, min(9000, 2500 + 900 * qator))
    toast(parent, m, davomiylik_ms=davom, fon=YASHIL, tugmalar=tugmalar)
    return "ok"


def eslatma(sarlavha=None, matn="", parent=None, davomiylik_ms=4000,
            tugmalar=None, **_qolgan):
    """«Avval tanlang», «topilmadi», «printer tanlanmagan — PDF ochildi»
    kabi holatlar uchun: hech narsa buzilmagan, shunchaki amal bajarilmadi.
    Sariq, OK talab qilmaydi. HAQIQIY xato/ogohlantirish uchun EMAS."""
    m = _matn(sarlavha, matn)
    qator = m.count("\n") + 1
    davom = max(davomiylik_ms, min(10000, 3000 + 1000 * qator))
    toast(parent, m, davomiylik_ms=davom, fon=SARIQ, tugmalar=tugmalar)
    return "ok"


_TUZATILGAN = False
_FUNKSIYALAR = ("showinfo", "showwarning", "showerror", "askyesno",
                "askokcancel", "askyesnocancel", "askquestion", "askretrycancel")


def ota_oynani_tuzat():
    """Bir marta, dastur boshida chaqiriladi.

    tkinter.messagebox parent= berilmasa xabarni ASOSIY oynaga bog'laydi.
    Agar o'sha paytda ustida boshqa oyna (masalan «Tahlillar boshqarish»,
    grab_set qilingan) bo'lsa — xabar uning ORQASIDA qoladi, dastur
    «qotib qolgandek» ko'rinadi. Bu yerda parent= berilmagan har bir
    chaqiruvga ustidagi (grab yoki fokusdagi) oyna qo'yiladi.
    parent= berilgan chaqiruvlarga tegilmaydi.
    """
    global _TUZATILGAN
    if _TUZATILGAN:
        return
    from tkinter import messagebox as _mb
    for nom in _FUNKSIYALAR:
        asl = getattr(_mb, nom, None)
        if asl is None:
            continue

        def _oram(*a, _asl=asl, **kw):
            if kw.get("parent") is None:
                kw.pop("parent", None)
                try:
                    ega = _ega_oyna(None)
                    if ega is not None:
                        kw["parent"] = ega
                except Exception:
                    pass
            return _asl(*a, **kw)

        _oram.__name__ = nom
        _oram.__doc__ = asl.__doc__
        _oram._asl = asl
        setattr(_mb, nom, _oram)
    _TUZATILGAN = True

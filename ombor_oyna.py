# -*- coding: utf-8 -*-
"""
📦 OMBOR oynasi: qoldiq, skaner bilan kirim, partiyalar, harakatlar tarixi.

    ombor_oyna.och(ota, db, kim="", admin=False, parol=None)

`db` — yangi ulanish qaytaradigan funksiya. Hisob-kitob ombor_yadro.py da, bu yerda
faqat ko'rsatish va kiritish. Hamma ko'radi; kiritish va o'zgartirish — admin=True
(egasi qarori, docs/REJA_2027_01.md 9.3 va 9.7).

Fayl IKKALA dasturda bir xil: Registratsiya va Natija (monoblok, build_panel.EXTRA_G).
Natijada login yo'q (24.12.2026, egasi): parol(cur, matn) → login yoki None beriladi.
Shunda chiqim va «ochildi» parolsiz, lekin kim qilgani ro'yxatdan tanlanadi; kirim,
yangi tovar, tahrir va sanash admin parolini so'raydi (RUXSAT_SEK davomida bir marta).

Baza ishi ish oqimida (_Fon), tkinter ga faqat asosiy oqimda tegiladi.
1D skaner klaviatura kabi yozadi va Enter bosadi: kirim oynasida Enter SAQLAMAYDI,
keyingi maydonga o'tadi — skaner chala kirimni saqlab yubormasin.
"""
import datetime
import queue
import threading
import time
import tkinter as tk
import uuid
from tkinter import messagebox, ttk

import ombor_yadro as o

TUR_NOMI = {"reagent": "Reagent", "kontrol": "Kontrol", "kalibrator": "Kalibrator",
            "test": "Donalik test", "rasxodniy": "Rasxodniy"}
TUR_KALIT = {v: k for k, v in TUR_NOMI.items()}
HARAKAT_NOMI = {"kirim": "Kirim", "bemor": "Bemor tahlili", "qaytarish": "Qaytarildi", "qc": "Sifat nazorati",
                "kalibrovka": "Kalibrovka", "qayta": "Qayta tekshiruv", "brak": "Brak", "muddat": "Muddati o'tdi",
                "rasxod": "Rasxodniy sarfi", "inventar": "Inventarizatsiya"}
CHIQIM_NOMI = {k: HARAKAT_NOMI[k] for k in ("qc", "kalibrovka", "qayta", "brak", "muddat", "rasxod")}
YAQIN_KUN = 30
RUXSAT_SEK = 15 * 60      # admin paroli shuncha vaqt ishlatilmasa qayta so'raladi
RANG = {"qizil": "#ffd6d6", "sariq": "#fff3c4", "kulrang": "#ececec"}


# ─────────────────────────── ko'rinish yordamchilari (sinovda tekshiriladi) ───────────────────────────
def son(v):
    """Decimal → «1 200,5» (ortiqcha nollarsiz)."""
    if v is None:
        return ""
    s = f"{o._d(v):,.4f}".rstrip("0").rstrip(".")
    return s.replace(",", " ").replace(".", ",")


def sana(v):
    d = o.sana_oqi(v)
    return d.strftime("%d.%m.%Y") if d else ""


def vaqt(v):
    if isinstance(v, datetime.datetime):
        return v.strftime("%d.%m.%Y %H:%M")
    s = str(v or "")
    return f"{s[8:10]}.{s[5:7]}.{s[:4]} {s[11:16]}" if len(s) >= 16 else s


def tovar_holati(t):
    """(matn, rang) — ro'yxatdagi holat ustuni."""
    if t["tugagan"]:
        return ("Tugagan" + (" (muddati o'tgani bor)" if t["otgan_qoldiq"] > 0 else ""), "qizil")
    m = []
    if t["kam"]:
        m.append("Kam qoldi")
    if t["muddat_yaqin"]:
        m.append("Muddati yaqin")
    if t["otgan_qoldiq"] > 0:
        m.append("Muddati o'tgani bor")
    if t["partiyasiz"] > 0:
        m.append(f"Partiyasiz sarf: {son(t['partiyasiz'])}")
    return (" · ".join(m) or "Yetarli", "sariq" if m else "")


def partiya_holati(p, bugun=None):
    bugun = bugun or datetime.date.today()
    if p["qoldiq"] <= 0:
        return "Tugagan", "kulrang"
    if p["otgan"]:
        return "Muddati o'tgan", "qizil"
    if p["yaroqli_gacha"]:
        kun = (p["yaroqli_gacha"] - bugun).days
        if kun <= YAQIN_KUN:
            return ("Bugun oxirgi kun" if kun == 0 else f"{kun} kun qoldi"), "sariq"
    return "Yaroqli", ""


def xulosa(tovarlar):
    n = lambda k: sum(1 for t in tovarlar if t[k])
    qiymat = sum((t["qiymat"] for t in tovarlar), o.NOL)
    return (f"Tovar: {len(tovarlar)} ta    Tugagan: {n('tugagan')}    Kam qoldi: {n('kam')}    "
            f"Muddati yaqin: {n('muddat_yaqin')}    Ombordagi qiymat: {son(round(qiymat))} so'm")


def partiya_matni(p):
    m = f"lot {p['lot'] or '—'} · qoldiq {son(p['qoldiq'])} {p['birlik']}"
    if p["yaroqli_gacha"]:
        m += f" · {sana(p['yaroqli_gacha'])} gacha"
    return m + (" · MUDDATI O'TGAN" if p["otgan"] else "")


def xodimlar(cur):
    """Faol xodimlar ismi — Natijada chiqimni kim qilganini tanlash uchun."""
    try:
        return [str(r["fish"]) for r in o._q(cur, "SELECT fish FROM xodimlar WHERE holat='faol' ORDER BY fish")
                if r["fish"]]
    except Exception:
        return []                           # jadval yo'q — ism qo'lda yoziladi


def malumot_ol(conn):
    cur = conn.cursor()
    try:
        return {"xodimlar": xodimlar(cur), "tovarlar": o.tovarlar(cur, yaqin_kun=YAQIN_KUN), "partiyalar": o.partiyalar(cur, tugagan_ham=True),
                "harakatlar": o.harakatlar(cur), "boshlanish": o.boshlanish(cur)}
    finally:
        cur.close()


def kirim_saqla(cur, tovar_id, m, kim, kalit, yangi_kod=None):
    """Kirim + yangi shtrix-kodni bog'lash + kunlik sarf — bitta tranzaksiyada. Qaytaradi: partiya id."""
    kunlik = m.pop("kunlik_sarf", None)
    pid = o.kirim(cur, tovar_id, kim=kim, takror_kalit=kalit, **m)
    if yangi_kod:
        o.kod_bogla(cur, yangi_kod, tovar_id)
    if kunlik:
        o.tovar_tahrir(cur, tovar_id, kunlik_sarf=kunlik)
    return pid


def _joyla(win, en, boy):
    try:
        import oyna_joyi
        oyna_joyi.joylash(win, en, boy)
    except Exception:
        win.geometry(f"{en}x{boy}")


def _toast(matn, ota):
    try:
        from oyna_xabar import xabar
        xabar("Ombor", matn, parent=ota)
    except Exception:
        pass


class _Fon:
    """Ish oqimi + navbat: natija tkinter oqimida chaqiriladi."""

    def __init__(self, win):
        self.win, self.navbat = win, queue.Queue()
        self._tingla()

    def ish(self, fn, tayyor):
        def _():
            try:
                j, xato = fn(), None
            except Exception as e:
                j, xato = None, e
            self.navbat.put((tayyor, j, xato))
        threading.Thread(target=_, daemon=True).start()

    def _tingla(self):
        try:
            if not self.win.winfo_exists():
                return
        except tk.TclError:
            return
        try:
            while True:
                tayyor, j, xato = self.navbat.get_nowait()
                try:
                    tayyor(j, xato)
                except tk.TclError:
                    pass                    # oyna yopilib ulgurgan
        except queue.Empty:
            pass
        self.win.after(120, self._tingla)


# ─────────────────────────── bitta yozuv oynasi (umumiy asos) ───────────────────────────
class _Dialog:
    """Maydonlar ustuni + xato qatori + «Saqlash». Enter — keyingi maydon."""

    def __init__(self, ega, sarlavha, en, boy, ota=None):
        self.ega = ega
        w = self.win = tk.Toplevel(ota or ega.win)
        w.title(sarlavha)
        w.transient(ota or ega.win)
        _joyla(w, en, boy)
        past = ttk.Frame(w)
        past.pack(side="bottom", fill="x", padx=14, pady=10)
        self.saqla_b = tk.Button(past, text="✅ Saqlash", command=self._saqla, bg="#2e7d32", fg="white",
                                 font=("Arial", 11, "bold"), padx=18, pady=4)
        self.saqla_b.pack(side="right")
        ttk.Button(past, text="Yopish", command=w.destroy).pack(side="right", padx=8)
        self.xato_l = tk.Label(w, text="", fg="#c00000", font=("Arial", 10, "bold"), wraplength=en - 40,
                               justify="left", anchor="w")
        self.xato_l.pack(side="bottom", fill="x", padx=14)
        self.f = ttk.Frame(w)
        self.f.pack(fill="both", expand=True, padx=14, pady=10)
        self.f.columnconfigure(1, weight=1)
        self.v, self.w, self._q = {}, {}, 0
        w.bind("<Escape>", lambda _e: w.destroy())
        w.after(50, self._grab)

    def _grab(self):
        try:
            self.win.grab_set()
        except tk.TclError:
            pass

    def maydon(self, kalit, nom, qiymat="", izoh="", royxat=None, faqat_tanlash=True):
        v = self.v[kalit] = tk.StringVar(value="" if qiymat is None else str(qiymat))
        v.trace_add("write", lambda *_: self.xato_l.config(text=""))    # tuzatilgach eski xato turmasin
        ttk.Label(self.f, text=nom, font=("Arial", 10)).grid(row=self._q, column=0, sticky="w", pady=4)
        if royxat is None:
            e = ttk.Entry(self.f, textvariable=v, font=("Arial", 11))
        else:
            e = ttk.Combobox(self.f, textvariable=v, values=royxat, font=("Arial", 11),
                             state="readonly" if faqat_tanlash else "normal")
        e.grid(row=self._q, column=1, sticky="we", padx=8, pady=4)
        ttk.Label(self.f, text=izoh, foreground="#777", font=("Arial", 9)).grid(row=self._q, column=2, sticky="w")
        e.bind("<Return>", self._keyingi)
        self.w[kalit] = e
        self._q += 1
        return e

    def _keyingi(self, e):
        e.widget.tk_focusNext().focus_set()
        return "break"

    def xato(self, matn, maydon=None):
        self.xato_l.config(text=matn, fg="#c00000")
        if maydon:
            self.w[maydon].focus_set()

    def yoz(self, fn, tayyor):
        """fn(cur) ni bitta tranzaksiyada bajaradi; muvaffaqiyatda tayyor(natija)."""
        if str(self.saqla_b.cget("state")) == "disabled":
            return                          # oldingi saqlash hali tugamagan
        self.saqla_b.config(state="disabled")
        self.xato_l.config(text="")

        def bitdi(j, xato):
            if xato:
                if self.win.winfo_exists():
                    self.saqla_b.config(state="normal")
                    self.xato(xato_matni(xato))
                return
            tayyor(j)
        self.ega.yoz(fn, bitdi)

    def _saqla(self):
        raise NotImplementedError


def xato_matni(e):
    if isinstance(e, ValueError):
        return str(e)
    if "1146" in str(e) or "no such table" in str(e) or "tayyor emas" in str(e):
        return "Ombor jadvallari hali yaratilmagan. Dasturni yangilab, qayta oching."
    return "Saqlanmadi: " + str(e)[:200]


class TovarOyna(_Dialog):
    """Tovar pasporti: yangi (t=None) yoki tahrir."""

    def __init__(self, ega, t=None, kod=None, tayyor=None, ota=None, kodlar=()):
        super().__init__(ega, "Tovar: " + t["nomi"] if t else "➕ Yangi tovar", 640, 520, ota)
        self.t, self.tayyor = t, tayyor
        t = t or {}
        q = lambda k, d="": son(t[k]) if t.get(k) is not None else d
        self.maydon("nomi", "Nomi *", t.get("nomi", ""))
        tur = self.maydon("turi", "Turi *", TUR_NOMI.get(t.get("turi"), "Reagent"), royxat=list(TUR_KALIT))
        self.maydon("birlik", "Birlik *", t.get("birlik", "test"), "test, dona, ml",
                    royxat=["test", "dona", "ml"], faqat_tanlash=False)
        self.maydon("qadoqda", "Bitta qutida nechta *", q("qadoqda"), "masalan 96")
        self.maydon("min_qoldiq", "Minimal qoldiq", q("min_qoldiq", "0"), "shundan kamaysa ogohlantiradi")
        self.maydon("ishlab_chiqaruvchi", "Ishlab chiqaruvchi", t.get("ishlab_chiqaruvchi"))
        self.maydon("saqlash", "Saqlash sharoiti", t.get("saqlash"), "masalan 2–8 °C")
        self.maydon("ochilgach_kun", "Ochilgach yaroqli", t.get("ochilgach_kun"), "kun (bo'lmasa bo'sh)")
        self.maydon("kunlik_sarf", "Kunlik taxminiy sarf", q("kunlik_sarf"), "faqat rasxodniy uchun")
        self.maydon("kod", "Yangi shtrix-kod" if self.t else "Shtrix-kod", kod, "skaner qiling (ixtiyoriy)")
        if kodlar:
            ttk.Label(self.f, text="Bog'langan kodlar: " + ", ".join(kodlar), foreground="#555",
                      wraplength=580).grid(row=self._q, column=0, columnspan=3, sticky="w", pady=6)
        if not self.t:
            tur.bind("<<ComboboxSelected>>", self._tur_ozgardi)
        self.w["nomi"].focus_set()

    def _tur_ozgardi(self, _e=None):
        self.v["birlik"].set("dona" if TUR_KALIT[self.v["turi"].get()] in ("test", "rasxodniy") else "test")

    def _saqla(self):
        m = {k: v.get().strip() for k, v in self.v.items()}
        m["turi"], kod = TUR_KALIT[m["turi"]], m.pop("kod")
        if not m["nomi"]:
            return self.xato("Tovar nomini yozing", "nomi")
        if not m["qadoqda"]:
            return self.xato("Bitta qutida nechta test yoki dona borligini yozing", "qadoqda")

        def fn(cur):
            if not self.t:
                return o.tovar_qosh(cur, kod=kod or None, **m)
            o.tovar_tahrir(cur, self.t["id"], **m)
            if kod:
                o.kod_bogla(cur, kod, self.t["id"])
            return self.t["id"]

        def bitdi(tid):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast(f"Saqlandi: {m['nomi']}", self.ega.win)
            self.ega.ol(lambda: self.tayyor and self.tayyor(tid))
        self.yoz(fn, bitdi)


class KirimOyna(_Dialog):
    """Skaner bilan kirim. Saqlangach oyna yopilmaydi — keyingi qutini skaner qilsa bo'ladi."""

    def __init__(self, ega, tovar_id=None):
        super().__init__(ega, "📥 Kirim", 700, 600)
        self.tid = self.yangi_kod = None
        self._tozala_kalit()
        self.maydon("kod", "Shtrix-kod", "", "skaner qiling")
        self.w["kod"].bind("<Return>", self._skaner)
        self.maydon("tovar", "Tovar *", "", royxat=[])
        self.w["tovar"].bind("<<ComboboxSelected>>", lambda _e: self._tanla(self._nomdan()))
        ttk.Button(self.f, text="➕ Yangi tovar", command=self._yangi_tovar).grid(row=1, column=2, sticky="w")
        self.holat = tk.Label(self.f, text="", anchor="w", justify="left", wraplength=640, font=("Arial", 10))
        self.holat.grid(row=2, column=0, columnspan=3, sticky="we", pady=(0, 6))
        self._q = 3
        self.maydon("qadoq", "Quti soni", "1", "yoki pastdagi donani yozing")
        self.maydon("miqdor", "Jami test / dona", "", "quti ochilgan yoki chala bo'lsa")
        self.maydon("lot", "Lot", "", "qutidagi LOT yozuvi")
        self.maydon("srok", "Yaroqlilik muddati *", "", "31.12.2027 yoki 08/2027")
        self.maydon("narx_jami", "Jami narxi (so'm)", "", "hamma quti uchun")
        self.maydon("yetkazuvchi", "Yetkazuvchi", "", royxat=ega.yetkazuvchilar(), faqat_tanlash=False)
        self.maydon("faktura", "Faktura raqami", "")
        self.maydon("kelgan_sana", "Kelgan sana", sana(datetime.date.today()))
        self.maydon("kunlik_sarf", "Kunlik taxminiy sarf", "", "rasxodniy uchun")
        for k in ("qadoq", "miqdor", "narx_jami"):
            self.v[k].trace_add("write", lambda *_: self._hisob())
        self._royxat()
        if tovar_id:
            self._tanla(tovar_id)
        else:
            self._tanla(None)
            self.w["kod"].focus_set()

    def _tozala_kalit(self):
        self.kalit = uuid.uuid4().hex

    def _royxat(self):
        self.w["tovar"].config(values=[t["nomi"] for t in self.ega.tovarlar])

    def _nomdan(self):
        nom = self.v["tovar"].get()
        return next((t["id"] for t in self.ega.tovarlar if t["nomi"] == nom), None)

    def _tovar(self):
        return next((t for t in self.ega.tovarlar if t["id"] == self.tid), None)

    def _skaner(self, _e=None):
        kod = o._kod_toza(self.v["kod"].get())
        if not kod:
            self.w["tovar"].focus_set()
            return "break"

        def bitdi(t, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato(xato_matni(xato))
            if o._kod_toza(self.v["kod"].get()) != kod:
                return                      # javob kelguncha boshqa quti skaner qilingan
            self.xato_l.config(text="")
            if t:
                self.yangi_kod = None
                self._tanla(t["id"])
                self.w["qadoq"].focus_set()
                self.w["qadoq"].select_range(0, "end")
            else:
                self.yangi_kod = kod
                self._tanla(None)
                self.w["tovar"].focus_set()
        self.ega.oqi(lambda cur: o.kod_top(cur, kod), bitdi)
        return "break"

    def _tanla(self, tid):
        self.tid = tid
        t = self._tovar()
        self.v["tovar"].set(t["nomi"] if t else "")
        rasx = bool(t and t["turi"] == "rasxodniy")
        self.w["kunlik_sarf"].config(state="normal" if rasx else "disabled")
        self.v["kunlik_sarf"].set(son(t["kunlik_sarf"]) if rasx and t["kunlik_sarf"] is not None else "")
        self._hisob()

    def _hisob(self):
        """Tovar tanlangach: nechta kirishi va bittasining narxi — saqlashdan oldin ko'rinsin."""
        t = self._tovar()
        if not t:
            if self.yangi_kod:
                return self.holat.config(fg="#b35900", text=f"Yangi kod: {self.yangi_kod}. Tovarni ro'yxatdan "
                                         "tanlang yoki «➕ Yangi tovar» ni bosing — keyingi safar o'zi topiladi.")
            return self.holat.config(fg="#777", text="Qutidagi shtrix-kodni skaner qiling yoki tovarni tanlang.")
        try:
            m = self.v["miqdor"].get().strip()
            n = o.miqdor_oqi(m) if m else o.miqdor_oqi(self.v["qadoq"].get()) * o._d(t["qadoqda"])
            matn = f"Omborga kiradi: {son(n)} {t['birlik']}"
            narx = self.v["narx_jami"].get().strip()
            if narx:
                bir = o.miqdor_oqi(narx, nol_mumkin=True) / n
                matn += f"    1 {t['birlik']} narxi: {son(round(bir, 2))} so'm"
        except ValueError:
            matn = "Quti yoki dona sonini yozing"
        self.holat.config(fg="#1a5e20", text=f"{matn}    (hozir bor: {son(t['qoldiq'])} {t['birlik']})")

    def _yangi_tovar(self):
        def tayyor(tid):
            if self.win.winfo_exists():
                self.yangi_kod = None       # kod tovar bilan birga saqlandi
                self._royxat()
                self._tanla(tid)
                self._grab()
                self.w["qadoq"].focus_set()
        d = TovarOyna(self.ega, kod=self.yangi_kod or o._kod_toza(self.v["kod"].get()), tayyor=tayyor, ota=self.win)
        d.win.bind("<Destroy>", lambda e: e.widget is d.win and self.win.after(80, self._grab), add="+")

    def _saqla(self):
        t = self._tovar()
        if not t:
            return self.xato("Tovarni tanlang yoki shtrix-kodni skaner qiling", "tovar")
        m = {k: v.get().strip() for k, v in self.v.items() if k not in ("kod", "tovar")}
        if m["miqdor"]:
            m["qadoq"] = ""
        if t["turi"] != "rasxodniy":
            m["kunlik_sarf"] = ""
            if not m["srok"]:
                return self.xato("Yaroqlilik muddatini kiriting", "srok")
        try:
            muddat = o.srok_oqi(m["srok"])
        except ValueError as e:
            return self.xato(str(e), "srok")
        if muddat and muddat < datetime.date.today():
            return self.xato(f"Muddati allaqachon o'tgan: {sana(muddat)}. Yozuvni tekshiring.", "srok")
        if not m["narx_jami"] and not messagebox.askyesno(
                "Narx yozilmagan", "Narxsiz saqlansa, tannarx hisobiga kirmaydi.\n\nNarxsiz saqlansinmi?",
                parent=self.win):
            return self.w["narx_jami"].focus_set()
        kalit, kod = self.kalit, self.yangi_kod

        def bitdi(_pid):
            _toast(f"Kirim saqlandi: {t['nomi']}", self.ega.win)
            if self.win.winfo_exists():
                self.saqla_b.config(state="normal")
                self._tozala_kalit()
                self.yangi_kod = None
                # Yetkazuvchi, faktura va sana qoladi: bitta fakturada odatda bir nechta tovar bo'ladi.
                for k in ("kod", "miqdor", "lot", "srok", "narx_jami"):
                    self.v[k].set("")
                self.v["qadoq"].set("1")
                self._tanla(None)
                self.xato_l.config(text=f"✅ Saqlandi: {t['nomi']}. Keyingi qutini skaner qiling.", fg="#1a7a1a")
                self.w["kod"].focus_set()
            self.ega.ol()
        self.yoz(lambda cur: kirim_saqla(cur, t["id"], m, self.ega.kim, kalit, kod), bitdi)


class ParolOyna(_Dialog):
    """Admin paroli. To'g'ri bo'lsa ruxsat ochiladi va keyin() chaqiriladi."""

    def __init__(self, ega, keyin):
        super().__init__(ega, "🔒 Admin paroli", 480, 190)
        self.keyin = keyin
        self.saqla_b.config(text="Kirish")
        self.maydon("parol", "Admin paroli *")
        self.w["parol"].config(show="•")
        self.w["parol"].bind("<Return>", lambda _e: self._saqla())
        self.w["parol"].focus_set()

    def _saqla(self):
        matn = self.v["parol"].get()
        if not matn:
            return self.xato("Parolni yozing", "parol")

        def bitdi(login, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato("Tekshirib bo'lmadi: " + str(xato)[:200])
            if not login:
                self.v["parol"].set("")
                return self.xato("Parol noto'g'ri", "parol")
            self.win.destroy()
            self.ega.ruxsat_och(login)
            self.keyin()
        self.ega.oqi(lambda cur: self.ega.parol(cur, matn), bitdi)


class ChiqimOyna(_Dialog):
    """Chiqim. p berilsa — shu partiyadan; aks holda skaner: tovar va muddati eng yaqin
    lot o'zi tanlanadi, saqlangach oyna keyingi quti uchun ochiq qoladi."""
    oxirgi_kim = ""                         # shu dastur ochiq turganda oxirgi tanlangan ism

    def __init__(self, ega, p=None):
        super().__init__(ega, "📤 Chiqim", 720, 420)
        self.bitta, self.lotlar, self.tid = p is not None, [], None
        self.maydon("kod", "Shtrix-kod", "", "skaner qiling")
        self.w["kod"].bind("<Return>", self._skaner)
        self.maydon("tovar", "Tovar *", "", royxat=[t["nomi"] for t in ega.tovarlar])
        self.w["tovar"].bind("<<ComboboxSelected>>", lambda _e: self._nomdan())
        self.maydon("partiya", "Partiya (lot) *", "", royxat=[])
        self.w["partiya"].bind("<<ComboboxSelected>>", lambda _e: self._lot_tanla())
        self.holat = tk.Label(self.f, text="", anchor="w", justify="left", wraplength=660, font=("Arial", 10))
        self.holat.grid(row=self._q, column=0, columnspan=3, sticky="we", pady=(0, 6))
        self._q += 1
        self.maydon("tur", "Sababi *", "", royxat=list(CHIQIM_NOMI.values()))
        self.maydon("miqdor", "Miqdor *", "")
        self.maydon("sabab", "Izoh", "")
        if ega.parol:                       # Natija: login yo'q — ism tanlanadi
            self.maydon("kim", "Kim chiqim qilyapti *", ChiqimOyna.oxirgi_kim, royxat=ega.xodimlar,
                        faqat_tanlash=bool(ega.xodimlar))
        ttk.Button(self.saqla_b.master, text="🔓 Quti bugun ochildi (yechilmaydi)",
                   command=self._ochildi).pack(side="left")
        if p:
            self._tanla(p["tovar_id"], p["id"])
            self.v["tur"].set(CHIQIM_NOMI["muddat" if p["otgan"] else "brak"])
            self.w["miqdor"].focus_set()
        else:
            self._tanla(None)
            self.w["kod"].focus_set()

    def _nomdan(self):
        nom = self.v["tovar"].get()
        self._tanla(next((t["id"] for t in self.ega.tovarlar if t["nomi"] == nom), None))

    def _partiya(self):
        i = self.w["partiya"].current()
        return self.lotlar[i] if 0 <= i < len(self.lotlar) else None

    def _tanla(self, tid, pid=None):
        """Tovar lotlari FEFO tartibida; yaroqlisi bo'lsa o'shaning birinchisi tanlanadi."""
        self.tid = tid
        t = next((t for t in self.ega.tovarlar if t["id"] == tid), None)
        self.v["tovar"].set(t["nomi"] if t else "")
        self.lotlar = [p for p in self.ega.partiyalar if t and p["tovar_id"] == tid
                       and (p["qoldiq"] > 0 or p["id"] == pid)]
        self.w["partiya"].config(values=[partiya_matni(p) for p in self.lotlar])
        self.v["partiya"].set("")
        if self.lotlar:
            i = next((i for i, p in enumerate(self.lotlar) if (p["id"] == pid if pid else not p["otgan"])), 0)
            self.w["partiya"].current(i)
        self._lot_tanla()

    def _lot_tanla(self):
        p = self._partiya()
        if not p:
            if self.tid:
                return self.holat.config(fg="#b35900", text="Bu tovarning qoldig'i yo'q. Avval kirim qiling.")
            return self.holat.config(fg="#777", text="Qutidagi shtrix-kodni skaner qiling yoki tovarni tanlang.")
        if p["otgan"]:
            self.v["tur"].set(CHIQIM_NOMI["muddat"])
            self.v["miqdor"].set(son(p["qoldiq"]))
            return self.holat.config(fg="#c00000", text="Bu lotning muddati o'tgan: ishlatilmaydi, "
                                     "faqat hisobdan chiqariladi.")
        if self.v["tur"].get() == CHIQIM_NOMI["muddat"]:    # o'tgan lotdan yaroqlisiga o'tildi
            self.v["tur"].set("")
            self.v["miqdor"].set("")
        self.holat.config(fg="#1a5e20", text=f"Omborda bor: {son(p['qoldiq'])} {p['birlik']}. "
                          "Qutidagi lot boshqa bo'lsa, ro'yxatdan to'g'risini tanlang.")

    def _skaner(self, _e=None):
        kod = o._kod_toza(self.v["kod"].get())
        if not kod:
            self.w["tovar"].focus_set()
            return "break"

        def bitdi(t, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato(xato_matni(xato))
            if o._kod_toza(self.v["kod"].get()) != kod:
                return                      # javob kelguncha boshqa quti skaner qilingan
            self._tanla(t["id"] if t else None)
            if not t:
                self.w["kod"].select_range(0, "end")
                return self.xato(f"Bu kod omborda yo'q: {kod}. Avval kirim qiling.", "kod")
            self.xato_l.config(text="")
            self.w["miqdor" if self.v["tur"].get() else "tur"].focus_set()
        self.ega.oqi(lambda cur: o.kod_top(cur, kod), bitdi)
        return "break"

    def _ochildi(self):
        p = self._partiya()
        if not p:
            return self.xato("Avval qutini skaner qiling yoki tovarni tanlang", "kod")
        self.ega._ochildi(p, self.win, lambda: self._keyingi_quti(f"Ochildi deb yozildi: {p['nomi']}"))

    def _keyingi_quti(self, matn):
        """Saqlangach: bitta partiya rejimida yopiladi, skaner rejimida keyingi quti kutiladi."""
        if not self.win.winfo_exists():
            return
        if self.bitta:
            return self.win.destroy()
        self.saqla_b.config(state="normal")
        for k in ("kod", "miqdor", "sabab"):    # sabab turi va ism qoladi
            self.v[k].set("")
        self._tanla(None)
        self.xato_l.config(text=f"✅ {matn}. Keyingi qutini skaner qiling.", fg="#1a7a1a")
        self.w["kod"].focus_set()

    def _saqla(self):
        p = self._partiya()
        if not p:
            return self.xato("Qutini skaner qiling yoki tovar va lotni tanlang", "kod")
        tur = next((k for k, n in CHIQIM_NOMI.items() if n == self.v["tur"].get()), None)
        if not tur:
            return self.xato("Chiqim sababini tanlang", "tur")
        miqdor, izoh, kim = self.v["miqdor"].get(), self.v["sabab"].get(), self.ega.kim
        try:
            n = o.miqdor_oqi(miqdor)
        except ValueError as e:
            return self.xato(str(e), "miqdor")
        if self.ega.parol:
            kim = self.v["kim"].get().strip()
            if not kim:
                return self.xato("Kim chiqim qilayotganini tanlang", "kim")
            ChiqimOyna.oxirgi_kim = kim

        def bitdi(_):
            _toast("Chiqim yozildi", self.ega.win)
            self._keyingi_quti(f"Chiqim yozildi: {p['nomi']}, {son(n)} {p['birlik']}")
            self.ega.ol()
        self.yoz(lambda cur: o.chiqim(cur, tur, miqdor, partiya_id=p["id"], sabab=izoh, kim=kim), bitdi)


class SanashOyna(_Dialog):
    def __init__(self, ega, p):
        super().__init__(ega, "🔢 Sanash (inventarizatsiya)", 600, 300)
        self.p = p
        ttk.Label(self.f, text=f"{p['nomi']}   lot {p['lot'] or '—'}", font=("Arial", 11, "bold")).grid(
            row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(self.f, text=f"Dastur hisobida: {son(p['qoldiq'])} {p['birlik']}").grid(
            row=1, column=0, columnspan=3, sticky="w", pady=6)
        self._q = 2
        self.maydon("haqiqiy", "Haqiqatda nechta *", "", p["birlik"])
        self.maydon("sabab", "Farq sababi", "")
        self.w["haqiqiy"].focus_set()

    def _saqla(self):
        haqiqiy, sabab = self.v["haqiqiy"].get(), self.v["sabab"].get()

        def bitdi(farq):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast("Farq yo'q, hisob to'g'ri" if not farq else
                   f"Farq yozildi: {'+' if farq > 0 else ''}{son(farq)} {self.p['birlik']}", self.ega.win)
            self.ega.ol()
        self.yoz(lambda cur: o.inventar(cur, self.p["id"], haqiqiy, sabab=sabab, kim=self.ega.kim), bitdi)


# ─────────────────────────── asosiy oyna ───────────────────────────
class Oyna:
    def __init__(self, win, db, kim="", admin=False, parol=None):
        self.win, self.db, self.kim, self.admin, self.parol = win, db, kim, admin, parol
        self.kalit = (kim, admin)
        self.kiritadi = admin or bool(parol)
        self._ruxsat_vaqti = None           # admin paroli oxirgi marta ishlatilgan payt
        self.tovarlar, self.partiyalar, self.harakatlar, self.xodimlar = [], [], [], []
        self._partiya_tovari = None
        win.title("📦 Ombor")
        _joyla(win, 1180, 700)
        win.minsize(860, 480)
        self.fon = _Fon(win)
        self._yuqori_yasa()
        self.past = tk.Label(win, text="", anchor="w", font=("Arial", 10))
        self.past.pack(side="bottom", fill="x", padx=10, pady=(0, 6))
        nb = self.nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=10, pady=6)
        self._qoldiq_yasa()
        self._partiya_yasa()
        self._tarix_yasa()
        win.bind("<F5>", lambda _e: self.ol())
        win.bind("<Escape>", lambda _e: win.destroy())
        self.ol()

    # ── yasash ──
    def _yuqori_yasa(self):
        f = ttk.Frame(self.win)
        f.pack(side="top", fill="x", padx=10, pady=(8, 0))
        if self.kiritadi:
            tk.Button(f, text="📤 Chiqim (skaner)", command=lambda: ChiqimOyna(self), bg="#e65100", fg="white",
                      font=("Arial", 11, "bold"), padx=14, pady=3).pack(side="left", padx=(0, 8))
            tk.Button(f, text="📥 Kirim (skaner)", command=lambda: self.ruxsat(lambda: KirimOyna(self)),
                      bg="#1565c0", fg="white", font=("Arial", 11, "bold"), padx=14, pady=3).pack(side="left")
            ttk.Button(f, text="➕ Yangi tovar", command=lambda: self.ruxsat(lambda: TovarOyna(self))).pack(
                side="left", padx=8)
        ttk.Button(f, text="🔄 Yangilash (F5)", command=self.ol).pack(side="right")
        ttk.Label(f, text="🔍").pack(side="left", padx=(8, 2))
        self.izla = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.izla, width=30, font=("Arial", 11))
        e.pack(side="left")
        self.izla.trace_add("write", lambda *_: self._chiz())
        self.xulosa_l = tk.Label(self.win, text="", anchor="w", font=("Arial", 10, "bold"), fg="#1f4e79")
        self.xulosa_l.pack(side="top", fill="x", padx=10, pady=(8, 0))

    def _jadval(self, ota, ustunlar, cho_zil):
        fr = ttk.Frame(ota)
        fr.pack(fill="both", expand=True)
        tv = ttk.Treeview(fr, columns=[u for u, _, _ in ustunlar], show="headings", selectmode="browse")
        for u, nom, en in ustunlar:
            ong = u in ("qoldiq", "miqdor", "narx", "qiymat", "min")
            tv.heading(u, text=nom, anchor="e" if ong else "w")
            tv.column(u, width=en, anchor="e" if ong else "w", stretch=(u == cho_zil))
        for nom, r in RANG.items():
            tv.tag_configure(nom, background=r)
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        tv.pack(side="left", fill="both", expand=True)
        return tv

    def _qoldiq_yasa(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="📦 Qoldiq")
        t = ttk.Frame(f)
        t.pack(side="bottom", fill="x", pady=5)
        ttk.Button(t, text="Partiyalari", command=self._partiyalariga).pack(side="left")
        if self.kiritadi:
            ttk.Button(t, text="📥 Shu tovarga kirim", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: KirimOyna(self, x["id"])))).pack(side="left", padx=6)
            ttk.Button(t, text="✏ Tahrirlash", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: self._tahrir(x)))).pack(side="left")
        self.faqat = tk.BooleanVar(value=False)
        ttk.Checkbutton(t, text="Faqat e'tibor kerak bo'lganlari", variable=self.faqat,
                        command=self._chiz).pack(side="right")
        self.q_tv = self._jadval(f, (("nomi", "Tovar", 300), ("turi", "Turi", 100), ("qoldiq", "Qoldiq", 90),
                                     ("birlik", "Birlik", 60), ("min", "Minimal", 80), ("muddat", "Eng yaqin muddat", 125),
                                     ("qiymat", "Qiymati, so'm", 120), ("holat", "Holat", 260)), "nomi")
        self.q_tv.bind("<Double-1>", lambda _e: self._partiyalariga())

    def _partiya_yasa(self):
        f = self.p_sahifa = ttk.Frame(self.nb)
        self.nb.add(f, text="🏷 Partiyalar (lot)")
        y = ttk.Frame(f)
        y.pack(side="top", fill="x", pady=4)
        self.p_lbl = ttk.Label(y, text="Hamma tovar", font=("Arial", 10, "bold"))
        self.p_lbl.pack(side="left")
        self.p_hammasi = ttk.Button(y, text="Hammasini ko'rsatish", command=lambda: self._partiya_filtr(None))
        self.tugagan = tk.BooleanVar(value=False)
        ttk.Checkbutton(y, text="Tugaganlari ham", variable=self.tugagan, command=self._chiz).pack(side="right")
        if self.kiritadi:
            t = ttk.Frame(f)
            t.pack(side="bottom", fill="x", pady=5)
            ttk.Button(t, text="🔓 Bugun ochildi",
                       command=lambda: self._partiya_bilan(self._ochildi)).pack(side="left")
            ttk.Button(t, text="📤 Shu lotdan chiqim", command=lambda: self._partiya_bilan(
                lambda p: ChiqimOyna(self, p))).pack(side="left", padx=6)
            ttk.Button(t, text="🔢 Sanash", command=lambda: self._partiya_bilan(
                lambda p: self.ruxsat(lambda: SanashOyna(self, p)))).pack(side="left")
        self.p_tv = self._jadval(f, (("nomi", "Tovar", 250), ("lot", "Lot", 100), ("srok", "Muddati", 85),
                                     ("ochilgan", "Ochilgan", 85), ("qoldiq", "Qoldiq", 80), ("birlik", "Birlik", 55),
                                     ("kelgan", "Kelgan", 85), ("narx", "1 tasi, so'm", 95),
                                     ("yetk", "Yetkazuvchi", 140), ("holat", "Holat", 130)), "nomi")

    def _tarix_yasa(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="🕘 Harakatlar")
        ttk.Label(f, text="Oxirgi 500 ta yozuv", foreground="#777").pack(side="bottom", anchor="w", pady=3)
        self.h_tv = self._jadval(f, (("vaqt", "Vaqt", 125), ("tur", "Harakat", 125), ("nomi", "Tovar", 260),
                                     ("lot", "Lot", 100), ("miqdor", "Miqdor", 80), ("birlik", "Birlik", 55),
                                     ("order", "Buyurtma", 80), ("kim", "Kim", 120), ("sabab", "Izoh", 200)), "nomi")

    # ── ruxsat ──
    def ruxsat(self, fn):
        """Admin ishi: Registratsiyada login bo'yicha, Natijada parol bilan."""
        if self.admin:
            return fn()
        if self._ruxsat_vaqti is not None and time.monotonic() - self._ruxsat_vaqti < RUXSAT_SEK:
            self._ruxsat_vaqti = time.monotonic()
            return fn()
        ParolOyna(self, fn)

    def ruxsat_och(self, login):
        self.kim, self._ruxsat_vaqti = login, time.monotonic()

    # ── baza ──
    def _fonda(self, fn, tayyor, yozish):
        def ish():
            conn = self.db()
            if conn is None:
                raise RuntimeError("bazaga ulanib bo'lmadi")
            try:
                if fn is malumot_ol:
                    return malumot_ol(conn)
                if yozish:
                    o.tranzaksiya(conn)
                cur = conn.cursor()
                try:
                    j = fn(cur)
                    if yozish:
                        conn.commit()
                    return j
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    cur.close()
            finally:
                conn.close()
        self.fon.ish(ish, tayyor)

    def oqi(self, fn, tayyor):
        self._fonda(fn, tayyor, False)

    def yoz(self, fn, tayyor):
        self._fonda(fn, tayyor, True)

    def ol(self, keyin=None):
        def bitdi(j, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                m = xato_matni(xato).replace("Saqlanmadi: ", "")
                return self.past.config(text="❌ " + m, fg="#c00000")
            self.tovarlar, self.partiyalar, self.harakatlar = j["tovarlar"], j["partiyalar"], j["harakatlar"]
            self.xodimlar = j["xodimlar"]
            b = j["boshlanish"]
            self.past.config(fg="#555", text=f"Avtomatik chiqim {b:%d.%m.%Y %H:%M} dan yoqilgan" if b else
                             "Avtomatik chiqim hali yoqilmagan: bemor tahlillari ombordan yechilmaydi")
            self._chiz()
            if callable(keyin):
                keyin()
        self._fonda(malumot_ol, bitdi, False)

    def yetkazuvchilar(self):
        return sorted({p["yetkazuvchi"] for p in self.partiyalar if p["yetkazuvchi"]})

    # ── chizish ──
    def _toldir(self, tv, qatorlar):
        tanlangan, joy = tv.selection(), tv.yview()[0]
        tv.delete(*tv.get_children())
        for iid, qiymat, rang in qatorlar:
            tv.insert("", "end", iid=str(iid), values=qiymat, tags=(rang,) if rang else ())
        for x in tanlangan:
            if tv.exists(x):
                tv.selection_set(x)
        tv.yview_moveto(joy)

    def _chiz(self):
        s = self.izla.get().strip().lower()
        mos = lambda *m: not s or any(s in str(x or "").lower() for x in m)
        q = []
        for t in self.tovarlar:
            holat, rang = tovar_holati(t)
            if mos(t["nomi"], t["ishlab_chiqaruvchi"]) and (rang or not self.faqat.get()):
                q.append((t["id"], (t["nomi"], TUR_NOMI.get(t["turi"], t["turi"]), son(t["qoldiq"]), t["birlik"],
                                    son(t["min_qoldiq"]), sana(t["eng_yaqin"]), son(round(t["qiymat"])), holat), rang))
        self._toldir(self.q_tv, q)
        q = []
        for p in self.partiyalar:
            if (self._partiya_tovari and p["tovar_id"] != self._partiya_tovari) or not mos(
                    p["nomi"], p["lot"], p["yetkazuvchi"], p["faktura"]):
                continue
            if p["qoldiq"] <= 0 and not self.tugagan.get():
                continue
            holat, rang = partiya_holati(p)
            q.append((p["id"], (p["nomi"], p["lot"] or "", sana(p["srok"]), sana(p["ochilgan_sana"]), son(p["qoldiq"]),
                                p["birlik"], sana(p["kelgan_sana"]), son(p["birlik_narx"]), p["yetkazuvchi"] or "",
                                holat), rang))
        self._toldir(self.p_tv, q)
        self._toldir(self.h_tv, [(h["id"], (
            vaqt(h["sana"]), HARAKAT_NOMI.get(h["tur"], h["tur"]), h["nomi"],
            h["lot"] or ("" if h["partiya_id"] else "partiyasiz"),
            ("+" if o._d(h["miqdor"]) > 0 else "") + son(h["miqdor"]), h["birlik"], h["order_id"] or "",
            h["kim"] or "", h["sabab"] or ""), "" if h["partiya_id"] else "sariq")
            for h in self.harakatlar if mos(h["nomi"], h["lot"], h["order_id"], h["kim"])])
        self.xulosa_l.config(text=xulosa(self.tovarlar) if self.tovarlar else
                             "Ombor bo'sh." + (" «📥 Kirim» ni bosib, birinchi qutini skaner qiling."
                                               if self.kiritadi else ""))

    # ── amallar ──
    def _bilan(self, tv, royxat, fn, nima):
        s = tv.selection()
        x = next((r for r in royxat if s and str(r["id"]) == s[0]), None)
        if x is None:
            return self.past.config(text=f"Avval ro'yxatdan {nima} tanlang", fg="#b35900")
        fn(x)

    def _tovar_bilan(self, fn):
        self._bilan(self.q_tv, self.tovarlar, fn, "tovarni")

    def _partiya_bilan(self, fn):
        self._bilan(self.p_tv, self.partiyalar, fn, "partiyani")

    def _tahrir(self, t):
        self.oqi(lambda cur: o.tovar_kodlari(cur, t["id"]),
                 lambda kodlar, xato: TovarOyna(self, t, kodlar=kodlar or ()))

    def _partiyalariga(self):
        self._tovar_bilan(lambda t: (self._partiya_filtr(t), self.nb.select(self.p_sahifa)))

    def _partiya_filtr(self, t):
        self._partiya_tovari = t["id"] if t else None
        self.p_lbl.config(text=t["nomi"] if t else "Hamma tovar")
        if t:
            self.p_hammasi.pack(side="left", padx=10)
        else:
            self.p_hammasi.pack_forget()
        self._chiz()

    def _ochildi(self, p, ota=None, keyin=None):
        ota = ota or self.win
        if p["ochilgan_sana"] and not messagebox.askyesno(
                "Ochilgan sana", f"Bu partiya {sana(p['ochilgan_sana'])} da ochilgan deb yozilgan.\n\n"
                "Bugungi sanaga o'zgartirilsinmi?", parent=ota):
            return

        def bitdi(_j, xato):
            if xato:
                return messagebox.showerror("Ombor", xato_matni(xato),
                                            parent=ota if ota.winfo_exists() else self.win)
            _toast(f"Ochildi: {p['nomi']}", self.win)
            if keyin:
                keyin()
            self.ol()
        self.yoz(lambda cur: o.ochildi(cur, p["id"]), bitdi)


_ochiq = [None]


def och(ota, db, kim="", admin=False, parol=None):
    """Bitta oyna; ikkinchi bosishda oldinga chiqadi. Foydalanuvchi almashgan bo'lsa qayta ochiladi."""
    w = _ochiq[0]
    if w is not None and w.win.winfo_exists():
        if w.kalit == (kim, admin):
            w.win.deiconify()
            w.win.lift()
            w.win.focus_force()
            w.ol()
            return w
        w.win.destroy()
    _ochiq[0] = Oyna(tk.Toplevel(ota), db, kim, admin, parol)
    return _ochiq[0]

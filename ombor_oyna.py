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
import os
import queue
import threading
import time
import tkinter as tk
import uuid
from tkinter import filedialog, messagebox, ttk

import ombor_faktura as fk
import ombor_yadro as o

TUR_NOMI = {"reagent": "Reagent", "kontrol": "Kontrol", "kalibrator": "Kalibrator",
            "test": "Donalik test", "rasxodniy": "Rasxodniy"}
TUR_KALIT = {v: k for k, v in TUR_NOMI.items()}
HARAKAT_NOMI = {"kirim": "Kirim", "bemor": "Bemor tahlili", "qaytarish": "Qaytarildi", "qc": "Sifat nazorati",
                "kalibrovka": "Kalibrovka", "qayta": "Qayta tekshiruv", "brak": "Brak", "muddat": "Muddati o'tdi",
                "rasxod": "Rasxodniy sarfi", "inventar": "Inventarizatsiya"}
# Rasxodniy donalab chiqim qilinmaydi (egasi, 25.12.2026): faqat qolgani sanaladi, sarfni dastur hisoblaydi.
CHIQIM_NOMI = {k: HARAKAT_NOMI[k] for k in ("qc", "kalibrovka", "qayta", "brak", "muddat")}
SANASH_KUN = 30           # rasxodniy shuncha kun sanalmasa eslatadi
YAQIN_KUN = 30
TUGASH_KUN = 14           # prognoz shuncha kundan kam bo'lsa ro'yxatda ogohlantiradi
RUXSAT_SEK = 15 * 60      # admin paroli shuncha vaqt ishlatilmasa qayta so'raladi
SROKGACHA, OCHILGACH = "Yaroqlilik muddatigacha", "Ochilgach … kun"
RANG = {"qizil": "#ffd6d6", "sariq": "#fff3c4", "kulrang": "#ececec", "yashil": "#dcf2dc"}
NARX_FARQI = 1.5          # fakturadagi narx oldingisidan shuncha barobar farq qilsa — ogohlantiradi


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


def tugash_kuni(t, bugun=None):
    return (t["tugash"] - (bugun or datetime.date.today())).days if t.get("tugash") else None


def tugash_matni(t):
    """Prognoz ustuni: «≈ 12.01.2027 (84 test)» — qavsda hozir taxminan qolgani, hisobdagidan farq qilsa."""
    if not t.get("tugash"):
        if t["turi"] not in ("reagent", "test") or t["kirimsiz"] or t["tugagan"] or t["ulangan"] or t["tahlilga"]:
            return ""
        return "sarfi noma'lum, qolganini sanang"
    farqli = round(t["taxminiy"]) != round(t["qoldiq"])
    return f"≈ {sana(t['tugash'])}" + (f" ({son(round(t['taxminiy']))} {t['birlik']})" if farqli else "")


def ogohlar(tovarlar):
    """Tugagan, kam qolgan yoki TUGASH_KUN ichida tugaydigan reagent va testlar (rasxodniysiz)."""
    return [t for t in tovarlar if not rasxodniymi(t) and not t["kirimsiz"] and (
        t["tugagan"] or t["kam"] or (tugash_kuni(t) is not None and tugash_kuni(t) <= TUGASH_KUN))]


def belgi_kuzat(root, db, tugma, matn, har=3600):
    """Natija oynasidagi «📦 Ombor» tugmasiga tugayotgan reagentlar sonini yozadi: «📦 Ombor ⚠3».
    Bazani ish oqimi o'qiydi, tugmaga faqat asosiy oqim tegadi. Ombor yuritilmasa tugma o'zgarmaydi."""
    natija = {}

    def ish():
        try:
            conn = db()
            try:
                cur = conn.cursor()
                natija["n"] = len(ogohlar(o.tovarlar(cur)))
                cur.close()
            finally:
                conn.close()
        except Exception as e:
            natija["n"] = None
            print(f"[DEBUG] ombor belgisi: {e}")

    def boshla():
        natija.clear()
        threading.Thread(target=ish, daemon=True).start()
        root.after(1000, kut)

    def kut():
        if "n" not in natija:
            return root.after(1000, kut)
        try:
            if natija["n"] is not None:
                tugma.config(text=f"{matn} ⚠{natija['n']}" if natija["n"] else matn)
        except tk.TclError:
            return                          # tugma yopilgan
        root.after(har * 1000, boshla)
    root.after(8000, boshla)


def rasxodniymi(t):
    return t["turi"] == "rasxodniy"


def qutilab(n, t):
    """«250 dona (2,5 quti)» — rasxodniyda qutilab tushunarli."""
    q = o._d(t["qadoqda"])
    return f"{son(round(n))} {t['birlik']}" + (f"  ({son(round(n / q, 1))} quti)" if q > 1 and n > 0 else "")


def sarf_matni(sarf):
    return " + ".join(f"{t['nomi'].split(' — ')[0]}: {son(n)} {t['birlik']}" for t, n in sarf)


ASOS_NOMI = dict(o.SARF_ASOSLARI)
ASOS_KALIT = {v: k for k, v in o.SARF_ASOSLARI}


def rasx_sarfi(t):
    """Rasxodniy sarfi: «1 bemorga ≈ 1,05 dona» yoki bemorga bog'lanmagan bo'lsa «kuniga ≈ 40 dona»."""
    if t["bemorga"] is not None:
        return f"1 bemorga ≈ {son(round(t['bemorga'], 2))} {t['birlik']}"
    return f"kuniga ≈ {son(round(t['kunlik'], 1))} {t['birlik']}" if t["kunlik"] else ""


def tahlil_sarfi(t):
    """Tahlilga ulanmagan reagentda sanashdan topilgan sarf: «1 tahlilga ≈ 0,32 ml»."""
    return f"1 tahlilga ≈ {son(round(t['tahlilga'], 3))} {t['birlik']}" if t["tahlilga"] else ""


def tovar_holati(t):
    """(matn, rang) — ro'yxatdagi holat ustuni."""
    if t["kirimsiz"]:
        return "Hali sanalmagan" if t["turi"] == "rasxodniy" else "Hali kirim qilinmagan", "kulrang"
    if t["tugagan"]:
        return ("Tugagan" + (" (muddati o'tgani bor)" if t["otgan_qoldiq"] > 0 else ""), "qizil")
    m = []
    if t["kam"]:
        m.append("Kam qoldi")
    if t["muddat_yaqin"]:
        m.append("Muddati yaqin")
    if t["otgan_qoldiq"] > 0:
        m.append("Muddati o'tgani bor")
    kun = tugash_kuni(t)
    if kun is not None and kun <= TUGASH_KUN:
        m.append(f"≈ {kun} kunda tugaydi" if kun > 0 else "Taxminan tugagan, sanab chiqing")
    if t.get("sarf_oshdi"):
        m.append(f"1 bemorga sarf {t['sarf_oshdi']}% oshdi")
    if (t.get("sanalmagan_kun") or 0) >= SANASH_KUN:
        m.append(f"{t['sanalmagan_kun']} kun sanalmagan")
    if t["partiyasiz"] > 0:
        m.append(f"Partiyasiz sarf: {son(t['partiyasiz'])}")
    return (" · ".join(m) or "Yetarli", "sariq" if m else "yashil" if t["eng_yaqin"] else "")


def partiya_holati(p, bugun=None, reja=None):
    """(matn, rang). Rang muddatdan (egasi, 28.12.2026): o'tgan — qizil, YAQIN_KUN ichida — sariq, uzoq — yashil.
    reja — `lot_rejasi` dagi shu lot: qaysi lotdan boshlash kerakligi shu yerda ko'rinadi."""
    bugun, reja = bugun or datetime.date.today(), reja or {}
    if p["qoldiq"] <= 0:
        return ("Tugagan" + (f" ({sana(p['oxirgi'])})" if p.get("oxirgi") else "")), "kulrang"
    if p["otgan"]:
        return "Muddati o'tgan, ishlatilmaydi", "qizil"
    matn, rang = "Yaroqli", ""
    if p["yaroqli_gacha"]:
        kun = (p["yaroqli_gacha"] - bugun).days
        rang = "sariq" if kun <= YAQIN_KUN else "yashil"
        matn = "Bugun oxirgi kun" if kun == 0 else f"{kun} kun qoldi" if kun < 60 else f"{kun // 30} oy qoldi"
    return ("▶ AVVAL SHU · " if reja.get("avval") else "") + matn + (
        " · ⚠ muddatigacha tugamaydi" if reja.get("ortadi") else ""), rang


def lot_xulosa(t, ps):
    """Bitta tovar bo'yicha hammasi bir joyda: qancha qoldi, necha marta kelgan, nechta LOT bor va tugagan,
    qaysi biridan boshlash kerak, qachongacha yetadi. ps — shu tovarning hamma partiyasi (tugagani ham)."""
    if not ps:
        return f"{t['nomi']}: ro'yxatda bor, hali kirim qilinmagan. «📥 Kirim» ni bosib, qutini skaner qiling."
    nechta = lambda r: len({(p["lot"] or f"#{p['id']}").upper() for p in r})
    bor, otgan = [p for p in ps if p["qoldiq"] > 0 and not p["otgan"]], [p for p in ps if p["qoldiq"] > 0 and p["otgan"]]
    qutida = o._d(t["qadoqda"])
    m = [f"{t['nomi']}: qoldi {son(t['qoldiq'])} {t['birlik']}" + (
        f" ({son(round(t['qoldiq'] / qutida, 1))} quti)" if qutida > 1 and t["qoldiq"] > 0 else "")]
    n = nechta(ps) - nechta(bor + otgan)
    m.append(f"{len(ps)} marta kelgan, {nechta(ps)} xil LOT: {nechta(bor)} tasi bor"
             + (f", {n} tasi tugagan" if n else "") + (f", {nechta(otgan)} tasining muddati o'tgan" if otgan else ""))
    if bor and not rasxodniymi(t):
        m.append(f"▶ Avval LOT {bor[0]['lot'] or '—'}" + (
            f" ({sana(bor[0]['yaroqli_gacha'])} gacha)" if bor[0]["yaroqli_gacha"] else ""))
    if t.get("tugash"):
        m.append(f"Taxminan {sana(t['tugash'])} gacha yetadi")
    elif t["qoldiq"] > 0:
        m.append("Qachongacha yetishi sarf ma'lum bo'lgach chiqadi")
    return ".  ".join(m) + "."


def xulosa(tovarlar):
    n = lambda k: sum(1 for t in tovarlar if t[k])
    qiymat = sum((t["qiymat"] for t in tovarlar), o.NOL)
    rasx = sum(1 for t in tovarlar if rasxodniymi(t))
    return (f"Reagent va test: {len(tovarlar) - rasx} ta    Rasxodniy: {rasx} ta    Tugagan: {n('tugagan')}    Kam qoldi: {n('kam')}    "
            f"Muddati yaqin: {n('muddat_yaqin')}    Ombordagi qiymat: {son(round(qiymat))} so'm")


def partiya_matni(p):
    m = f"lot {p['lot'] or '—'} · qoldiq {son(p['qoldiq'])} {p['birlik']}"
    if p["yaroqli_gacha"]:
        m += f" · {sana(p['yaroqli_gacha'])} gacha"
    return m + (" · MUDDATI O'TGAN" if p["otgan"] else "")


def kod_matni(a):
    """Kod ichidan o'qilgan lot va muddat; yorliq bilan solishtirish so'raladi (zavod xatosi uchraydi)."""
    if not a or not (a["lot"] or a["srok"]):
        return ""
    m = ", ".join(x for x in (a["lot"] and f"lot {a['lot']}", a["srok"] and f"muddat {sana(a['srok'])}") if x)
    return f"Koddan o'qildi: {m}. Yorliq bilan solishtiring."


def izlab_top(tovarlar, s):
    """Nomida `s` dagi hamma so'z bor tovarlar."""
    q = s.lower().split()
    return [t for t in tovarlar if all(x in t["nomi"].lower() for x in q)]


def xodimlar(cur):
    """Faol xodimlar ismi — Natijada chiqimni kim qilganini tanlash uchun."""
    try:
        return [str(r["fish"]) for r in o._q(cur, "SELECT fish FROM xodimlar WHERE holat='faol' ORDER BY fish")
                if r["fish"]]
    except Exception:
        return []                           # jadval yo'q — ism qo'lda yoziladi


def bolak_holati(b, t, narx_avval=None, narx=None, faqat_narx=False, bugun=None):
    """Faktura qatori (bo'lagi) holati: (matn, rang, tayyormi). t — tanlangan tovar yoki None."""
    if b["emas"]:
        return ("Omborga emas", "kulrang", True) if b["tasdiq"] else ("Omborga emasmi? To'g'ri bo'lsa ✔ bosing", "sariq", False)
    if not t:
        return "Tovarini tanlang", "qizil", False
    if not b["koeff"]:
        return "1 birlikda nechta ekanini yozing", "qizil", False
    ogoh = ""
    if narx and narx_avval:
        k = float(narx) / float(narx_avval)
        if k >= NARX_FARQI or k <= 1 / NARX_FARQI:
            ogoh = f"⚠ Narx oldin {son(round(narx_avval))} so'm edi. "
    if not b["tasdiq"]:
        return ogoh + "Tekshirib, ✔ bosing", "sariq", False
    if not faqat_narx:
        try:
            srok = o.srok_oqi(b["srok"])
        except ValueError:
            return "Muddati noto'g'ri yozilgan", "qizil", False
        if srok and srok < (bugun or datetime.date.today()):
            return "Muddati o'tgan, tekshiring", "qizil", False
        if not srok and t["turi"] != "rasxodniy":
            return ogoh + "Qutini skaner qiling (lot, muddat)", "sariq", False
    return ogoh + "Tayyor", "yashil", True


def malumot_ol(conn):
    o.ustun_tayyorla(conn)
    # Oyna ochiq turganda sarf darhol ko'rinsin. Yoqilmagan bo'lsa hech narsa qilmaydi.
    hisob = o.tenglashtir(conn)
    cur = conn.cursor()
    try:
        try:
            tahlillar = o.tahlillar(cur)
        except Exception:
            tahlillar = []
        try:
            narxlar = fk.oxirgi_narxlar(cur)
        except Exception:
            narxlar = {}                    # faktura jadvallari hali yaratilmagan
        tovarlar = o.tovarlar(cur, yaqin_kun=YAQIN_KUN)
        for t in tovarlar:
            t["faktura_narx"] = narxlar.get(int(t["id"]))
            t["narx"] = t["narx"] if t["narx"] is not None else t["faktura_narx"]
        return {"tahlillar": tahlillar, "retseptlar": o.retseptlar(cur), "hisob_xato": len(hisob["xatolar"]),
                "xodimlar": xodimlar(cur), "tovarlar": tovarlar, "partiyalar": o.partiyalar(cur, tugagan_ham=True),
                "harakatlar": o.harakatlar(cur), "kodlar": o.kodlar(cur), "boshlanish": o.boshlanish(cur)}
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
        self.v, self.w, self.izoh, self.qism, self._q = {}, {}, {}, {}, 0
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
        lb = ttk.Label(self.f, text=nom, font=("Arial", 10))
        lb.grid(row=self._q, column=0, sticky="w", pady=4)
        if royxat is None:
            e = ttk.Entry(self.f, textvariable=v, font=("Arial", 11))
        else:
            e = ttk.Combobox(self.f, textvariable=v, values=royxat, font=("Arial", 11),
                             state="readonly" if faqat_tanlash else "normal")
        e.grid(row=self._q, column=1, sticky="we", padx=8, pady=4)
        iz = self.izoh[kalit] = ttk.Label(self.f, text=izoh, foreground="#777", font=("Arial", 9))
        iz.grid(row=self._q, column=2, sticky="w")
        e.bind("<Return>", self._keyingi)
        self.w[kalit] = e
        self.qism[kalit] = (lb, e, iz)
        self._q += 1
        return e

    def korsat(self, kalitlar, ha):
        """Shu turga kerak bo'lmagan maydonlarni yashiradi (qiymati saqlanadi)."""
        for k in kalitlar:
            for x in self.qism.get(k, ()):
                x.grid() if ha else x.grid_remove()

    def tovar_royxati(self):
        return self.ega.tovarlar

    def tovar_maydoni(self, tanla):
        """Tovar nomi: yozilsa ro'yxat qisqaradi, Enter yagona mosini tanlaydi. tanla(id | None, matn_qolsin)."""
        c = self.maydon("tovar", "Tovar *", "", "nomini yozib qidiring", royxat=[], faqat_tanlash=False)

        def mos():
            return izlab_top(self.tovar_royxati(), self.v["tovar"].get())

        def yozildi(e):
            if e.keysym in ("Return", "Tab", "Up", "Down", "Escape"):
                return
            c.config(values=[t["nomi"] for t in mos()])
            nom = self.v["tovar"].get()
            hozir = next((t for t in self.ega.tovarlar if t["id"] == self.tid), None)
            if hozir and hozir["nomi"] != nom:
                tanla(None, True)               # nom o'zgardi: eski tovar tanlangan bo'lib qolmasin

        def enter(e):
            r = mos()
            aniq = [t for t in r if t["nomi"].lower() == self.v["tovar"].get().strip().lower()] or r
            if self.v["tovar"].get().strip() and len(aniq) == 1:
                tanla(aniq[0]["id"], False)
                return self._keyingi(e)
            c.config(values=[t["nomi"] for t in r])
            if r:
                c.event_generate("<Down>")
            return "break"

        c.config(postcommand=lambda: c.config(values=[t["nomi"] for t in (
            self.tovar_royxati() if self.tid else mos())]))
        c.bind("<KeyRelease>", yozildi)
        c.bind("<Return>", enter)
        c.bind("<<ComboboxSelected>>", lambda _e: tanla(next(
            (t["id"] for t in self.ega.tovarlar if t["nomi"] == self.v["tovar"].get()), None), False))

    def boglanadigan_kod(self):
        """Notanish kod — faqat u hali maydonda turgan bo'lsa (o'chirilgan kod bog'lanmasin)."""
        k = self.yangi_kod
        return k if k and o._kod_toza(self.v["kod"].get()) == o._kod_toza(k) else None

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


class _Ulash:
    """Tahlil ↔ tovar ulash paneli: nomini yozib topish, bitta tahlilga sarf, «Qo'shish»."""

    def __init__(self, ota, sarlavha, nima, nomzodlar, tanlangan, birlik=lambda _i: ""):
        """nomzodlar: [(id, nomi)]; tanlangan: {id: miqdor}; birlik(id) → o'lchov birligi."""
        self.nomzodlar, self.birlik, self.r, self.taklif_id = nomzodlar, birlik, dict(tanlangan), None
        f = self.f = ttk.LabelFrame(ota, text=sarlavha)
        f.columnconfigure(0, weight=1)
        f.rowconfigure(3, weight=1)
        ttk.Label(f, text=f"{nima} (nomini yozib qidiring)", foreground="#555").grid(row=0, column=0, sticky="w", padx=6)
        self.sarf_l = ttk.Label(f, text="1 tahlilga sarf", foreground="#555")
        self.sarf_l.grid(row=0, column=1, sticky="w")
        self.nom, self.sarf = tk.StringVar(), tk.StringVar()
        c = self.c = ttk.Combobox(f, textvariable=self.nom, font=("Arial", 10), width=34,
                                  postcommand=lambda: c.config(values=self._mos()))
        c.grid(row=1, column=0, sticky="we", padx=6)
        c.bind("<KeyRelease>", lambda e: e.keysym not in ("Up", "Down", "Return") and c.config(values=self._mos()))
        c.bind("<Return>", self._enter)
        self.e = ttk.Entry(f, textvariable=self.sarf, width=9, font=("Arial", 10))
        self.e.grid(row=1, column=1)
        self.e.bind("<Return>", lambda _e: self.qosh() and "break" or "break")
        ttk.Button(f, text="➕ Qo'shish", command=self.qosh).grid(row=1, column=2, padx=6)
        self.xato_l = tk.Label(f, text="", fg="#c00000", anchor="w", justify="left", wraplength=400)
        self.xato_l.grid(row=2, column=0, columnspan=3, sticky="we", padx=6)
        tv = self.tv = ttk.Treeview(f, columns=("nomi", "sarf"), show="headings", height=5, selectmode="browse")
        tv.heading("nomi", text=nima, anchor="w")
        tv.heading("sarf", text="1 tahlilga", anchor="e")
        tv.column("nomi", width=280)
        tv.column("sarf", width=90, anchor="e", stretch=False)
        tv.grid(row=3, column=0, columnspan=3, sticky="nsew", padx=6, pady=4)
        ttk.Button(f, text="🗑 Tanlanganni olib tashlash", command=self._ol).grid(row=4, column=0, sticky="w", padx=6,
                                                                               pady=(0, 6))
        self.chiz()

    def _nomi(self, i):
        return next((n for k, n in self.nomzodlar if k == i), f"#{i}")

    def _mos(self):
        q = self.nom.get().lower().split()
        return [n for _, n in self.nomzodlar if all(x in n.lower() for x in q)]

    def _enter(self, _e=None):
        m = self._mos()
        if self.nom.get().strip() and len(m) == 1:
            self.nom.set(m[0])
            self.e.focus_set()
        else:
            self.c.event_generate("<Down>")
        return "break"

    def taklif(self, nomi, sarf=None):
        """Tahlil nomi bo'yicha: sarf ma'lum bo'lsa qo'shadi, aks holda yozib qo'yadi (sarfini odam kiritadi).
        Oldingi taklif olib tashlanadi: tovar nomi almashsa, eskisining tahlili ulanib qolmasin."""
        self.r.pop(self.taklif_id, None)
        self.taklif_id = None
        self.nom.set("")
        self.sarf.set("")
        self.chiz()
        i = next((k for k, n in self.nomzodlar if o._nom_kalit(n) == o._nom_kalit(nomi)), None)
        if i is None or i in self.r:
            return
        self.nom.set(self._nomi(i))
        self.sarf.set(son(sarf) if sarf else "")
        if sarf and self.qosh():
            self.taklif_id = i

    def qosh(self):
        m = self._mos()
        aniq = [n for n in m if o._nom_kalit(n) == o._nom_kalit(self.nom.get())] or m
        if not self.nom.get().strip() or len(aniq) != 1:
            self.xato_l.config(text="Ro'yxatdan bittasini tanlang")
            return False
        try:
            n = o.miqdor_oqi(self.sarf.get() or "?", "Sarf")
        except ValueError:
            self.xato_l.config(text="Bitta tahlilga qancha ketishini yozing (masalan 1 yoki 0,1)")
            self.e.focus_set()
            return False
        self.r[next(k for k, x in self.nomzodlar if x == aniq[0])] = n
        self.nom.set("")
        self.sarf.set("")
        self.xato_l.config(text="")
        self.chiz()
        return True

    def _ol(self):
        for i in self.tv.selection():
            self.r.pop(int(i), None)
        self.chiz()

    def chiz(self):
        self.tv.delete(*self.tv.get_children())
        for i, n in self.r.items():
            self.tv.insert("", "end", iid=str(i), values=(self._nomi(i), f"{son(n)} {self.birlik(i)}".strip()))

    def tayyormi(self, ota):
        """Saqlashdan oldin: yozilib, «Qo'shish» bosilmagan qator jimgina yo'qolmasin."""
        if not self.nom.get().strip():
            return True
        if self.sarf.get().strip():
            return self.qosh()
        return messagebox.askyesno("Sarf yozilmagan", f"«{self.nom.get()}» uchun bitta tahlilga qancha ketishi "
                                   "yozilmagan.\n\nUlamasdan saqlansinmi? Keyin ham ulash mumkin.", parent=ota)


def xato_matni(e):
    if isinstance(e, ValueError):
        return str(e)
    if "1146" in str(e) or "no such table" in str(e) or "tayyor emas" in str(e):
        return "Ombor jadvallari hali yaratilmagan. Dasturni yangilab, qayta oching."
    return "Saqlanmadi: " + str(e)[:200]


class TovarOyna(_Dialog):
    """Tovar pasporti: yangi (t=None) yoki tahrir."""

    def __init__(self, ega, t=None, kod=None, tayyor=None, ota=None, kodlar=(), bosh=False, turi=None):
        super().__init__(ega, "Tovar: " + t["nomi"] if t else
                         "➕ Yangi rasxodniy" if turi == "rasxodniy" else "➕ Yangi tovar", 1160, 580, ota)
        self.t, self.tayyor, self.kod = t, tayyor, kod
        t = t or {}
        q = lambda k, d="": son(t[k]) if t.get(k) is not None else d
        self.maydon("kod", "Yangi shtrix-kod" if self.t else "Shtrix-kod", kod, "skaner qiling (ixtiyoriy)")
        self.w["kod"].bind("<Return>", self._skaner)
        nom = self.maydon("nomi", "Nomi *", t.get("nomi", ""), "" if t else "yozing yoki tanlang", royxat=[],
                          faqat_tanlash=False)
        if not t:
            nom.config(postcommand=lambda: nom.config(values=self._nomlar()))
            nom.bind("<KeyRelease>", lambda e: e.keysym not in ("Up", "Down", "Return") and nom.config(
                values=self._nomlar()))
            nom.bind("<<ComboboxSelected>>", lambda _e: self._nom_tanlandi())
        tur = self.maydon("turi", "Turi *", TUR_NOMI.get(t.get("turi") or turi, "Reagent"), royxat=list(TUR_KALIT))
        self.maydon("birlik", "Birlik *", t.get("birlik", "dona" if turi == "rasxodniy" else "test"), "test, dona, ml",
                    royxat=["test", "dona", "ml", "juft", "paket"], faqat_tanlash=False)
        self.maydon("qadoqda", "Bitta qutida nechta *", q("qadoqda"), "masalan 96")
        if not self.t and ota is None:
            self.maydon("hozir", "Hozir nechta quti bor", "", "yarim quti: 0,5. Keyin ham sanash mumkin")
        self.maydon("min_qoldiq", "Minimal qoldiq", q("min_qoldiq", "0"), "shundan kamaysa ogohlantiradi")
        asos = self.maydon("sarf_asosi", "Nimaga ketadi", ASOS_NOMI[o.sarf_asosi(t)],
                           "sarf shu bemorlar soniga qarab hisoblanadi", royxat=list(ASOS_KALIT))
        self.asos_qolda = bool(t.get("sarf_asosi"))
        asos.bind("<<ComboboxSelected>>", lambda _e: self._asos_tanlandi())
        self.v["nomi"].trace_add("write", lambda *_: self._asos_taklif())
        self.maydon("ishlab_chiqaruvchi", "Ishlab chiqaruvchi", t.get("ishlab_chiqaruvchi"))
        self.maydon("saqlash", "Saqlash sharoiti", t.get("saqlash"), "masalan 2–8 °C")
        och = self.maydon("ochilgach", "Ochilgandan keyin", OCHILGACH if t.get("ochilgach_kun") else SROKGACHA,
                          "qutidagi muddatgacha yoki kam", royxat=[SROKGACHA, OCHILGACH])
        self.maydon("ochilgach_kun", "    necha kun yaroqli", t.get("ochilgach_kun"), "kun, masalan 30")
        och.bind("<<ComboboxSelected>>", self._ochilgach_ozgardi)
        self.maydon("kunlik_sarf", "Kunlik taxminiy sarf", q("kunlik_sarf"),
                    "bilmasangiz bo'sh qoldiring: ikki sanashdan o'zi chiqadi")
        if kodlar:
            ttk.Label(self.f, text="Bog'langan kodlar: " + ", ".join(kodlar), foreground="#555",
                      wraplength=580).grid(row=self._q, column=0, columnspan=3, sticky="w", pady=6)
        self._q += 1
        self.eski_ulash = {a: r[t["id"]] for a, r in ega.retseptlar.items() if t["id"] in r} if t else {}
        self.ulash = _Ulash(self.f, "🔗 Qaysi tahlildan avtomatik yechiladi", "Tahlil",
                            [(a["id"], a["nomi"]) for a in ega.tahlillar], self.eski_ulash,
                            lambda _i: self.v["birlik"].get())
        self.ulash.f.grid(row=0, column=3, rowspan=max(12, self._q), sticky="nsew", padx=(14, 0))
        self.f.columnconfigure(3, weight=1)
        self.v["birlik"].trace_add("write", lambda *_: self._birlik())
        self.bosh = tk.BooleanVar(value=bosh)
        self.bosh_c = None
        if not self.t:
            tur.bind("<<ComboboxSelected>>", self._tur_ozgardi)
            if ota is None:
                self.bosh_c = ttk.Checkbutton(self.saqla_b.master, variable=self.bosh, text="Quti bo'sh (tugagan): "
                                              "faqat ro'yxatga olish, kirim so'ralmasin")
        self._birlik()
        self._ochilgach_ozgardi()
        self._rasx = None
        self.v["turi"].trace_add("write", lambda *_: self._korinish())
        self._korinish()
        self._firma()
        self.w["nomi" if self.t or kod else "kod"].focus_set()

    def rasx(self):
        return TUR_KALIT.get(self.v["turi"].get()) == "rasxodniy"

    def _korinish(self):
        """Rasxodniy tahlilga ulanmaydi va ochilgach muddati yuritilmaydi: ortiqcha maydonlar yashirinadi."""
        r = self.rasx()
        if r == self._rasx:
            return
        self._rasx = r
        self.korsat(("ishlab_chiqaruvchi", "saqlash", "ochilgach", "ochilgach_kun"), not r)
        self.korsat(("hozir", "sarf_asosi"), r)
        self._asos_ozgardi()
        if r:
            self.ulash.f.grid_remove()
        else:
            self.ulash.f.grid()
        if self.bosh_c:
            self.bosh_c.pack_forget() if r else self.bosh_c.pack(side="left")
        self.f.columnconfigure(3, weight=0 if r else 1)
        _joyla(self.win, 760 if r else 1160, 420 if r else 580)

    def _asos_ozgardi(self):
        """Kunlik sarf faqat bemorga bog'lanmagan rasxodniyda yoziladi."""
        self.korsat(("kunlik_sarf",), self.rasx() and ASOS_KALIT.get(self.v["sarf_asosi"].get()) == "kun")

    def _asos_tanlandi(self):
        self.asos_qolda = True
        self._asos_ozgardi()

    def _asos_taklif(self):
        """Nomi yozilganda nimaga ketishi o'zi topiladi; qo'lda tanlangani o'zgarmaydi."""
        if not self.asos_qolda:
            self.v["sarf_asosi"].set(ASOS_NOMI[o.sarf_asosi({"nomi": self.v["nomi"].get()})])
            self._asos_ozgardi()

    def _ochilgach_ozgardi(self, _e=None):
        kunli = self.v["ochilgach"].get() == OCHILGACH
        self.w["ochilgach_kun"].config(state="normal" if kunli else "disabled")
        if _e is not None and kunli:
            self.w["ochilgach_kun"].focus_set()

    def _birlik(self):
        self.ulash.sarf_l.config(text=f"1 tahlilga ({self.v['birlik'].get()})")
        self.ulash.chiz()

    def _nomlar(self):
        """Taklif: tanish reagent va rasxodniylar, keyin bazadagi tahlillar. Ombordagi borlari chiqmaydi."""
        bor = {o._nom_kalit(t["nomi"]) for t in self.ega.tovarlar}
        q = self.v["nomi"].get().lower().split()
        r = self.rasx()
        return [n for n in [e["nomi"] for e in o.TANISH if not r or e["turi"] == "rasxodniy"]
                + ([] if r else [a["nomi"] for a in self.ega.tahlillar])
                if o._nom_kalit(n) not in bor and all(x in n.lower() for x in q)]

    def _nom_tanlandi(self):
        nom = self.v["nomi"].get()
        e = next((e for e in o.TANISH if e["nomi"] == nom), None)
        if e:
            self._toldir(e)
        else:
            self.ulash.taklif(nom, 1 if self.v["birlik"].get() in ("test", "dona") else None)

    def _toldir(self, e):
        """Tanish reagent: pasport maydonlari va tahlil o'zi to'ladi, foydalanuvchi tekshirib saqlaydi."""
        self.v["nomi"].set(e["nomi"])
        self.v["turi"].set(TUR_NOMI[e["turi"]])
        self.v["birlik"].set(e["birlik"])
        self.v["qadoqda"].set(son(e["qadoqda"] or e["quti"]))
        self.v["ishlab_chiqaruvchi"].set(e["firma"] or "")
        self.v["saqlash"].set(e["saqlash"] or "")
        self.ulash.taklif(e["tahlil"], e["sarf"])

    def _firma(self):
        e = None if self.t or self.v["nomi"].get().strip() else o.tanish_top(self.v["kod"].get())
        if e:
            return self._toldir(e)
        a = o.kod_ajrat(self.v["kod"].get())
        if a and a["firma"] and not self.v["ishlab_chiqaruvchi"].get().strip():
            self.v["ishlab_chiqaruvchi"].set(a["firma"])

    def _skaner(self, _e=None):
        kod = self.v["kod"].get()
        self._firma()
        self.w["nomi"].focus_set()

        def bitdi(t, xato):
            if not self.win.winfo_exists() or self.v["kod"].get() != kod:
                return
            if xato:
                return self.xato(xato_matni(xato))
            if t and self.bosh.get():
                self.win.destroy()              # toza oyna: oldingi qutining maydonlari qolmasin
                self.ega._yangi_tovar(True).xato_l.config(
                    text=f"✅ Ro'yxatda bor: {t['nomi']}. Keyingi qutini skaner qiling.", fg="#1a7a1a")
            elif t and t["id"] != (self.t or {}).get("id"):
                self.xato(f"Bu shtrix-kod omborda bor: {t['nomi']}. Yangi tovar ochmasdan, kirim qiling.")
        if o._kod_toza(kod):
            self.ega.oqi(lambda cur: o.kod_top(cur, kod), bitdi)
        return "break"

    def _tur_ozgardi(self, _e=None):
        self.v["birlik"].set("dona" if TUR_KALIT[self.v["turi"].get()] in ("test", "rasxodniy") else "test")

    def _saqla(self):
        m = {k: v.get().strip() for k, v in self.v.items()}
        m["turi"], kod = TUR_KALIT[m["turi"]], m.pop("kod")
        if not m["nomi"]:
            return self.xato("Tovar nomini yozing", "nomi")
        if not m["qadoqda"]:
            return self.xato("Bitta qutida nechta test yoki dona borligini yozing", "qadoqda")
        if m.pop("ochilgach") == SROKGACHA:
            m["ochilgach_kun"] = ""
        elif not m["ochilgach_kun"]:
            return self.xato("Ochilgach necha kun yaroqli ekanini yozing", "ochilgach_kun")
        if not self.ulash.tayyormi(self.win):
            return
        self.kod, yangi = kod, dict(self.ulash.r)
        hozir, bor = m.pop("hozir", ""), o.NOL
        if self.rasx():
            m.update(ochilgach_kun="", saqlash="")
            # Nomidan topilgani yozilmaydi (keyin qoida aniqlashsa o'zi yangilanadi), faqat qo'lda tanlangani.
            asos = ASOS_KALIT[m.pop("sarf_asosi")] if self.asos_qolda else m.pop("sarf_asosi") and None
            if asos != (self.t or {}).get("sarf_asosi"):
                m["sarf_asosi"] = asos
            yangi = {}
            try:
                bor = o.miqdor_oqi(hozir, "Quti soni", nol_mumkin=True) if hozir else o.NOL
            except ValueError as e:
                return self.xato(str(e), "hozir")
        else:
            m["kunlik_sarf"] = ""
            m.pop("sarf_asosi")

        def fn(cur):
            if self.t:
                tid = self.t["id"]
                o.tovar_tahrir(cur, tid, **m)
                if kod:
                    o.kod_bogla(cur, kod, tid)
            else:
                tid = o.tovar_qosh(cur, kod=kod or None, **m)
            o.retsept_yangila(cur, self.eski_ulash, yangi, tovar_id=tid, kim=self.ega.kim)
            if bor > 0:
                o.kirim(cur, tid, qadoq=bor, kim=self.ega.kim)
            return tid

        def bitdi(tid):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast(f"Saqlandi: {m['nomi']}", self.ega.win)
            self.ega.ol(lambda: self.tayyor and self.tayyor(tid))
        self.yoz(fn, bitdi)


class KirimOyna(_Dialog):
    """Skaner bilan kirim. Saqlangach oyna yopilmaydi — keyingi qutini skaner qilsa bo'ladi."""

    def __init__(self, ega, tovar_id=None, kod=None):
        super().__init__(ega, "📥 Kirim", 740, 620)
        self.tid = self.yangi_kod = None
        self.koddan = None                  # lot va muddat shu kod ichidan to'ldirilgan
        self._tozala_kalit()
        self.maydon("kod", "Shtrix-kod", "", "skaner qiling")
        self.w["kod"].bind("<Return>", self._skaner)
        self.tovar_maydoni(self._tanla)
        self.izoh["tovar"].grid_remove()
        self.yangi_b = ttk.Button(self.f, text="➕ Yangi tovar", command=self._yangi_tovar)
        self.yangi_b.grid(row=1, column=2, sticky="w")
        self.yangi_b.bind("<Return>", lambda _e: self._yangi_tovar())
        self.holat = tk.Label(self.f, text="", anchor="w", justify="left", wraplength=640, font=("Arial", 10))
        self.holat.grid(row=2, column=0, columnspan=3, sticky="we", pady=(0, 6))
        self._q = 3
        self.maydon("qadoq", "Quti soni", "1", "yoki pastdagi donani yozing")
        self.maydon("miqdor", "Jami test / dona", "", "quti ochilgan yoki chala bo'lsa")
        self.maydon("lot", "Lot", "", "qutidagi LOT yozuvi")
        self.maydon("srok", "Yaroqlilik muddati *", "", "31.12.2027 yoki 08/2027")
        self.maydon("narx_jami", "Jami narxi (so'm)", "", "hamma quti uchun, QQSsiz")
        self.maydon("yetkazuvchi", "Yetkazuvchi", "", royxat=ega.yetkazuvchilar(), faqat_tanlash=False)
        self.maydon("faktura", "Faktura raqami", "")
        self.maydon("kelgan_sana", "Kelgan sana", sana(datetime.date.today()))
        self.maydon("kunlik_sarf", "Kunlik taxminiy sarf", "", "rasxodniy uchun")
        for k in ("qadoq", "miqdor", "narx_jami", "lot"):
            self.v[k].trace_add("write", lambda *_: self._hisob())
        for k in ("qadoq", "lot"):
            self.w[k].bind("<Return>", self._adashgan_skaner)
        if tovar_id:
            self.v["kod"].set(kod or "")
            self._koddan(kod)
            self._tanla(tovar_id)
            self.w["qadoq" if self.v["srok"].get() else "lot"].focus_set()
        else:
            self._tanla(None)
            self.w["kod"].focus_set()
            if kod:                         # quti ombor qidiruvida skaner qilingan — qayta skaner shart emas
                self.v["kod"].set(kod)
                self._skaner()

    def _tozala_kalit(self):
        self.kalit = uuid.uuid4().hex

    def _koddan(self, kod):
        """Lot va muddatni kod ichidan to'ldiradi. Oldingi kodniki yangi qutida qolib ketmasin."""
        a = o.kod_ajrat(kod)
        if a or self.koddan:
            self.v["lot"].set((a or {}).get("lot") or "")
            self.v["srok"].set(sana((a or {}).get("srok")))
        self.koddan = a

    def _adashgan_skaner(self, e):
        """Kursor quti soni yoki lotda turganda keyingi quti skaner qilinsa — kod maydoniga o'tkaziladi."""
        k = "qadoq" if e.widget is self.w["qadoq"] else "lot"
        v = self.v[k].get()
        if o.kod_ajrat(v) or (k == "qadoq" and v.isdigit() and len(v) >= 8):
            self.v[k].set("1" if k == "qadoq" else "")
            self.v["kod"].set(v)
            return self._skaner()
        return self._keyingi(e)

    def _tovar(self):
        return next((t for t in self.ega.tovarlar if t["id"] == self.tid), None)

    def _skaner(self, _e=None):
        kod = self.v["kod"].get()
        if not o._kod_toza(kod):
            self.w["tovar"].focus_set()
            return "break"
        self._koddan(kod)

        def bitdi(t, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato(xato_matni(xato))
            if self.v["kod"].get() != kod:
                return                      # javob kelguncha boshqa quti skaner qilingan
            self.xato_l.config(text="")
            srok = self.koddan and self.koddan["srok"]
            if srok and srok < datetime.date.today():
                self.xato(f"Kod ichidagi muddat o'tgan: {sana(srok)}. Yorliqda boshqa sana bo'lsa, qo'lda yozing.")
            if t:
                self.yangi_kod = None
                self._tanla(t["id"])
                # Kodda lot bo'lmasa kursor lotga: ba'zi qutida lotning alohida shtrix-kodi bor.
                f = self.w["qadoq" if self.v["lot"].get() and self.v["srok"].get() else "lot"]
                f.focus_set()
                f.select_range(0, "end")
                return
            self.yangi_kod = kod
            self._tanla(None)
            e = o.tanish_top(kod)
            if e:                           # Enter — pasport tayyor holda ochiladi
                self.holat.config(fg="#b35900", text=f"Bu {e['nomi']}, ro'yxatga birinchi marta kirayapti. "
                                  "«➕ Yangi tovar» ni bosing: hammasi to'ldirilgan bo'ladi. " + kod_matni(self.koddan))
                self.yangi_b.focus_set()
            elif topildi["oxshash"]:
                nom = topildi["oxshash"]["nomi"]
                self.v["tovar"].set(nom)
                self.holat.config(fg="#b35900", text=f"Yangi kod, lekin «{nom}» kodiga o'xshaydi. Shu tovar bo'lsa "
                                  "Enter bosing, boshqa bo'lsa nomini almashtiring.")
                self.w["tovar"].focus_set()
            else:
                self.w["tovar"].focus_set()

        topildi = {"oxshash": None}

        def qidir(cur):
            t = o.kod_top(cur, kod)
            if not t:
                topildi["oxshash"] = o.kod_oxshash(cur, kod)
            return t
        self.ega.oqi(qidir, bitdi)
        return "break"

    def _tanla(self, tid, matn_qolsin=False, qayta=True):
        self.tid = tid
        t = self._tovar()
        if tid and not t and qayta:         # bazada bor, oynadagi ro'yxat eski yoki hali yuklanmagan
            self.holat.config(fg="#777", text="Tovar topildi, ro'yxat yangilanmoqda…")
            return self.ega.ol(lambda: self.win.winfo_exists() and self.tid == tid and self._tanla(tid, qayta=False))
        if not matn_qolsin:
            self.v["tovar"].set(t["nomi"] if t else "")
        rasx = bool(t and rasxodniymi(t))
        self.korsat(("kunlik_sarf",), rasx and t["asos"] == "kun")
        self.izoh["lot"].config(text="ixtiyoriy" if rasx else "qutidagi LOT yozuvi")
        self.izoh["srok"].config(text="ixtiyoriy" if rasx else "31.12.2027 yoki 08/2027")
        self.v["kunlik_sarf"].set(son(t["kunlik_sarf"]) if rasx and t["kunlik_sarf"] is not None else "")
        self._hisob()

    def _hisob(self):
        """Tovar tanlangach: nechta kirishi va bittasining narxi — saqlashdan oldin ko'rinsin."""
        t = self._tovar()
        self.izoh["qadoq"].config(text=f"1 quti = {son(t['qadoqda'])} {t['birlik']}" if t else "")
        self.izoh["miqdor"].config(text=f"{t['birlik']} (quti ochilgan yoki chala bo'lsa)" if t else
                                   "quti ochilgan yoki chala bo'lsa")
        oqildi = kod_matni(self.koddan)
        if not t:
            if self.yangi_kod:
                return self.holat.config(fg="#b35900", text=f"Yangi kod: {o._kod_toza(self.yangi_kod)}. Tovarni "
                                         "nomidan toping yoki «➕ Yangi tovar» ni bosing — keyingi safar o'zi "
                                         "topiladi. " + oqildi)
            return self.holat.config(fg="#777", text="Qutidagi shtrix-kodni skaner qiling yoki tovarni tanlang.")
        try:
            m = self.v["miqdor"].get().strip()
            n = o.miqdor_oqi(m) if m else o.miqdor_oqi(self.v["qadoq"].get()) * o._d(t["qadoqda"])
            matn = "Omborga kiradi: " + ("" if m else f"{self.v['qadoq'].get().strip()} quti = ") + (
                f"{son(n)} {t['birlik']}")
            narx = self.v["narx_jami"].get().strip()
            if narx:
                bir = o.miqdor_oqi(narx, nol_mumkin=True) / n
                matn += f"    1 {t['birlik']} narxi: {son(round(bir, 2))} so'm"
        except ValueError:
            matn = "Quti yoki dona sonini yozing"
        shu = [p for p in self.ega.partiyalar if p["tovar_id"] == t["id"] and o.lot_mos(p["lot"], self.v["lot"].get())]
        if shu:                             # bitta quti ikki marta kiritilib qolmasin
            oqildi += ("\n" if oqildi else "") + (
                f"⚠ Shu LOT {sana(max(o.sana_oqi(p['kelgan_sana']) for p in shu))} da ham kirim qilingan (qoldig'i "
                f"{son(sum((p['qoldiq'] for p in shu), o.NOL))} {t['birlik']}). Bu yangi quti bo'lsa, saqlang.")
        self.holat.config(fg="#b35900" if shu else "#1a5e20", text=f"{matn}    (hozir bor: {son(t['qoldiq'])} {t['birlik']})"
                          + ("\n" + oqildi if oqildi else ""))

    def _yangi_tovar(self):
        def tayyor(tid):
            if self.win.winfo_exists():
                self.yangi_kod = None       # kod tovar bilan birga saqlandi
                if d.kod and d.kod != self.v["kod"].get().strip():
                    self.v["kod"].set(d.kod)
                    self._koddan(d.kod)
                self._tanla(tid)
                self._grab()
                self.w["qadoq" if self.v["srok"].get() else "lot"].focus_set()
        d = TovarOyna(self.ega, kod=self.boglanadigan_kod(), tayyor=tayyor, ota=self.win)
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
        if not m["narx_jami"] and t.get("faktura_narx"):
            try:
                n = o.miqdor_oqi(m["miqdor"]) if m["miqdor"] else o.miqdor_oqi(m["qadoq"]) * o._d(t["qadoqda"])
            except ValueError as e:
                return self.xato(str(e), "miqdor" if m["miqdor"] else "qadoq")
            j = messagebox.askyesnocancel(
                "Narx yozilmagan", f"Oxirgi fakturada 1 {t['birlik']} {son(round(t['faktura_narx'], 2))} so'm edi.\n\n"
                f"Shu narxda ({son(round(t['faktura_narx'] * n))} so'm) saqlansinmi?\n«Нет» — narxsiz saqlanadi.",
                parent=self.win)
            if j is None:
                return self.w["narx_jami"].focus_set()
            if j:
                m["narx_jami"] = str(round(t["faktura_narx"] * n, 2))
        elif not m["narx_jami"] and not messagebox.askyesno(
                "Narx yozilmagan", "Narxsiz saqlansa, tannarx hisobiga kirmaydi.\n\nNarxsiz saqlansinmi?",
                parent=self.win):
            return self.w["narx_jami"].focus_set()
        kalit, kod, skaner = self.kalit, self.boglanadigan_kod(), self.v["kod"].get().strip()

        def bitdi(_pid):
            _toast(f"Kirim saqlandi: {t['nomi']}", self.ega.win)
            if skaner and self.ega.izla.get().strip() == skaner:
                self.ega.izla.set("")       # kiritilgan quti keyingi kirimga yana o'tib qolmasin
            if self.win.winfo_exists():
                self.saqla_b.config(state="normal")
                self._tozala_kalit()
                self.yangi_kod = self.koddan = None
                # Yetkazuvchi, faktura va sana qoladi: bitta fakturada odatda bir nechta tovar bo'ladi.
                for k in ("kod", "miqdor", "lot", "srok", "narx_jami"):
                    self.v[k].set("")
                self.v["qadoq"].set("1")
                self._tanla(None)
                self.xato_l.config(text=f"✅ Saqlandi: {t['nomi']}. Keyingi qutini skaner qiling.", fg="#1a7a1a")
                self.w["kod"].focus_set()
            self.ega.ol()
        self.yoz(lambda cur: kirim_saqla(cur, t["id"], m, self.ega.kim, kalit, kod), bitdi)


class FakturaOyna(_Dialog):
    """Didox hisob-fakturasi / yuk xatidan kirim. Qatorlar bir marta tovarga bog'lanadi, lot va muddat skanerdan.

    `bolaklar` — jadval qatorlari: {q, soni, ulush, tid, koeff, tasdiq, emas, lot, srok, kod}. Bitta faktura
    qatori bir nechta lotga bo'linishi mumkin (ulush — shu bo'lakka tegishli eng ko'p soni)."""
    papka = os.path.join(os.path.expanduser("~"), "Downloads")      # oxirgi tanlangan papka eslab qolinadi

    def __init__(self, ega, yollar=()):
        super().__init__(ega, "🧾 Fakturadan kirim", 1260, 740)
        self.doc = self.b = self.tid = self.yangi_kod = None
        self.bolaklar, self.navbat, self._yuklanmoqda = [], [], False
        self.saqla_b.config(text="✅ Tayyor qatorlarni saqlash")
        self.xato_l.config(wraplength=1200)
        past = self.saqla_b.master
        ttk.Button(past, text="📂 Fayl tanlash", command=self._fayl).pack(side="left")
        self.keyingi_b = ttk.Button(past, text="", command=self._keyingi_hujjat)
        yuq = ttk.Frame(self.win)
        self.bosh_l = tk.Label(yuq, anchor="w", justify="left", font=("Arial", 11, "bold"), fg="#1f4e79",
                               text="Didoxdan yuklangan hisob-faktura yoki yuk xatini tanlang (Excel yoki PDF, "
                                    "bir nechtasini birdan ham bo'ladi).")
        self.bosh_l.pack(side="top", fill="x")
        self.faqat_narx, self.qqs = tk.BooleanVar(value=False), tk.BooleanVar(value=False)
        for matn, qiymat in (("📥 Yangi kelgan yuk: omborga kirim qilinadi", False),
                             ("🕘 Eski faktura: qoldiq o'zgarmaydi, faqat narxi olinadi", True)):
            ttk.Radiobutton(yuq, text=matn, variable=self.faqat_narx, value=qiymat,
                            command=self._chiz).pack(side="left", padx=(0, 14))
        ttk.Checkbutton(yuq, text="Narx QQS bilan", variable=self.qqs, command=self._chiz).pack(side="right")
        self.f.pack_forget()
        self.f.pack(side="bottom", fill="x", padx=14, pady=(2, 0))
        yuq.pack(side="top", fill="x", padx=14, pady=(8, 4))
        jf = ttk.Frame(self.win)
        jf.pack(side="top", fill="both", expand=True, padx=14)
        self.tv = ega._jadval(jf, (("tr", "№", 34), ("nomi", "Fakturadagi nomi", 225), ("miqdor", "Soni", 52),
                                   ("tovar", "Ombordagi tovar", 205), ("kiradi", "Omborga kiradi", 135),
                                   ("narx", "1 tasi, so'm", 80), ("lot", "Lot", 75), ("srok", "Muddati", 75),
                                   ("holat", "Holat", 290)), "nomi")
        self.tv.bind("<<TreeviewSelect>>", lambda _e: self._tanlandi())
        self.qator_l = tk.Label(self.f, anchor="w", justify="left", wraplength=1200, font=("Arial", 10), fg="#1a5e20")
        self.qator_l.grid(row=0, column=0, columnspan=4, sticky="we")
        self._q = 1
        self.maydon("kod", "Quti shtrix-kodi", "", "skaner qiling: qatorini o'zi topadi")
        self.w["kod"].bind("<Return>", self._skaner)
        self.tovar_maydoni(self._tanla)
        self.maydon("koeff", "1 faktura birligida nechta *")
        self.w["koeff"].bind("<Return>", lambda _e: self._togri() or "break")
        self.maydon("soni", "Shu lotdan nechta keldi")
        self.maydon("lot", "Lot", "", "skanerdan yoki qutidagi yozuvdan")
        self.maydon("srok", "Yaroqlilik muddati", "", "31.12.2027 yoki 08/2027")
        for k in ("koeff", "soni", "lot", "srok"):
            self.v[k].trace_add("write", lambda *_a, k=k: self._yozildi(k))
        t = ttk.Frame(self.f)
        t.grid(row=1, column=3, rowspan=6, sticky="n", padx=(16, 0))
        tk.Button(t, text="✔ Shu qator to'g'ri (Enter)", command=self._togri, bg="#1565c0", fg="white",
                  font=("Arial", 10, "bold")).pack(fill="x", pady=(2, 4))
        for matn, fn in (("➕ Yangi tovar ochish", self._yangi_tovar), ("🚫 Omborga emas", self._emas),
                         ("✂ Qolgani boshqa lot", self._bol)):
            ttk.Button(t, text=matn, command=fn).pack(fill="x", pady=2)
        self._forma()
        if yollar:
            self._oqi(yollar)

    # ── hujjat ──
    def _fayl(self):
        yollar = filedialog.askopenfilenames(
            parent=self.win, title="Didox hujjati", initialdir=self.papka if os.path.isdir(self.papka) else None,
            filetypes=[("Didox hujjati", "*.xlsx *.pdf"), ("Hammasi", "*.*")])
        if yollar and self._tashlab_ketsa():
            FakturaOyna.papka = os.path.dirname(yollar[0])
            self._oqi(yollar)

    def _tashlab_ketsa(self):
        """Saqlanmagan tayyor qatorlar jimgina yo'qolmasin."""
        n = sum(1 for b in self.bolaklar if b["srok"] or b["kod"])
        return not n or messagebox.askyesno("Saqlanmagan", f"{n} ta qatorga kiritilgan lot va muddat saqlanmagan.\n\n"
                                            "Boshqa hujjatga o'tilsinmi?", parent=self.win)

    def _oqi(self, yollar):
        self.bosh_l.config(text="O'qilmoqda…")

        def ish(cur):
            fk.jadval_yarat(cur)
            docs, xatolar = {}, []
            for y in yollar:
                try:
                    d = fk.oqi(y)
                    docs.setdefault(d["kalit"], d)
                except ValueError as e:
                    xatolar.append(f"{os.path.basename(y)}\n    {e}")
            # Yangisidan eskisiga: narxsiz partiyaga eng oxirgi narx yozilsin.
            return sorted(docs.values(), key=lambda d: d["sana"], reverse=True), xatolar

        def bitdi(j, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                self.bosh_l.config(text="Hujjat ochilmadi")
                return self.xato(xato_matni(xato).replace("Saqlanmadi: ", "O'qilmadi: "))
            self.navbat, xatolar = j
            if xatolar:
                messagebox.showwarning("O'qilmagan fayllar", "\n\n".join(xatolar[:8]), parent=self.win)
            if self.navbat:
                self._hujjat(self.navbat.pop(0))
            else:
                self.bosh_l.config(text="Hujjat ochilmadi. Boshqa fayl tanlang.")
        self.ega.oqi(ish, bitdi)

    def _keyingi_hujjat(self):
        if self.navbat and self._tashlab_ketsa():
            self._hujjat(self.navbat.pop(0))

    def _hujjat(self, doc, rejim=None, xabar=None):
        """Bazadagi moslik bilan solishtirib ko'rsatadi. rejim=None — sanasiga qarab taklif qilinadi."""
        def bitdi(d, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato(xato_matni(xato).replace("Saqlanmadi: ", "O'qilmadi: "))
            self.doc, self.b = d, None
            self.faqat_narx.set(fk.eskimi(d) if rejim is None else rejim)
            self.bolaklar = [dict({k: q[k] for k in ("tid", "koeff", "tasdiq", "emas")}, q=q, soni=son(q["qoldi"]),
                                  ulush=q["qoldi"], lot=q["seriya"], srok="", kod=None) for q in d["qatorlar"] if q["qoldi"] > 0]
            m = (f"{fk.TUR_NOMI[d['tur']]} № {d['raqam']}, {sana(d['sana'])}. {d['firma']}. "
                 f"{len(d['qatorlar'])} qator, {son(round(sum(fk.summa(d, q, True) for q in d['qatorlar'])))} so'm (QQS bilan)")
            if d["tur"] == "ttyu":
                m += "\nYuk xatida narx QQSsiz yoziladi. «Narx QQS bilan» belgisi qo'yilsa, 12% qo'shiladi."
            self.bosh_l.config(text=m)
            self.keyingi_b.config(text=f"⏭ Keyingi hujjat ({len(self.navbat)} ta qoldi)")
            self.keyingi_b.pack(side="left", padx=8) if self.navbat else self.keyingi_b.pack_forget()
            self._chiz()
            self._keyingi_ish()
            ogoh = []
            if d["asl"]:
                ogoh.append(f"⚠ Bu {d['asl']}-fakturaga qo'shimcha hujjat, asli kiritilgan bo'lsa takror bo'lmasin.")
            if d["oxshash"]:
                x = d["oxshash"]
                ogoh.append(f"⚠ Shu firmaning {fk.TUR_NOMI[x['tur']].lower()}si № {x['raqam']} ({sana(x['sana'])}) summasi "
                            "bir xil va kiritilgan. Bitta yukning ikkinchi hujjati emasligini tekshiring.")
            if not self.bolaklar:
                ogoh.append("Bu hujjatning hamma qatori avval kiritilgan.")
            if ogoh:
                self.xato(" ".join(ogoh))
            elif xabar:
                self.xato_l.config(text=xabar, fg="#1a7a1a")
        self.ega.oqi(lambda cur: fk.moslash(cur, doc), bitdi)

    # ── jadval ──
    def _tovar(self, tid):
        return next((t for t in self.ega.tovarlar if t["id"] == tid), None)

    def _hisobi(self, b):
        """(omborga kiradigan miqdor, 1 birlik narxi) yoki (None, None) — hali to'liq yozilmagan."""
        try:
            n, k = o.miqdor_oqi(b["soni"]), o.miqdor_oqi(b["koeff"])
            return n * k, fk.bolak_narxi(self.doc, b["q"], n, k, self.qqs.get())[1]
        except (ValueError, ArithmeticError):
            return None, None

    def _holati(self, b):
        t, (n, narx) = self._tovar(b["tid"]), self._hisobi(b)
        if not b["emas"] and t and b["koeff"] and n is None:
            return "Soni noto'g'ri", "qizil", False
        return bolak_holati(b, t, self.doc["narxlar"].get(b["tid"]), narx, self.faqat_narx.get())

    def _qiymatlar(self, b):
        q, t, (n, narx) = b["q"], self._tovar(b["tid"]), self._hisobi(b)
        bor = t and not b["emas"]
        return (q["tr"], q["nomi"], b["soni"], t["nomi"] if bor else "",
                f"{b['soni']} × {son(b['koeff'])} = {son(n)} {t['birlik']}" if bor and n else "",
                son(round(narx, 2)) if bor and narx is not None else "", b["lot"], b["srok"], self._holati(b)[0])

    def _chiz(self):
        if not self.doc:
            return
        qatorlar = [(i, self._qiymatlar(b), self._holati(b)[1]) for i, b in enumerate(self.bolaklar)]
        nom = {"kirim": "✅ Kirim qilingan", "narx": "✅ Narxi olingan", "emas": "✅ Omborga emas"}
        for q in self.doc["qatorlar"]:
            for j, (holat, n) in enumerate(q["bor"]):
                qatorlar.append((f"bor{q['tr']}_{j}", (q["tr"], q["nomi"], son(n), "", "", "", "", "", nom[holat]), "kulrang"))
        self.ega._toldir(self.tv, qatorlar)
        self._forma_matni()

    def _tanlash(self, b):
        i = str(self.bolaklar.index(b))
        self.tv.selection_set(i)
        self.tv.see(i)
        self._tanlandi()

    def _tanlandi(self):
        s = self.tv.selection()
        b = self.bolaklar[int(s[0])] if s and s[0].isdigit() and int(s[0]) < len(self.bolaklar) else None
        if b is not self.b:
            self.b = b
            self._forma()

    def _keyingi_ish(self):
        """Avval tasdiqlanmagan qatorlar, keyin skaner kutayotganlari; hammasi tayyor bo'lsa — saqlash tugmasi."""
        b = (next((b for b in self.bolaklar if not b["tasdiq"]), None)
             or next((b for b in self.bolaklar if not self._holati(b)[2]), None))
        if b is None:
            if self.bolaklar:
                self._tanlash(self.bolaklar[0])
                self.saqla_b.focus_set()
            else:
                self._forma()
            return
        self._tanlash(b)
        kerak = "kod" if b["tasdiq"] else "koeff" if b["tid"] or b["emas"] else "tovar"
        self.w[kerak].focus_set()
        if kerak == "koeff":
            self.w["koeff"].select_range(0, "end")

    # ── tanlangan qator ──
    def _forma(self):
        """Tanlangan qatorni maydonlarga chiqaradi."""
        b, self._yuklanmoqda = self.b, True
        self.tid = b["tid"] if b else None
        t = self._tovar(self.tid)
        self.v["tovar"].set(t["nomi"] if t else "")
        self.v["koeff"].set(son(b["koeff"]) if b and b["koeff"] else "")
        for k in ("soni", "lot", "srok"):
            self.v[k].set(b[k] if b else "")
        for k in ("tovar", "koeff", "soni", "lot", "srok"):
            self.w[k].config(state="normal" if b else "disabled")
        self._yuklanmoqda = False
        self._forma_matni()

    def _forma_matni(self):
        b = self.b
        if not b:
            return self.qator_l.config(text="Yuqoridan qatorni tanlang." if self.bolaklar else "")
        q, t, (n, narx) = b["q"], self._tovar(b["tid"]), self._hisobi(b)
        m = f"{q['tr']}. {q['nomi']}\nFakturada: {son(q['soni'])} «{q['birlik']}», {son(round(fk.summa(self.doc, q, self.qqs.get())))} so'm"
        if t and n and not b["emas"]:
            m += f"   →   omborga {son(n)} {t['birlik']}, 1 {t['birlik']} = {son(round(narx, 2))} so'm"
        self.qator_l.config(text=m)
        self.izoh["koeff"].config(text=f"1 «{q['birlik']}» = nechta {t['birlik']}" if t else "")
        self.izoh["soni"].config(text=f"fakturada {son(b['ulush'])}")

    def _yangila(self):
        """Tanlangan qator o'zgardi: faqat o'sha qator qayta chiziladi."""
        i = str(self.bolaklar.index(self.b))
        rang = self._holati(self.b)[1]
        self.tv.item(i, values=self._qiymatlar(self.b), tags=(rang,) if rang else ())
        self._forma_matni()

    def _yozildi(self, k):
        if self._yuklanmoqda or not self.b:
            return
        v = self.v[k].get().strip()
        if k == "koeff":
            try:
                v = o.miqdor_oqi(v)
            except ValueError:
                v = None
            self.b["tasdiq"] = self.b["emas"] = False
        self.b[k] = v
        self._yangila()

    def _tanla(self, tid, matn_qolsin=False):
        b = self.b
        if not b:
            return
        self.tid = tid
        if tid != b["tid"] or b["emas"]:
            t = self._tovar(tid)
            b.update(tid=tid, koeff=fk.koeff_taklif(b["q"], t) if t else None, tasdiq=False, emas=False)
        if matn_qolsin:
            self._yuklanmoqda = True
            self.v["koeff"].set("")
            self._yuklanmoqda = False
        else:
            self._forma()
        self._yangila()

    def _togri(self):
        b = self.b
        if not b:
            return
        if not b["emas"]:
            if not self._tovar(b["tid"]):
                return self.xato("Avval ombordagi tovarni tanlang yoki «➕ Yangi tovar ochish» ni bosing", "tovar")
            if not b["koeff"]:
                return self.xato("1 faktura birligida nechta ekanini yozing (masalan 1 qutida 100 dona)", "koeff")
        b["tasdiq"] = True
        self.xato_l.config(text="")
        self._yangila()
        self._keyingi_ish()

    def _emas(self):
        if self.b:
            self.b.update(emas=True, tasdiq=True, tid=None, koeff=None, lot="", srok="", kod=None)
            self._forma()
            self._yangila()
            self._keyingi_ish()

    def _bol(self):
        """«Shu lotdan nechta» fakturadagidan kam bo'lsa — qolgani yangi qator bo'ladi."""
        b = self.b
        if not b or b["emas"]:
            return
        try:
            n = o.miqdor_oqi(b["soni"], "Soni")
            if n >= b["ulush"]:
                raise ValueError(f"Avval «Shu lotdan nechta keldi» ni yozing: {son(b['ulush'])} dan kam bo'lsin")
        except ValueError as e:
            return self.xato(str(e), "soni")
        yangi = dict(b, soni=son(b["ulush"] - n), ulush=b["ulush"] - n, lot="", srok="", kod=None)
        b["ulush"] = n
        self.bolaklar.insert(self.bolaklar.index(b) + 1, yangi)
        self._chiz()
        self._tanlash(yangi)
        self.w["kod"].focus_set()

    def _yangi_tovar(self):
        b = self.b
        if not b:
            return

        def tayyor(tid):
            if self.win.winfo_exists() and self.b is b:
                if d.kod:
                    b["kod"] = None             # kod tovar bilan birga saqlandi
                self._tanla(tid)
                self._grab()
                self.w["koeff"].focus_set()
                self.w["koeff"].select_range(0, "end")
        d = TovarOyna(self.ega, kod=b["kod"], tayyor=tayyor, ota=self.win)
        d.win.bind("<Destroy>", lambda e: e.widget is d.win and self.win.after(80, self._grab), add="+")
        if d.v["nomi"].get().strip():
            return d                            # skaner qilingan koddan tanildi
        e, m = fk.pasport_taklif(b["q"], self.ega.tahlillar)
        nomlar = {o._nom_kalit(t["nomi"]) for t in self.ega.tovarlar}
        if e and o._nom_kalit(e["nomi"]) not in nomlar:
            d._toldir(e)
        elif m:
            for k in ("nomi", "birlik", "ishlab_chiqaruvchi"):
                d.v[k].set(m[k] or "")
            d.v["turi"].set(TUR_NOMI[m["turi"]])
            d.v["qadoqda"].set(son(m["qadoqda"]) if m["qadoqda"] else "")
            if m["tahlil"]:
                d.ulash.taklif(m["tahlil"], 1 if m["birlik"] in ("test", "dona") else None)
        d.w["nomi"].focus_set()
        return d

    # ── skaner ──
    def _skaner(self, _e=None):
        kod = self.v["kod"].get()
        if not self.doc or not o._kod_toza(kod):
            return "break"
        a = o.kod_ajrat(kod) or {}

        def bitdi(t, xato):
            if not self.win.winfo_exists() or self.v["kod"].get() != kod:
                return
            if xato:
                return self.xato(xato_matni(xato))
            self.v["kod"].set("")
            b, izoh = self.b, ""
            if t:
                meniki = [x for x in self.bolaklar if x["tid"] == t["id"] and not x["emas"]]
                if a.get("lot") and any(x["lot"] == a["lot"] and x["srok"] for x in meniki):
                    return self.xato(f"{t['nomi']}: lot {a['lot']} kiritilgan. Keyingi qutini skaner qiling.", "kod")
                bosh = next(iter(sorted((x for x in meniki if not x["srok"]),       # fakturada seriyasi bori — avval
                                        key=lambda x: (x["lot"] != a.get("lot"), bool(x["lot"])))), None)
                if meniki and not bosh:
                    self._tanlash(meniki[-1])
                    return self.xato(f"{t['nomi']}: bu boshqa lot {a.get('lot') or ''}. «Shu lotdan nechta keldi» ni "
                                     "kamaytirib, «✂ Qolgani boshqa lot» ni bosing, keyin qayta skaner qiling.", "soni")
                if bosh:
                    b = bosh
                elif not b or b["tasdiq"]:
                    return self.xato(f"Bu {t['nomi']}. Fakturadagi qatorini tanlab, qayta skaner qiling.", "kod")
                else:
                    self._tanla(t["id"])        # qator hali bog'lanmagan edi: skaner bog'ladi
                    izoh = f"{t['nomi']} shu qatorga bog'landi, sonini tekshirib ✔ bosing. "
            elif not b or b["emas"]:
                return self.xato("Yangi kod. Avval fakturadagi qatorini tanlab, qayta skaner qiling.", "kod")
            else:
                b["kod"] = kod
                izoh = "Yangi kod tanlangan qatorga yozildi, saqlanganda tovarga bog'lanadi. "
            b["lot"], b["srok"] = a.get("lot") or b["lot"], sana(a.get("srok")) or b["srok"]
            self._tanlash(b)
            self._forma()
            self._yangila()
            if b["tasdiq"] and self._holati(b)[2]:
                self._keyingi_ish()
            else:
                self.w["koeff" if b["tid"] and not b["tasdiq"] else "tovar" if not b["tid"] else
                       "srok" if b["lot"] else "lot"].focus_set()
            self.xato_l.config(text=izoh + kod_matni(a), fg="#b35900")
        self.ega.oqi(lambda cur: o.kod_top(cur, kod), bitdi)
        return "break"

    # ── saqlash ──
    def _saqla(self):
        if not self.doc:
            return self.xato("Avval faylni tanlang")
        tayyor = [b for b in self.bolaklar if self._holati(b)[2]]
        if not tayyor:
            return self.xato("Hali tayyor qator yo'q: tovarini tasdiqlang (✔), reagent qutisini skaner qiling")
        narxmi, qqs, doc = self.faqat_narx.get(), self.qqs.get(), self.doc
        tovarli = [b for b in tayyor if not b["emas"]]
        qoldi = len(self.bolaklar) - len(tayyor)
        for b in tovarli:
            if o.miqdor_oqi(b["soni"]) > b["ulush"]:
                self._tanlash(b)
                return self.xato(f"Fakturada {son(b['ulush'])} ta, undan ko'p yozilgan", "soni")
        if tovarli:
            if narxmi:
                m = f"{len(tovarli)} ta tovarning faqat narxi olinadi, qoldiq o'zgarmaydi."
            else:
                m = f"{len(tovarli)} ta qator omborga KIRIM qilinadi, qoldiq ko'payadi."
                takror = [b for b in tovarli if b["lot"] and any(
                    p["tovar_id"] == b["tid"] and o.lot_mos(p["lot"], b["lot"]) for p in self.ega.partiyalar)]
                if takror:
                    m += "\n\n⚠ Shu lot omborda bor, ikki marta kirmasin:\n" + "\n".join(
                        f"  {self._tovar(b['tid'])['nomi']}, lot {b['lot']}" for b in takror[:6])
                m += "\n\nBu qutilarni avval skaner bilan kiritgan bo'lsangiz, «Нет» ni bosib, «Eski faktura» ni tanlang."
            if qoldi:
                m += f"\n\nYana {qoldi} qator tayyor emas, ular keyinga qoladi."
            if not messagebox.askyesno("Fakturani saqlash", m + "\n\nSaqlansinmi?", parent=self.win):
                return

        def bitdi(n):
            _toast("Faktura saqlandi", self.ega.win)
            xabar = "✅ Saqlandi: " + ", ".join(f"{n[k]} ta {matn}" for k, matn in (
                ("kirim", "kirim"), ("narx", "narx"), ("emas", "omborga emas")) if n[k])

            def keyin():
                if not self.win.winfo_exists():
                    return
                self.saqla_b.config(state="normal")
                self.bolaklar = []
                if not qoldi and self.navbat and all(o.miqdor_oqi(b["soni"]) == b["ulush"] for b in tovarli):
                    self._hujjat(self.navbat.pop(0), xabar=xabar + f" (№ {doc['raqam']}). Keyingi hujjat ochildi.")
                else:
                    self._hujjat(doc, rejim=narxmi, xabar=xabar)
            self.ega.ol(keyin)
        self.yoz(lambda cur: fk.saqla(cur, doc, tayyor, narxmi, qqs, self.ega.kim), bitdi)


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
        super().__init__(ega, "📤 Chiqim", 740, 450)
        self.bitta, self.lotlar, self.tid, self.yangi_kod = p is not None, [], None, None
        self.maydon("kod", "Shtrix-kod", "", "skaner qiling")
        self.w["kod"].bind("<Return>", self._skaner)
        self.tovar_maydoni(lambda tid, matn_qolsin: self._tanla(tid, matn_qolsin=matn_qolsin))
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

    def tovar_royxati(self):
        return [t for t in self.ega.tovarlar if not rasxodniymi(t)]

    def _partiya(self):
        i = self.w["partiya"].current()
        return self.lotlar[i] if 0 <= i < len(self.lotlar) else None

    def _tanla(self, tid, pid=None, matn_qolsin=False):
        """Tovar lotlari FEFO tartibida. Kodda lot bo'lsa — aynan o'sha, bo'lmasa yaroqlisining birinchisi."""
        self.tid = tid
        t = next((t for t in self.ega.tovarlar if t["id"] == tid), None)
        if not matn_qolsin:
            self.v["tovar"].set(t["nomi"] if t else "")
        self.izoh["miqdor"].config(text=f"{t['birlik']}   (1 quti = {son(t['qadoqda'])} {t['birlik']})" if t else "")
        self.lotlar = [p for p in self.ega.partiyalar if t and p["tovar_id"] == tid
                       and (p["qoldiq"] > 0 or p["id"] == pid)]
        self.w["partiya"].config(values=[partiya_matni(p) for p in self.lotlar])
        self.v["partiya"].set("")
        lot = None if pid else (o.kod_ajrat(self.v["kod"].get()) or {}).get("lot")
        if self.lotlar and lot:
            i = next((i for i, p in enumerate(self.lotlar) if o.lot_mos(p["lot"], lot)), None)
            if i is None:                       # boshqa lotdan jimgina yechilmasin
                return self.holat.config(fg="#b35900", text=f"Qutidagi lot {lot} omborda yo'q. Shu lotni kirim "
                                         "qiling yoki ro'yxatdan to'g'ri lotni tanlang.")
            self.w["partiya"].current(i)
        elif self.lotlar:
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
        avval = next((x for x in self.lotlar if x["qoldiq"] > 0 and not x["otgan"]), p)
        if avval["id"] != p["id"] and avval["yaroqli_gacha"] != p["yaroqli_gacha"]:
            return self.holat.config(fg="#b35900", text=f"Omborda bor: {son(p['qoldiq'])} {p['birlik']}. ⚠ Avval LOT "
                                     f"{avval['lot'] or '—'} ishlatilsin: muddati yaqinroq ({sana(avval['yaroqli_gacha'])}).")
        self.holat.config(fg="#1a5e20", text=f"Omborda bor: {son(p['qoldiq'])} {p['birlik']}. "
                          "Qutidagi lot boshqa bo'lsa, ro'yxatdan to'g'risini tanlang.")

    def _skaner(self, _e=None):
        kod = self.v["kod"].get()
        if not o._kod_toza(kod):
            self.w["tovar"].focus_set()
            return "break"

        def bitdi(t, xato):
            if not self.win.winfo_exists():
                return
            if xato:
                return self.xato(xato_matni(xato))
            if self.v["kod"].get() != kod:
                return                      # javob kelguncha boshqa quti skaner qilingan
            if t and rasxodniymi(t):
                self.yangi_kod = None
                self._tanla(None)
                return self.xato(f"{t['nomi']} rasxodniy, donalab chiqim qilinmaydi. «🧤 Rasxodniylar» sahifasida "
                                 "qolganini sanang.", "kod")
            self.yangi_kod = None if t else kod
            self._tanla(t["id"] if t else None)
            if not t:
                return self.xato(f"Bu kod omborda yo'q: {o._kod_toza(kod)}. Tovar omborda bo'lsa, nomidan toping: "
                                 "saqlaganda kod unga bog'lanadi. Bo'lmasa avval kirim qiling.", "tovar")
            self.xato_l.config(text="")
            self.w["partiya" if self.lotlar and not self._partiya() else
                   "miqdor" if self.v["tur"].get() else "tur"].focus_set()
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
        self.yangi_kod = None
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
        kod = self.boglanadigan_kod()

        def fn(cur):
            o.chiqim(cur, tur, miqdor, partiya_id=p["id"], sabab=izoh, kim=kim)
            if kod:
                o.kod_bogla(cur, kod, p["tovar_id"])

        def bitdi(_):
            _toast("Chiqim yozildi", self.ega.win)
            self._keyingi_quti(f"Chiqim yozildi: {p['nomi']}, {son(n)} {p['birlik']}")
            self.ega.ol()
        self.yoz(fn, bitdi)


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


class QoldiOyna(_Dialog):
    """«Qancha qoldi» / «Tugadi» — har kuni yozilmaydigan narsalar (shprits, paxta, spirt) uchun."""

    def __init__(self, ega, t):
        super().__init__(ega, "🧮 Qancha qoldi", 680, 340)
        self.t = t
        ttk.Label(self.f, text=t["nomi"], font=("Arial", 11, "bold")).grid(row=0, column=0, columnspan=3, sticky="w")
        m = f"Dastur hisobida: {son(t['qoldiq'])} {t['birlik']}"
        if t["taxminiy"] is not None:
            sarf = rasx_sarfi(t) if rasxodniymi(t) else tahlil_sarfi(t)
            m += f"    Taxminan qolgani: {son(round(t['taxminiy']))} {t['birlik']}" + (f" ({sarf})" if sarf else "")
        ttk.Label(self.f, text=m).grid(row=1, column=0, columnspan=3, sticky="w", pady=6)
        self._q = 2
        qutili = o._d(t["qadoqda"]) > 1
        if qutili:                              # qo'lqop, shprits: donalab emas, qutilab sanash oson
            self.maydon("quti", "Nechta quti qoldi", "",
                        f"1 quti = {son(t['qadoqda'])} {t['birlik']}. Yarim quti: 0,5")
        self.maydon("qolgan", f"{'yoki jami' if qutili else 'Hozir'} nechta {t['birlik']} *", "", t["birlik"])
        self.maydon("sabab", "Izoh", "")
        if qutili:
            self.v["quti"].trace_add("write", self._qutidan)
        tk.Button(self.saqla_b.master, text="⛔ Tugadi", command=self._tugadi, bg="#b71c1c", fg="white",
                  font=("Arial", 11, "bold"), padx=14, pady=4).pack(side="left")
        self.w["quti" if qutili else "qolgan"].focus_set()

    def _qutidan(self, *_):
        """«2,5 quti» → «125 juft». Saqlanadigani doim «qolgan» maydoni."""
        try:
            n = o.miqdor_oqi(self.v["quti"].get(), nol_mumkin=True) * o._d(self.t["qadoqda"])
            self.v["qolgan"].set(son(n if self.t["birlik"] == "ml" else round(n)))
        except ValueError:
            self.v["qolgan"].set("")

    def _tugadi(self):
        self.v["qolgan"].set("0")
        self._saqla()

    def _saqla(self):
        qolgan, sabab = self.v["qolgan"].get(), self.v["sabab"].get()
        try:
            n = o.miqdor_oqi(qolgan, "Qolgan soni", nol_mumkin=True)
        except ValueError as e:
            return self.xato(str(e), "qolgan")
        if not kop_chiqdi([(self.t, n)], self.win):
            return

        def bitdi(farq):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast(f"{self.t['nomi']}: " + (f"{son(farq)} {self.t['birlik']} sarf yozildi" if farq > 0 else
                                            "hisob to'g'ri" if not farq else f"{son(-farq)} ortiqcha chiqdi"), self.ega.win)
            self.ega.ol()
        self.yoz(lambda cur: o.qolgani(cur, self.t["id"], qolgan, kim=self.ega.kim, sabab=sabab), bitdi)


def kop_chiqdi(sanoq, ota):
    """Hisobdagidan ko'p sanalsa — odatda yangi kelgan yuk kiritilmagan. True — baribir saqlansin."""
    kop = [f"• {t['nomi']}: hisobda {son(t['qoldiq'])}, sanaldi {son(n)} {t['birlik']}" for t, n in sanoq
           if rasxodniymi(t) and not t["kirimsiz"] and n > t["qoldiq"]]
    return not kop or messagebox.askyesno(
        "Hisobdagidan ko'p chiqdi", "\n".join(kop[:10]) + "\n\nYangi kelgan yuk kiritilmagan bo'lsa, «Нет» ni bosib, avval "
        "«📥 Yangi keldi» da kiriting: aks holda sarf kam chiqadi.\n\nBaribir saqlansinmi?", default="no", parent=ota)


class SanoqOyna(_Dialog):
    """Hamma rasxodniyni bir oynada sanash. Bo'sh qoldirilgan qator o'zgarmaydi, 0 — tugagan."""

    def __init__(self, ega, tovarlar):
        super().__init__(ega, "🧮 Rasxodniylarni sanash", 820, min(700, 190 + 36 * len(tovarlar)))
        self.qatorlar = tovarlar
        ttk.Label(self.f, text="Qolganini qutilab yozing (yarim quti: 0,5). Tugagan bo'lsa 0. Sanamaganingizni bo'sh "
                  "qoldiring.", foreground="#555").pack(anchor="w", pady=(0, 6))
        c = tk.Canvas(self.f, highlightthickness=0)
        sb = ttk.Scrollbar(self.f, orient="vertical", command=c.yview)
        c.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        c.pack(side="left", fill="both", expand=True)
        g = ttk.Frame(c)
        ich = c.create_window((0, 0), window=g, anchor="nw")
        g.bind("<Configure>", lambda _e: c.configure(scrollregion=c.bbox("all")))
        c.bind("<Configure>", lambda e: c.itemconfigure(ich, width=e.width))
        self.win.bind("<MouseWheel>", lambda e: g.winfo_height() > c.winfo_height() and c.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        g.columnconfigure(0, weight=1)
        for i, t in enumerate(tovarlar):
            ttk.Label(g, text=t["nomi"], font=("Arial", 10, "bold")).grid(row=i, column=0, sticky="w", pady=4)
            hozir = t["qoldiq"] if t["taxminiy"] is None else t["taxminiy"]
            ttk.Label(g, text="hali sanalmagan" if t["kirimsiz"] else "taxminan " + qutilab(hozir, t),
                      foreground="#777").grid(row=i, column=1, sticky="w", padx=10)
            v = self.v[t["id"]] = tk.StringVar()
            v.trace_add("write", lambda *_: self.xato_l.config(text=""))
            e = self.w[t["id"]] = ttk.Entry(g, textvariable=v, width=9, font=("Arial", 11), justify="right")
            e.grid(row=i, column=2)
            q = o._d(t["qadoqda"])
            ttk.Label(g, text=f"quti  (1 quti = {son(q)} {t['birlik']})" if q > 1 else t["birlik"]).grid(
                row=i, column=3, sticky="w", padx=6)
            e.bind("<Return>", self._keyingi)
            e.bind("<FocusIn>", lambda _e, i=i: c.yview_moveto(max(0, i - 6) / max(1, len(tovarlar))))
        self.w[tovarlar[0]["id"]].focus_set()

    def _saqla(self):
        sanoq = []
        for t in self.qatorlar:
            s = self.v[t["id"]].get().strip()
            if not s:
                continue
            try:
                n = o.miqdor_oqi(s, t["nomi"], nol_mumkin=True) * max(o._d(1), o._d(t["qadoqda"]))
            except ValueError as e:
                return self.xato(str(e), t["id"])
            if n or not t["kirimsiz"]:
                sanoq.append((t, n if t["birlik"] == "ml" else round(n)))
        if not sanoq:
            return self.xato("Hech bo'lmasa bitta qatorni to'ldiring")
        if not kop_chiqdi(sanoq, self.win):
            return

        def fn(cur):
            for t, n in sanoq:
                o.qolgani(cur, t["id"], n, kim=self.ega.kim)

        def bitdi(_):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast(f"{len(sanoq)} ta rasxodniy sanaldi", self.ega.win)
            self.ega.ol()
        self.yoz(fn, bitdi)


class SarfOyna(_Dialog):
    """Bitta tahlilga ketadigan hamma tovar: qon guruhiga uchta soliklon, bilirubinga ikkita reagent."""

    def __init__(self, ega, a):
        super().__init__(ega, "🔗 " + a["nomi"], 720, 440)
        self.a, self.eski = a, dict(ega.retseptlar.get(a["id"], {}))
        bir = {t["id"]: t["birlik"] for t in ega.tovarlar}
        self.ulash = _Ulash(self.f, "Shu tahlilga ketadigan reagent va testlar", "Tovar",
                            [(t["id"], f"{t['nomi']}  ({t['birlik']})") for t in ega.tovarlar
                             if not rasxodniymi(t) or t["id"] in self.eski], self.eski,
                            lambda i: bir.get(i, ""))
        self.ulash.f.pack(fill="both", expand=True)
        # Tanish ro'yxatda shu tahlilniki bo'lgan, hali ulanmagan tovar: nomi yozilib turadi, faqat sarfi kiritiladi.
        shunga = {e["nomi"] for e in o.TANISH if o._nom_kalit(e["tahlil"]) == o._nom_kalit(a["nomi"])}
        mos = [t for t in ega.tovarlar if t["nomi"] in shunga and t["id"] not in self.eski]
        if mos:
            ttk.Label(self.f, text="Shu tahlilning reagenti: " + ", ".join(t["nomi"] for t in mos), foreground="#555",
                      wraplength=660).pack(anchor="w", pady=(4, 0))
        if mos and not self.eski:
            self.ulash.taklif(f"{mos[0]['nomi']}  ({mos[0]['birlik']})")
            if mos[0]["tahlilga"]:
                self.ulash.sarf.set(son(round(mos[0]["tahlilga"], 3)))
                self.ulash.xato_l.config(text="Sarfi sanashdan hisoblandi, tekshirib «Qo'shish» ni bosing.")
            self.ulash.e.focus_set()
        else:
            self.ulash.c.focus_set()

    def _saqla(self):
        if not self.ulash.tayyormi(self.win):
            return
        yangi = dict(self.ulash.r)

        def bitdi(_):
            if self.win.winfo_exists():
                self.win.destroy()
            _toast(f"Sarf saqlandi: {self.a['nomi']}", self.ega.win)
            self.ega.ol()
        self.yoz(lambda cur: o.retsept_yangila(cur, self.eski, yangi, tahlil_id=self.a["id"], kim=self.ega.kim), bitdi)


# ─────────────────────────── asosiy oyna ───────────────────────────
class Oyna:
    def __init__(self, win, db, kim="", admin=False, parol=None):
        self.win, self.db, self.kim, self.admin, self.parol = win, db, kim, admin, parol
        self.kalit = (kim, admin)
        self.kiritadi = admin or bool(parol)
        self._ruxsat_vaqti = None           # admin paroli oxirgi marta ishlatilgan payt
        self.tovarlar, self.partiyalar, self.harakatlar, self.xodimlar = [], [], [], []
        self.kodlar, self.tahlillar, self.retseptlar, self.boshlandi = {}, [], {}, None
        self._partiya_tovari, self.yuklandi = None, False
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
        self._rasxod_yasa()
        self._partiya_yasa()
        self._tarix_yasa()
        self._sarf_yasa()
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
            tk.Button(f, text="📥 Kirim (skaner)", command=lambda: self.ruxsat(lambda: KirimOyna(self, kod=self._skanerlangan())),
                      bg="#1565c0", fg="white", font=("Arial", 11, "bold"), padx=14, pady=3).pack(side="left")
            tk.Button(f, text="🧾 Fakturadan kirim", command=lambda: self.ruxsat(lambda: FakturaOyna(self)),
                      bg="#00695c", fg="white", font=("Arial", 11, "bold"), padx=10, pady=3).pack(side="left", padx=(8, 0))
            ttk.Button(f, text="➕ Yangi tovar", command=lambda: self.ruxsat(lambda: self._yangi_tovar(
                turi="rasxodniy" if self.nb.select() == str(self.r_sahifa) else None))).pack(side="left", padx=8)
        ttk.Button(f, text="🔄 Yangilash (F5)", command=self.ol).pack(side="right")
        ttk.Label(f, text="🔍").pack(side="left", padx=(8, 2))
        self.izla = tk.StringVar()
        e = ttk.Entry(f, textvariable=self.izla, width=30, font=("Arial", 11))
        e.pack(side="left")
        e.bind("<Return>", lambda _e: e.select_range(0, "end"))     # keyingi skaner ustidan yozsin
        self.izla.trace_add("write", lambda *_: self._chiz())
        self.xulosa_l = tk.Label(self.win, text="Yuklanmoqda…", anchor="w", justify="left", wraplength=1140,
                                 font=("Arial", 10, "bold"), fg="#1f4e79")
        self.xulosa_l.bind("<Configure>", lambda e: self.xulosa_l.config(wraplength=max(400, e.width - 10)))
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
        f = self.q_sahifa = ttk.Frame(self.nb)
        self.nb.add(f, text="🧪 Reagent va testlar")
        t = ttk.Frame(f)
        t.pack(side="bottom", fill="x", pady=5)
        ttk.Button(t, text="Partiyalari", command=self._partiyalariga).pack(side="left")
        if self.kiritadi:
            ttk.Button(t, text="📥 Shu tovarga kirim", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: KirimOyna(self, x["id"], self._skanerlangan(x["id"]))))).pack(
                    side="left", padx=6)
            ttk.Button(t, text="✏ Tahrirlash", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: self._tahrir(x)))).pack(side="left")
            ttk.Button(t, text="🧮 Qancha qoldi / Tugadi", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: QoldiOyna(self, x)))).pack(side="left", padx=6)
            ttk.Button(t, text="🗑 O'chirish", command=lambda: self._tovar_bilan(
                lambda x: self.ruxsat(lambda: self._ochirish(x)))).pack(side="left", padx=(0, 6))
            self.tanish_b = ttk.Button(t, text="📇 Tanish reagentlarni qo'shish",
                                       command=lambda: self.ruxsat(self._tanish_qosh))
        self.faqat = tk.BooleanVar(value=False)
        ttk.Checkbutton(t, text="Faqat e'tibor kerak bo'lganlari", variable=self.faqat,
                        command=self._chiz).pack(side="right")
        self.q_tv = self._jadval(f, (("nomi", "Tovar", 230), ("turi", "Turi", 70), ("qoldiq", "Qoldiq", 75),
                                     ("birlik", "Birlik", 45), ("min", "Minimal", 60), ("muddat", "Eng yaqin muddat", 110),
                                     ("lot", "Avval shu LOT", 135), ("tugash", "Taxminan tugaydi", 150),
                                     ("qiymat", "Qiymati, so'm", 90), ("holat", "Holat", 180)), "nomi")
        self.q_tv.bind("<Double-1>", lambda _e: self._partiyalariga())

    def _rasxod_yasa(self):
        """Shprits, probirka, qo'lqop, paxta: donalab yechilmaydi. Vaqti-vaqti bilan qolgani sanaladi, ikki
        sanash orasidagi sarf o'sha oraliqda kelgan bemorlarga bo'linadi, undan hozir taxminan qolgani va
        tugash kuni chiqadi."""
        f = self.r_sahifa = ttk.Frame(self.nb)
        self.nb.add(f, text="🧤 Rasxodniylar")
        t = ttk.Frame(f)
        t.pack(side="bottom", fill="x", pady=5)
        bilan = lambda fn: lambda: self._bilan(self.r_tv, self.tovarlar, lambda x: self.ruxsat(lambda: fn(x)), "tovarni")
        if self.kiritadi:
            tk.Button(t, text="🧮 Hammasini sanash", command=lambda: self.ruxsat(self._sanoq), bg="#6a1b9a", fg="white",
                      font=("Arial", 10, "bold"), padx=10).pack(side="left")
            for nom, fn in (("🧮 Shu tovarni sanash", lambda x: QoldiOyna(self, x)),
                            ("📥 Yangi keldi", lambda x: KirimOyna(self, x["id"], self._skanerlangan(x["id"]))),
                            ("✏ Tahrirlash", self._tahrir), ("🗑 O'chirish", self._ochirish)):
                ttk.Button(t, text=nom, command=bilan(fn)).pack(side="left", padx=(6, 0))
            ttk.Button(t, text="➕ Yangi rasxodniy", command=lambda: self.ruxsat(
                lambda: self._yangi_tovar(turi="rasxodniy"))).pack(side="right")
        self.r_tv = self._jadval(f, (("nomi", "Rasxodniy", 205), ("hozir", "Hozir taxminan bor", 145),
                                     ("asos", "Nimaga ketadi", 170), ("kunlik", "Sarfi", 160),
                                     ("tugash", "Tugaydi", 80), ("sanalgan", "Oxirgi sanash", 90),
                                     ("hisob", "Hisobda", 130), ("holat", "Holat", 190)), "nomi")
        if self.kiritadi:
            self.r_tv.bind("<Double-1>", lambda _e: bilan(lambda x: QoldiOyna(self, x))())

    def _sanoq(self):
        r = [t for t in self.tovarlar if rasxodniymi(t)]
        if not r:
            return self.past.config(text="Rasxodniy hali yo'q. «➕ Yangi rasxodniy» ni bosing", fg="#b35900")
        return SanoqOyna(self, r)

    def _partiya_yasa(self):
        f = self.p_sahifa = ttk.Frame(self.nb)
        self.nb.add(f, text="🏷 Partiyalar (lot)")
        y = ttk.Frame(f)
        y.pack(side="top", fill="x", pady=4)
        self.p_lbl = ttk.Label(y, text="Hamma tovar", font=("Arial", 10, "bold"), wraplength=880)
        self.p_lbl.pack(side="left")
        self.p_hammasi = ttk.Button(y, text="Hammasini ko'rsatish", command=lambda: self._partiya_filtr(None))
        self.tugagan = tk.BooleanVar(value=False)
        ttk.Checkbutton(y, text="Tugaganlari ham", variable=self.tugagan, command=self._chiz).pack(side="right")
        t = ttk.Frame(f)
        t.pack(side="bottom", fill="x", pady=5)
        for rang, nom in (("kulrang", "tugagan"), ("qizil", "muddati o'tgan"), ("sariq", f"{YAQIN_KUN} kun va kam qoldi"),
                          ("yashil", "muddati uzoq")):
            tk.Label(t, text=f" {nom} ", bg=RANG[rang], font=("Arial", 9)).pack(side="right", padx=(6, 0))
        if self.kiritadi:
            ttk.Button(t, text="🔓 Bugun ochildi",
                       command=lambda: self._partiya_bilan(self._ochildi)).pack(side="left")
            ttk.Button(t, text="📤 Shu lotdan chiqim", command=lambda: self._partiya_bilan(
                lambda p: ChiqimOyna(self, p))).pack(side="left", padx=6)
            ttk.Button(t, text="🔢 Sanash", command=lambda: self._partiya_bilan(
                lambda p: self.ruxsat(lambda: SanashOyna(self, p)))).pack(side="left")
        self.p_tv = self._jadval(f, (("nomi", "Tovar", 180), ("lot", "LOT", 85), ("srok", "Muddati", 80),
                                     ("holat", "Holat", 215), ("miqdor", "Kelgani", 65), ("qoldiq", "Qoldi", 65),
                                     ("birlik", "Birlik", 45), ("yetadi", "Yetadi", 90), ("ochilgan", "Ochilgan", 75),
                                     ("kelgan", "Kelgan sana", 85), ("narx", "1 tasi, so'm", 80),
                                     ("yetk", "Yetkazuvchi", 85)), "nomi")

    def _tarix_yasa(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="🕘 Harakatlar")
        ttk.Label(f, text="Oxirgi 500 ta yozuv", foreground="#777").pack(side="bottom", anchor="w", pady=3)
        self.h_tv = self._jadval(f, (("vaqt", "Vaqt", 125), ("tur", "Harakat", 125), ("nomi", "Tovar", 260),
                                     ("lot", "Lot", 100), ("miqdor", "Miqdor", 80), ("birlik", "Birlik", 55),
                                     ("order", "Buyurtma", 80), ("kim", "Kim", 120), ("sabab", "Izoh", 200)), "nomi")

    def _sarf_yasa(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text="🔗 Tahlil sarfi")
        t = ttk.Frame(f)
        t.pack(side="bottom", fill="x", pady=5)
        self.yoq_b = None
        if self.kiritadi:
            ttk.Button(t, text="🔗 Reagentlarini belgilash", command=self._sarf_och).pack(side="left")
            self.yoq_b = tk.Button(t, text="▶ Avtomatik chiqimni yoqish", bg="#2e7d32", fg="white",
                                   font=("Arial", 10, "bold"), command=lambda: self.ruxsat(self._yoqish))
        self.ulanmagan = tk.BooleanVar(value=False)
        ttk.Checkbutton(t, text="Faqat ulanmaganlari", variable=self.ulanmagan, command=self._chiz).pack(side="right")
        ustun = [("nomi", "Tahlil", 260), ("sarf", "Bitta tahlilga ketadi", 430), ("yetadi", "Nechta tahlilga yetadi", 140)]
        self.pulli = self.admin             # tannarx va farq — faqat admin / boshliqqa
        if self.pulli:
            ustun += [("narx", "Narxi", 90), ("miqdor", "Tannarxi", 90), ("qiymat", "Farqi", 90)]
        self.s_tv = self._jadval(f, ustun, "sarf")
        if self.kiritadi:
            self.s_tv.bind("<Double-1>", lambda _e: self._sarf_och())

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
                if not self.yuklandi:       # «Ombor bo'sh» deb aldamasin: ro'yxat o'qilmagan, xolos
                    self.xulosa_l.config(text="❌ Ombor ro'yxati yuklanmadi. «🔄 Yangilash (F5)» ni bosing.", fg="#c00000")
                return self.past.config(text="❌ " + m, fg="#c00000")
            self.yuklandi = True
            self.tovarlar, self.partiyalar, self.harakatlar = j["tovarlar"], j["partiyalar"], j["harakatlar"]
            self.xodimlar, self.kodlar = j["xodimlar"], j["kodlar"]
            self.tahlillar, self.retseptlar = j["tahlillar"], j["retseptlar"]
            b = self.boshlandi = j["boshlanish"]
            m = (f"Avtomatik chiqim {b:%d.%m.%Y %H:%M} dan yoqilgan" if b else
                 "Avtomatik chiqim hali yoqilmagan: bemor tahlillari ombordan yechilmaydi")
            if j["hisob_xato"]:
                m = f"⚠ {j['hisob_xato']} ta buyurtma sarfi hisoblanmadi, keyingi yangilashda qayta uriniladi. " + m
            self.past.config(fg="#c00000" if j["hisob_xato"] else "#555", text=m)
            if self.kiritadi:
                nomlar = {o._nom_kalit(t["nomi"]) for t in self.tovarlar}
                hamma = {k for ks in self.kodlar.values() for k in map(o.kod_kaliti, ks)}
                yoq = [e for e in o.TANISH if e["qadoqda"] and o._nom_kalit(e["nomi"]) not in nomlar
                       and not hamma.intersection(e["kodlar"])]
                self.tanish_b.pack(side="left") if yoq else self.tanish_b.pack_forget()
                self.yoq_b.pack_forget() if b else self.yoq_b.pack(side="left", padx=8)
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

    def _kod_boyicha(self, s):
        """Qidiruvdagi matn (yoki skaner qilingan kod) qaysi tovarlarning shtrix-kodiga mos."""
        toza, a = o._kod_toza(s).lower(), o.kod_ajrat(s)
        if len(toza) < 4:
            return set()
        return {tid for tid, ks in self.kodlar.items()
                if any(toza in k.lower() or (a and o.kod_kaliti(k) == a["kalit"]) for k in ks)}

    def _skanerlangan(self, tovar_id=None):
        """Qidiruvda turgan zavod kodi (ichida lot yoki muddat bor) — Kirim oynasi shundan to'ladi.
        tovar_id berilsa — faqat kod shu tovarniki bo'lsa."""
        s = self.izla.get().strip()
        a = o.kod_ajrat(s)
        if not a or not (a["lot"] or a["srok"]) or (tovar_id and tovar_id not in self._kod_boyicha(s)):
            return None
        return s

    def _izlangan(self, topilgan):
        """Tepadagi xulosa: bitta tovar topilsa yoki qutisi skaner qilinsa — shu tovar haqida hammasi."""
        s = self.izla.get().strip()
        if not self.yuklandi:
            return                          # «Yuklanmoqda…» yoki yuklash xatosi turadi
        a = o.kod_ajrat(s)
        if s and len(topilgan) == 1:
            t = topilgan[0]
            ps = [p for p in self.partiyalar if p["tovar_id"] == t["id"]]
            matn = lot_xulosa(t, ps)
            if a and a["lot"] and ps:
                shu = [p for p in ps if o.lot_mos(p["lot"], a["lot"])]
                matn += f"\nSkaner qilingan LOT {a['lot']}: " + (
                    f"qoldi {son(sum((p['qoldiq'] for p in shu), o.NOL))} {t['birlik']}, {partiya_holati(shu[0])[0].lower()}."
                    if shu else "hali kirim qilinmagan.")
            return self.xulosa_l.config(text=matn, fg="#1f4e79")
        if s and not topilgan and (a or (len(s) >= 8 and s.isdigit())):
            return self.xulosa_l.config(fg="#b35900", text="Bu shtrix-kod omborda hali yo'q." + (
                " «📥 Kirim (skaner)» ni bosib, shu qutini skaner qiling." if self.kiritadi else ""))
        self.xulosa_l.config(fg="#1f4e79", text=xulosa(self.tovarlar) if self.tovarlar else
                             "Ombor bo'sh." + (" «📥 Kirim» ni bosib, birinchi qutini skaner qiling."
                                               if self.kiritadi else ""))

    def _chiz(self):
        kodi = self._kod_boyicha(self.izla.get())
        lotlar, reja = {}, {}
        for p in self.partiyalar:
            lotlar.setdefault(p["tovar_id"], []).append(p)
        for t in self.tovarlar:
            if not rasxodniymi(t):
                reja.update(o.lot_rejasi(t, lotlar.get(t["id"], [])))
        topilgan = []
        s = self.izla.get().strip().lower()
        mos = lambda *m: not s or any(s in str(x or "").lower() for x in m)
        q, r = [], []
        for t in sorted(self.tovarlar, key=lambda t: t["kirimsiz"]):    # omborda bori tepada
            holat, rang = tovar_holati(t)
            if rasxodniymi(t):
                if t["id"] in kodi or mos(t["nomi"]):
                    topilgan.append(t)
                    hozir = t["qoldiq"] if t["taxminiy"] is None else t["taxminiy"]
                    r.append((t["id"], (
                        t["nomi"], "" if t["kirimsiz"] else qutilab(hozir, t),
                        ASOS_NOMI[t["asos"]], rasx_sarfi(t) or
                        ("" if t["kirimsiz"] or t["tugagan"] else "keyingi sanashda chiqadi"), sana(t["tugash"]),
                        sana(t["boshi"]), "" if t["kirimsiz"] else qutilab(t["qoldiq"], t),
                        holat), rang))
                continue
            if (t["id"] in kodi or mos(t["nomi"], t["ishlab_chiqaruvchi"])) and (
                    rang in ("qizil", "sariq") or not self.faqat.get()):
                topilgan.append(t)
                bor = [p for p in lotlar.get(t["id"], []) if int(p["id"]) in reja]
                boshqa = len({p["lot"] for p in bor} - {bor[0]["lot"]}) if bor else 0
                lot = (bor[0]["lot"] or "—") + (f"  (yana {boshqa} ta)" if boshqa else "") if bor else ""
                q.append((t["id"], (t["nomi"], TUR_NOMI.get(t["turi"], t["turi"]), son(t["qoldiq"]), t["birlik"],
                                    son(t["min_qoldiq"]), sana(t["eng_yaqin"]), lot, tugash_matni(t),
                                    son(round(t["qiymat"])), holat), rang))
        self._toldir(self.q_tv, q)
        self._toldir(self.r_tv, r)
        self.nb.tab(self.q_sahifa, text=f"🧪 Reagent va testlar ({len(q)})")
        self.nb.tab(self.r_sahifa, text=f"🧤 Rasxodniylar ({len(r)})")
        q = []
        bittasi = self._partiya_tovari or (kodi and len(topilgan) == 1)     # bitta tovarda tugagan lotlar ham ko'rinadi
        for p in sorted(self.partiyalar, key=lambda p: p["qoldiq"] <= 0):
            if (self._partiya_tovari and p["tovar_id"] != self._partiya_tovari) or not (p["tovar_id"] in kodi or mos(
                    p["nomi"], p["lot"], p["yetkazuvchi"], p["faktura"])):
                continue
            if p["qoldiq"] <= 0 and not (self.tugagan.get() or bittasi):
                continue
            x = reja.get(int(p["id"]), {})
            holat, rang = partiya_holati(p, reja=x)
            q.append((p["id"], (p["nomi"], p["lot"] or "", sana(p["srok"]), holat, son(p["boshlangich"]), son(p["qoldiq"]),
                                p["birlik"], f"≈ {sana(x['yetadi'])}" if x.get("yetadi") else "", sana(p["ochilgan_sana"]),
                                sana(p["kelgan_sana"]), son(p["birlik_narx"]), p["yetkazuvchi"] or ""), rang))
        self._toldir(self.p_tv, q)
        self._toldir(self.h_tv, [(h["id"], (
            vaqt(h["sana"]), HARAKAT_NOMI.get(h["tur"], h["tur"]), h["nomi"],
            h["lot"] or ("" if h["partiya_id"] else "partiyasiz"),
            ("+" if o._d(h["miqdor"]) > 0 else "") + son(h["miqdor"]), h["birlik"], h["order_id"] or "",
            h["kim"] or "", h["sabab"] or ""), "" if h["partiya_id"] else "sariq")
            for h in self.harakatlar if h["tovar_id"] in kodi or mos(h["nomi"], h["lot"], h["order_id"], h["kim"])])
        q = []
        for a in o.tahlil_sarfi(self.tahlillar, self.retseptlar, self.tovarlar):
            matn = sarf_matni(a["sarf"])
            if not mos(a["nomi"], matn) or (a["sarf"] and self.ulanmagan.get()):
                continue
            y = a["yetadi"]
            q.append((a["id"], (a["nomi"], matn or "—", "" if y is None else y, son(a["narxi"]),
                                "" if a["tannarx"] is None else son(round(a["tannarx"])),
                                "" if a["tannarx"] is None else son(round(a["narxi"] - a["tannarx"])))[:6 if self.pulli else 3],
                      "" if y is None or y > 20 else "qizil" if y <= 0 else "sariq"))
        self._toldir(self.s_tv, q)
        t = next((t for t in self.tovarlar if t["id"] == self._partiya_tovari), None)
        self.p_lbl.config(text=lot_xulosa(t, lotlar.get(t["id"], [])) if t else "Hamma tovar")
        if kodi and len(topilgan) == 1:     # skaner qilindi: qatori belgilanib tursin («Partiyalari», «Kirim» uchun)
            tv = self.r_tv if rasxodniymi(topilgan[0]) else self.q_tv
            tv.selection_set(str(topilgan[0]["id"]))
        self._izlangan(topilgan)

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

    def _yangi_tovar(self, bosh=False, turi=None):
        """Pasport saqlangach shu tovarning kirimi darhol ochiladi: lotsiz va qoldiqsiz qolib ketmasin.
        Rasxodniyda qoldiq shu oynaning o'zida yoziladi, kirim so'ralmaydi."""
        def tayyor(tid):
            if d.rasx():
                self.nb.select(self.r_sahifa)
            elif d.bosh.get():
                self._yangi_tovar(True)
            else:
                KirimOyna(self, tid, d.kod)
        d = TovarOyna(self, bosh=bosh, tayyor=tayyor, turi=turi)
        return d

    def _sarf_och(self):
        self._bilan(self.s_tv, self.tahlillar, lambda a: self.ruxsat(lambda: SarfOyna(self, a)), "tahlilni")

    def _ochirish(self, t):
        qol = t["qoldiq"] + t["otgan_qoldiq"]
        if qol > 0:
            return messagebox.showwarning(
                "Tovarni o'chirish", f"{t['nomi']}: omborda {son(qol)} {t['birlik']} bor, shuning uchun o'chmaydi.\n\n"
                "Avval «🧮» sanash oynasida «Tugadi» ni bosing, keyin o'chiring.", parent=self.win)
        m = f"«{t['nomi']}» ro'yxatdan o'chirilsinmi?\n\n" + (
            "Unda kirim-chiqim yo'q, butunlay o'chadi." if t["kirimsiz"] else
            "Ro'yxatdan yo'qoladi, eski kirim-chiqim tarixi saqlanadi.")
        nomlar = [a["nomi"] for a in self.tahlillar if t["id"] in self.retseptlar.get(a["id"], {})]
        if nomlar:
            m += ("\n\nShu tahlilga ulangan, ulanishi ham uziladi:\n• " + "\n• ".join(nomlar[:8])
                  + ("\n…" if len(nomlar) > 8 else ""))
        if self.kodlar.get(t["id"]):
            m += "\n\nShtrix-kodi ham o'chadi."
        if not messagebox.askyesno("Tovarni o'chirish", m, icon="warning", default="no", parent=self.win):
            return

        def bitdi(_j, xato):
            if xato:
                return messagebox.showerror("Ombor", xato_matni(xato), parent=self.win)
            _toast(f"O'chirildi: {t['nomi']}", self.win)
            self.ol()
        self.yoz(lambda cur: o.tovar_ochir(cur, t["id"], kim=self.kim), bitdi)

    def _tanish_qosh(self):
        if not messagebox.askyesno(
                "Tanish reagentlar", "Suratlar va fakturalardagi reagentlar, ekspress testlar va siydik poloskasi "
                "ro'yxatga qo'shiladi va tahliliga ulanadi. Qoldiq yozilmaydi: uni kirimda kiritasiz. Borlari "
                "o'zgarmaydi.\n\nQo'shilsinmi?", parent=self.win):
            return

        def bitdi(j, xato):
            if xato:
                return messagebox.showerror("Ombor", xato_matni(xato), parent=self.win)
            _toast(f"{j[0]} ta tovar qo'shildi, {j[1]} tasi tahlilga ulandi", self.win)
            self.ol()
        self.yoz(lambda cur: o.tanish_qosh(cur, kim=self.kim), bitdi)

    def _yoqish(self):
        if not self.retseptlar:
            return messagebox.showinfo("Avtomatik chiqim", "Avval tahlillarga reagent ulang: hozir hech qaysi tahlil "
                                       "ulanmagan.", parent=self.win)
        if not messagebox.askyesno(
                "Avtomatik chiqimni yoqish", f"{len(self.retseptlar)} ta tahlilga reagent ulangan.\n\nShu daqiqadan "
                "keyingi buyurtmalarda reagent ombordan o'zi yechiladi. Oldingi buyurtmalar yechilmaydi. Bu oynadan "
                "qayta o'chirib bo'lmaydi.\n\nQoldiqlar to'g'ri kiritilgan bo'lsa, yoqing. Yoqilsinmi?",
                icon="warning", default="no", parent=self.win):
            return

        def bitdi(_j, xato):
            if xato:
                return messagebox.showerror("Ombor", xato_matni(xato), parent=self.win)
            self.ol()
        self.yoz(o.boshla, bitdi)

    def _tahrir(self, t):
        self.oqi(lambda cur: o.tovar_kodlari(cur, t["id"]),
                 lambda kodlar, xato: TovarOyna(self, t, kodlar=kodlar or ()))

    def _partiyalariga(self):
        self._tovar_bilan(lambda t: (self._partiya_filtr(t), self.nb.select(self.p_sahifa)))

    def _partiya_filtr(self, t):
        self._partiya_tovari = t["id"] if t else None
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

# -*- coding: utf-8 -*-
r"""
Analizator oynalaridagi "Bemorlar Ro'yxati" uchun QIDIRUV va SARALASH.

NEGA (2026-12-11): Bioximiya oynasida 42 ta bemor ichidan laborant «Ziyoyev
G'ofir»ni topa olmadi — u ro'yxatning eng pastida, «Ziyayev Gofur» deb turgan
edi. Gematologiya oynasida qidiruv bor edi, Bioximiya va Siydikda yo'q edi.

Qidiruv:
  • raqam yozilsa — ID bo'yicha (istalgan bo'lagi: 8188);
  • 1–2 harf — shu harf bilan BOSHLANADIGAN ism/familiya (z → Ziyayev);
  • 3+ harf — ism ichida; kirill/lotin va apostrof farqsiz;
  • aniq mos kelmasa — o'xshash yozilganlari (Ziyoyev → Ziyayev).
Saralash: ustun sarlavhasi bosiladi — o'sish → kamayish → asl tartib.

Qatorlar O'CHIRILMAYDI, faqat yashiriladi (Treeview.detach). Shuning uchun:
  • ro'yxatni qayta yuklashdan OLDIN `tozala(tree)`, KEYIN `qolla(tree)`;
  • hamma bemorni ko'rib chiqadigan kod (kritik natija signali) get_children()
    emas, `hamma_qatorlar(tree)` ishlatsin — filtr signalni yashirmasin.
"""
import difflib
import re
import tkinter as tk
from tkinter import ttk

KUTISH_MS = 200          # yozib bo'lguncha kutish
OXSHASH_CHEGARA = 0.75   # «ziyoyev» ~ «ziyayev» = 0.86


# ── Moslik qoidasi (oynasiz, sinovda alohida tekshiriladi) ───────────────────
def _norm(s):
    from hematology_window import normalize_name   # aylanma import — lazy
    return normalize_name(s)


def _sozlar(s):
    return [w for w in (_norm(x) for x in str(s or "").split()) if w]


def mos(matn, ism, idlar=()):
    """Qidiruv matni shu bemorga aniq mosmi."""
    matn = (matn or "").strip()
    if not matn:
        return True
    raqam = re.sub(r"\s+", "", matn)
    if any(raqam.lower() in str(i or "").lower() for i in idlar):
        return True
    qidirilgan = _sozlar(matn)
    if not qidirilgan:
        return False
    bor = _sozlar(ism)
    yaxlit = "".join(bor)
    if len("".join(qidirilgan)) > 2 and "".join(qidirilgan) in yaxlit:
        return True
    return all(
        any(w.startswith(q) for w in bor) if len(q) <= 2 else any(q in w for w in bor)
        for q in qidirilgan)


def oxshash(matn, ism):
    """Yozilishi biroz farq qiladigan ism (Ziyoyev G'ofir ~ Ziyayev Gofur)."""
    qidirilgan, bor = _sozlar(matn), _sozlar(ism)
    if not bor or sum(map(len, qidirilgan)) < 4 or any(w.isdigit() for w in qidirilgan):
        return False

    def yaqin(q):
        for w in bor:
            # hali oxirigacha yozilmagan so'z ham topilsin: boshlanishi solishtiriladi
            for nomzod in (w, w[:len(q)]):
                if difflib.SequenceMatcher(None, q, nomzod).ratio() >= OXSHASH_CHEGARA:
                    return True
        return False
    return all(yaqin(q) for q in qidirilgan)


# ── Saralash kalitlari ───────────────────────────────────────────────────────
def _sana_kalit(v):
    m = re.match(r"(\d{2})\.(\d{2})\.(\d{4})\D*(.*)", str(v))
    return f"{m.group(3)}{m.group(2)}{m.group(1)}{m.group(4)}" if m else ""


def _son_kalit(v):
    m = re.search(r"\d+", str(v))
    return f"{int(m.group()):012d}" if m else ""


_KALIT = {"sana": _sana_kalit, "son": _son_kalit, "ism": _norm, "matn": lambda v: str(v)}


class RoyxatQidiruv:
    """ustunlar: {ustun: turi}, turi — 'ism' | 'id' | 'sana' | 'son' | 'matn'.
    'ism' va 'id' ustunlarida qidiriladi, hammasi bo'yicha saralanadi."""

    def __init__(self, tree, ustunlar):
        self.tree, self.ustunlar = tree, ustunlar
        self._hamma = list(tree.get_children())
        self._saralash = None            # (ustun, teskari) yoki None = asl tartib
        self._after = None
        self._sarlavha = {u: tree.heading(u, "text") for u in ustunlar}

        bar = ttk.Frame(tree.master)
        bar.pack(side=tk.TOP, fill=tk.X, pady=(0, 4), before=tree)
        ttk.Label(bar, text="Qidirish (ID / ism):").pack(side=tk.LEFT)
        self.var = tk.StringVar(master=tree)
        self.entry = ttk.Entry(bar, textvariable=self.var, width=24, font=("Arial", 11))
        self.entry.pack(side=tk.LEFT, padx=4)
        ttk.Button(bar, text="Tozalash", width=9, command=self.bekor).pack(side=tk.LEFT)
        self.holat = ttk.Label(bar, text="")
        self.holat.pack(side=tk.LEFT, padx=8)

        for u in ustunlar:
            tree.heading(u, command=lambda c=u: self.saralash(c))
        self.var.trace_add("write", self._yozildi)
        self.entry.bind("<Return>", self._birinchisini_tanla)
        self.entry.bind("<Down>", self._birinchisini_tanla)
        self.entry.bind("<Escape>", lambda e: (self.bekor(), "break")[1])
        tree.winfo_toplevel().bind("<Control-f>", self._fokus, add="+")
        tree.bind("<Destroy>", self._yopildi, add="+")
        tree._royxat_qidiruv = self

    # ── Hodisalar ────────────────────────────────────────────────────────────
    def _fokus(self, _e=None):
        self.entry.focus_set()
        self.entry.select_range(0, tk.END)
        return "break"

    def _yozildi(self, *_):
        self._bekor_after()
        self._after = self.tree.after(KUTISH_MS, self._yozib_boldi)

    def _yozib_boldi(self):
        self._after = None
        self.qolla()
        self.tree.yview_moveto(0)

    def _bekor_after(self):
        if self._after:
            try:
                self.tree.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None

    def _yopildi(self, _e=None):
        self._bekor_after()

    def bekor(self):
        self.var.set("")
        self._bekor_after()
        self.qolla()
        tanlangan = self.tree.selection()
        if tanlangan:
            self.tree.see(tanlangan[0])

    def _birinchisini_tanla(self, _e=None):
        """Enter (yoki shtrix-skaner): topilgan birinchi bemorni tanlaydi."""
        self._bekor_after()
        self.qolla()
        korinadi = self.tree.get_children()
        if korinadi and self.var.get().strip():
            self.tree.selection_set(korinadi[0])
            self.tree.focus(korinadi[0])
            self.tree.see(korinadi[0])
        self.entry.select_range(0, tk.END)     # keyingi yozuv/skan ustiga yozilsin
        return "break"

    def saralash(self, ustun):
        # Sana va № — avval kattasi (eng yangisi), ism va ID — avval kichigi
        teskari = self.ustunlar[ustun] in ("sana", "son")
        if self._saralash is None or self._saralash[0] != ustun:
            self._saralash = (ustun, teskari)
        elif self._saralash[1] == teskari:
            self._saralash = (ustun, not teskari)
        else:
            self._saralash = None
        for u, matn in self._sarlavha.items():
            belgi = ""
            if self._saralash and self._saralash[0] == u:
                belgi = " ▼" if self._saralash[1] else " ▲"
            self.tree.heading(u, text=matn + belgi)
        self.qolla()
        self.tree.yview_moveto(0)

    # ── Ro'yxat ──────────────────────────────────────────────────────────────
    def hamma(self):
        return [i for i in self._hamma if self.tree.exists(i)]

    def _qiymatlar(self, iid, *turlar):
        return [self.tree.set(iid, u) for u, t in self.ustunlar.items() if t in turlar]

    def qolla(self):
        """Joriy qidiruv va saralashni ro'yxatga qo'llash."""
        t, matn = self.tree, self.var.get().strip()
        hamma = self._hamma = self.hamma()
        korinadi, izoh = hamma, ""
        if matn:
            def ism(i):
                return " ".join(self._qiymatlar(i, "ism"))
            korinadi = [i for i in hamma if mos(matn, ism(i), self._qiymatlar(i, "id"))]
            if not korinadi:
                korinadi = [i for i in hamma if oxshash(matn, ism(i))]
                izoh = "o'xshash: " if korinadi else ""
        if self._saralash:
            ustun, teskari = self._saralash
            kalit = _KALIT.get(self.ustunlar[ustun], _KALIT["matn"])
            korinadi = sorted(korinadi, key=lambda i: kalit(t.set(i, ustun)), reverse=teskari)

        bor = set(korinadi)
        yashirin = [i for i in hamma if i not in bor]
        # Ko'rinmay qolgan bemor TANLANGAN holda qolmasin: «Natijani qo'shish» yoki
        # «o'chirish» ko'rinmayotgan odamga tegib ketardi.
        tanlangan = [i for i in t.selection() if i not in bor]
        if tanlangan:
            t.selection_remove(*tanlangan)
        if yashirin:
            t.detach(*yashirin)
        if list(t.get_children()) != korinadi:
            for n, i in enumerate(korinadi):
                t.move(i, "", n)

        if not matn:
            self.holat.config(text="")
        elif korinadi:
            self.holat.config(text=f"{izoh}{len(korinadi)} / {len(hamma)}", foreground="#006600")
        else:
            self.holat.config(text="Topilmadi — sanani ham tekshiring", foreground="#c00000")

    def tozala(self):
        """Qayta yuklashdan oldin: yashirin qatorlar ham butunlay o'chsin."""
        qolgan = self.hamma()
        if qolgan:
            self.tree.delete(*qolgan)
        self._hamma = []

    def yuklandi(self):
        """Qayta yuklashdan keyin: yangi asl tartib + joriy qidiruv/saralash."""
        self._hamma = list(self.tree.get_children())
        self.qolla()


# ── Oynalar chaqiradigan funksiyalar (qidiruv ulanmagan bo'lsa — jim) ────────
def ulash(tree, ustunlar):
    return RoyxatQidiruv(tree, ustunlar)


def _olish(tree):
    return getattr(tree, "_royxat_qidiruv", None)


def tozala(tree):
    q = _olish(tree)
    if q:
        q.tozala()


def qolla(tree):
    q = _olish(tree)
    if q:
        q.yuklandi()


def hamma_qatorlar(tree):
    q = _olish(tree)
    return q.hamma() if q else list(tree.get_children())

"""
Maxsus blanka jadvallari (Nechiporenko, Spermogramma, Najas, Urologik surtma, GTT ...)
— qator nomi va normasini laboratoriyaga moslash.

Bu jadvallarning qatorlari va normalari ilgari funksiya ichida qattiq yozilgan edi.
Endi monoblok_dastur har jadval standart qatorlarini shu modulda ro'yxatga oladi
(royxat), render paytida esa moslash() sozlamadagi nom/norma/tartib/ko'rinishni
qo'llaydi. Bo'sh qiymat = standart.

Saqlanadi: bazada (markaziy_sozlama, kalit "maxsus_jadvallar"):
  {jadval: {"qatorlar": [{kod, nom, normalar: [..], korsat}]}}
"""

import json
import re

KALIT = "maxsus_jadvallar"
KORSAT = {"auto": "Doim", "yashirin": "Yashirin"}
REESTR = {}            # jadval -> {nomi, qatorlar, nom_i, kalit_i, norma_i, norma_nomlari, son_i}
_KESH = {"mtime": None, "cfg": None}
SAQLANGACH = []        # saqlangandan keyin chaqiriladi: fn(sozlama)


def royxat(jadval, nomi, qatorlar, nom_i=0, kalit_i=1, norma_i=(), norma_nomlari=(), son_i=None,
           strelka_i=()):
    """Jadvalni standart qatorlari bilan ro'yxatga olish (modul yuklanganda).
    norma_i — tuple ichidagi norma matni indekslari; son_i — {norma_i: chegara_soni_i}
    (Nechiporenko: norma matni o'zgarsa rang chegarasi ham undagi sondan olinadi);
    strelka_i — ↑/↓ shu norma matnidagi oraliqdan hisoblanadigan indekslar (GTT, pepsinogen) —
    «Normani o'zgartirish» oynasida oraliq tushunarli yozilgani tekshiriladi."""
    REESTR[jadval] = {"nomi": nomi, "qatorlar": list(qatorlar), "nom_i": nom_i, "kalit_i": kalit_i,
                      "norma_i": tuple(norma_i), "norma_nomlari": tuple(norma_nomlari) or
                      tuple("Norma" for _ in norma_i), "son_i": dict(son_i or {}),
                      "strelka_i": tuple(strelka_i)}


def _toza(raw) -> dict:
    out = {}
    if not isinstance(raw, dict):
        return out
    for j, v in raw.items():
        if not isinstance(v, dict) or not isinstance(v.get("qatorlar"), list):
            continue
        qs = []
        for q in v["qatorlar"]:
            if not isinstance(q, dict) or not str(q.get("kod") or "").strip():
                continue
            qs.append({"kod": str(q["kod"]).strip(), "nom": str(q.get("nom") or "").strip(),
                       "normalar": [str(x or "").strip() for x in (q.get("normalar") or [])],
                       "korsat": q.get("korsat") if q.get("korsat") in KORSAT else "auto"})
        out[str(j)] = {"qatorlar": qs}
    return out


def sozlama(force=False) -> dict:
    import markaziy_sozlama as _ms
    return _ms.modul_sozlama(KALIT, _toza, _KESH, force)


def saqla(s: dict) -> bool:
    import markaziy_sozlama as _ms
    ok = _ms.modul_saqla(KALIT, _toza, s, _KESH)
    for fn in SAQLANGACH if ok else ():
        try:
            fn(s)
        except Exception as e:
            print(f"[OGOHLANTIRISH] maxsus_jadval saqlangach: {e}")
    return ok


def _son(matn):
    m = re.search(r"\d+(?:[.,]\d+)?", str(matn or ""))
    if not m:
        return None
    x = float(m.group(0).replace(",", "."))
    return int(x) if x == int(x) else x


def moslash(jadval, qatorlar, s: dict = None):
    """Koddagi standart qatorlar → sozlamaga moslangan ro'yxat (tartib, nom, norma, ko'rinish).
    Sozlama yo'q / xato bo'lsa — qatorlar o'zgarishsiz."""
    try:
        r = REESTR.get(jadval)
        cfg = (s if s is not None else sozlama()).get(jadval)
        if not r or not cfg:
            return list(qatorlar)
        ki, ni = r["kalit_i"], r["nom_i"]
        std = {q[ki]: q for q in qatorlar}
        out, bor = [], set()
        for c in cfg["qatorlar"]:
            q = std.get(c["kod"])
            if q is None:
                continue
            bor.add(c["kod"])
            if c.get("korsat") == "yashirin":
                continue
            q = list(q)
            if c.get("nom"):
                q[ni] = c["nom"]
            for j, idx in enumerate(r["norma_i"]):
                if j < len(c.get("normalar") or []) and c["normalar"][j]:
                    q[idx] = c["normalar"][j]
                    si = r["son_i"].get(idx)
                    if si is not None and _son(q[idx]) is not None:
                        q[si] = _son(q[idx])
            out.append(tuple(q))
        out += [q for q in qatorlar if q[ki] not in bor]   # sozlamadan keyin qo'shilgan standart qator
        return out
    except Exception as e:
        print(f"[OGOHLANTIRISH] maxsus_jadval.moslash({jadval}): {e}")
        return list(qatorlar)


def normalar(jadval, s: dict = None) -> dict:
    """{kalit: [norma, ...]} — hozir amaldagi normalar (sozlama, bo'sh bo'lsa standart).
    Blankada yashirilgan qatorlar ham kiradi: natija oynasida ular ham ko'rinadi."""
    r = REESTR[jadval]
    out = {q[r["kalit_i"]]: [str(q[i]) for i in r["norma_i"]] for q in r["qatorlar"]}
    try:
        for c in ((s if s is not None else sozlama()).get(jadval) or {}).get("qatorlar", []):
            for j, n in enumerate(c.get("normalar") or []):
                if n and j < len(out.get(c["kod"], ())):
                    out[c["kod"]][j] = n
    except Exception as e:
        print(f"[OGOHLANTIRISH] maxsus_jadval.normalar({jadval}): {e}")
    return out


def norma_qoy(s: dict, jadval, yangi: dict) -> dict:
    """Sozlamaga yangi normalarni qo'yadi: {kalit: [norma, ...]}. Nom, tartib, ko'rinish va
    boshqa jadvallar o'zgarmaydi. Bo'sh yoki standart bilan bir xil norma — «» (standart)."""
    n = len(REESTR[jadval]["norma_i"])
    qs = []
    for q in _jadval_qatorlari(jadval, s):
        y = yangi.get(q["kod"])
        qs.append({"kod": q["kod"], "nom": q["nom"], "korsat": q["korsat"], "normalar": [
            q[f"norma{k}"] if y is None else
            ("" if str(y[k]).strip() in ("", q[f"std{k}"].strip()) else str(y[k]).strip())
            for k in range(n)]})
    out = dict(s)
    out[jadval] = {"qatorlar": qs}
    return out


def norma_xatosi(jadval, yangi: dict) -> str:
    """Saqlashdan oldin: rang/strelka chegarasi normadagi sondan olinadigan jadvallarda
    norma tushunarli yozilganmi. Xato matni yoki «»."""
    from pepsinogen_talqin import chegara
    r = REESTR[jadval]
    nomlar = {q[r["kalit_i"]]: str(q[r["nom_i"]]).replace("\n", " ") for q in r["qatorlar"]}
    for kod, qs in yangi.items():
        for j, idx in enumerate(r["norma_i"]):
            n = str(qs[j]).strip()
            if not n:
                continue
            if idx in r["son_i"] and _son(n) is None:
                return f"«{nomlar.get(kod, kod)}»: normada son yo'q («{n}»). Masalan: 4000 gacha"
            if idx in r["strelka_i"]:
                lo, hi = chegara(n)
                if (lo is None and hi is None) or (lo is not None and hi is not None and lo >= hi):
                    return (f"«{nomlar.get(kod, kod)}»: norma tushunarsiz («{n}»).\n"
                            "Shunday yozing: 3,2-6,1  yoki  <9,4  yoki  >3")
    return ""


def norma_oyna(parent, jadvallar, on_saved=None):
    """«✏ Normani o'zgartirish» — natija oynasidan ochiladigan kichik oyna: faqat shu
    tahlilning normalari. Nom, tartib va yashirish — Tizim Sozlamalari → Maxsus jadvallar."""
    import tkinter as tk
    from tkinter import ttk, messagebox

    win = tk.Toplevel(parent)
    win.title("Normani o'zgartirish — " + ", ".join(REESTR[j]["nomi"] for j in jadvallar))
    win.transient(parent)
    ttk.Label(win, foreground="#555", justify=tk.LEFT, wraplength=620, text=(
        "Yozilgan norma natija oynasida ham, blankada ham chiqadi (hamma kompyuterda). "
        "Bo'sh qoldirilsa — standart norma.")).pack(fill=tk.X, padx=14, pady=(10, 4))

    bot = ttk.Frame(win)                 # avval tugmalar — kichik ekranda ham ko'rinib tursin
    bot.pack(side=tk.BOTTOM, fill=tk.X, padx=14, pady=10)
    orta = ttk.Frame(win)
    orta.pack(fill=tk.BOTH, expand=True)
    cv = tk.Canvas(orta, highlightthickness=0, borderwidth=0)
    sb = ttk.Scrollbar(orta, orient=tk.VERTICAL, command=cv.yview)
    cv.configure(yscrollcommand=sb.set)
    cv.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    tana = ttk.Frame(cv)
    _w = cv.create_window((0, 0), window=tana, anchor="nw")
    cv.bind("<Configure>", lambda e: cv.itemconfig(_w, width=e.width))

    s = sozlama(force=True)
    maydonlar = {}                       # (jadval, kalit) -> [StringVar, ...]
    birinchi = None
    for j in jadvallar:
        r = REESTR[j]
        if len(jadvallar) > 1:
            ttk.Label(tana, text=r["nomi"], font=("Arial", 10, "bold")).pack(anchor=tk.W, padx=14, pady=(6, 0))
        f = ttk.Frame(tana, padding=(14, 4))
        f.pack(fill=tk.BOTH, expand=True)
        for c, t in enumerate(("Ko'rsatkich",) + r["norma_nomlari"] + ("Standart",)):
            ttk.Label(f, text=t, font=("Arial", 9, "bold")).grid(row=0, column=c, sticky=tk.W, padx=4, pady=2)
        hozir = normalar(j, s)
        for i, q in enumerate(_jadval_qatorlari(j, s), start=1):
            ttk.Label(f, text=q["nom"] or q["standart"], wraplength=260, justify=tk.LEFT).grid(
                row=i, column=0, sticky=tk.W, padx=4, pady=2)
            vs = maydonlar[(j, q["kod"])] = []
            for k, idx in enumerate(r["norma_i"]):
                v = tk.StringVar(win, value=hozir[q["kod"]][k])
                vs.append(v)
                e = ttk.Entry(f, textvariable=v, font=("Arial", 10),
                              width=12 if r["norma_nomlari"][k] == "Birlik" else 24)
                e.grid(row=i, column=1 + k, sticky=tk.EW, padx=4, pady=2)
                birinchi = birinchi or e
            ttk.Label(f, text=" / ".join(q[f"std{k}"] for k in range(len(r["norma_i"]))),
                      foreground="#777").grid(row=i, column=1 + len(r["norma_i"]), sticky=tk.W, padx=4)
        for k in range(len(r["norma_i"])):
            f.columnconfigure(1 + k, weight=1)

    tana.update_idletasks()
    _bal, _eng = tana.winfo_reqheight(), win.winfo_screenheight() - 260
    cv.configure(width=tana.winfo_reqwidth(), height=min(_bal, _eng), scrollregion=(0, 0, 0, _bal))
    if _bal > _eng:
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        win.bind("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))

    def _yop():
        win.destroy()
        try:
            if _ushlagan is not None and str(_ushlagan) == str(parent):
                parent.grab_set()        # natija oynasi yana oldinda va modal
            parent.focus_set()
        except Exception:
            pass

    def _saqla():
        yangi = {}
        for (j, kod), vs in maydonlar.items():
            yangi.setdefault(j, {})[kod] = [v.get().strip() for v in vs]
        for j, y in yangi.items():
            x = norma_xatosi(j, y)
            if x:
                messagebox.showwarning("Norma", x, parent=win)
                return
        s2 = sozlama(force=True)         # boshqa kompyuterda o'zgargan bo'lsa — ustidan yozilmasin
        for j, y in yangi.items():
            s2 = norma_qoy(s2, j, y)
        if not saqla(s2):
            messagebox.showerror("Xato", "Norma saqlanmadi — bazaga ulanishni tekshiring.", parent=win)
            return
        _yop()
        if on_saved:
            on_saved()

    def _standart():
        for (j, kod), vs in maydonlar.items():
            std = next(q for q in _jadval_qatorlari(j, {}) if q["kod"] == kod)
            for k, v in enumerate(vs):
                v.set(std[f"std{k}"])

    tk.Button(bot, text="💾 Saqlash", command=_saqla, bg="#2E7D32", fg="white",
              font=("Arial", 10, "bold"), padx=16, pady=4, cursor="hand2").pack(side=tk.RIGHT, padx=4)
    ttk.Button(bot, text="Bekor qilish", command=_yop).pack(side=tk.RIGHT, padx=4)
    ttk.Button(bot, text="↺ Standart", command=_standart).pack(side=tk.LEFT, padx=4)
    win.protocol("WM_DELETE_WINDOW", _yop)
    win.bind("<Return>", lambda e: _saqla())
    win.bind("<Escape>", lambda e: _yop())
    try:
        _ushlagan = win.grab_current()   # asosiy oynadan ochilsa — None (u «ushlab» qolmasin)
    except Exception:
        _ushlagan = None
    try:
        win.grab_set()
        if birinchi is not None:
            birinchi.focus_set()
    except Exception:
        pass
    win.maydonlar, win.saqla_fn = maydonlar, _saqla      # sinov uchun
    return win


# ─────────────────────────────────────────────────────────────────────────────
#  SOZLASH OYNASI
# ─────────────────────────────────────────────────────────────────────────────
def _jadval_qatorlari(jadval, s):
    """UI uchun: [{kod, standart, nom, norma0.., korsat}] (sozlama tartibida)."""
    r = REESTR[jadval]
    ki, ni = r["kalit_i"], r["nom_i"]
    cfg = {c["kod"]: c for c in (s.get(jadval) or {}).get("qatorlar", [])}
    tartib = [c["kod"] for c in (s.get(jadval) or {}).get("qatorlar", [])]
    std = {q[ki]: q for q in r["qatorlar"]}
    kodlar = [k for k in tartib if k in std] + [q[ki] for q in r["qatorlar"] if q[ki] not in tartib]
    out = []
    for k in kodlar:
        q, c = std[k], cfg.get(k, {})
        d = {"kod": k, "standart": str(q[ni]).replace("\n", " "), "nom": c.get("nom", ""),
             "korsat": c.get("korsat", "auto")}
        for j, idx in enumerate(r["norma_i"]):
            norm = (c.get("normalar") or [])
            d[f"norma{j}"] = norm[j] if j < len(norm) else ""
            d[f"std{j}"] = str(q[idx])
        out.append(d)
    return out


def ochish_oyna(parent):
    import tkinter as tk
    from tkinter import ttk, messagebox
    from blanka_qator_ui import QatorJadvali

    if not REESTR:
        messagebox.showinfo("Maxsus jadvallar", "Ro'yxatga olingan jadval yo'q.", parent=parent)
        return None
    s = json.loads(json.dumps(sozlama(force=True)))

    win = tk.Toplevel(parent)
    win.title("📋 Maxsus jadvallar — nomlar va normalar")
    win.geometry("1120x640")
    win.minsize(900, 500)
    win.transient(parent)
    try:
        win.grab_set()
    except Exception:
        pass
    ttk.Label(win, foreground="#555", justify=tk.LEFT, wraplength=1080, text=(
        "Har varaqda bitta jadval. «Blankadagi nomi» va «Norma» bo'sh bo'lsa — standart (qavsdagi). "
        "Ikki marta bosing — tahrirlash; ▲/▼ — tartib; Bo'sh joy — yashirish. Nechiporenkoda "
        "norma matnidagi son (masalan «4000 gacha») rang chegarasi ham bo'ladi.")).pack(fill=tk.X, padx=10, pady=(8, 4))
    nb = ttk.Notebook(win)
    nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

    jadvallar = {}
    for j, r in REESTR.items():
        f = ttk.Frame(nb, padding=6)
        nb.add(f, text=f"  {r['nomi']}  ")
        qs = _jadval_qatorlari(j, s)
        std_qs = _jadval_qatorlari(j, {})
        maydon = [("kod", "Kalit", 90, False), ("standart", "Standart nomi", 260, False),
                  ("nom", "Blankadagi nomi", 240, False)]
        for k, nn in enumerate(r["norma_nomlari"]):
            maydon.append((f"norma{k}", f"{nn} (bo'sh = standart)", 170, False))

        def _toza_q(q, _qs=std_qs):
            base = next((x for x in _qs if x["kod"] == q.get("kod")), {})
            d = dict(base)
            d.update({k: (str(v).strip() if isinstance(v, str) else v) for k, v in q.items()
                      if k in ("nom", "korsat") or k.startswith("norma")})
            d["korsat"] = d.get("korsat") if d.get("korsat") in KORSAT else "auto"
            return d

        yordam = "Standart normalar: " + "; ".join(
            f"{q['standart'][:30]} = " + " / ".join(q.get(f"std{k}", "") for k in range(len(r["norma_i"])))
            for q in std_qs[:6]) if r["norma_i"] else ""
        jadvallar[j] = QatorJadvali(f, qs, std_qs, maydon, KORSAT, _toza_q,
                                    faqat_oqish=("standart",), yangi_qator=False, yordam=yordam)

    def _yig():
        out = {}
        for j, jad in jadvallar.items():
            n = len(REESTR[j]["norma_i"])
            out[j] = {"qatorlar": [{"kod": q["kod"], "nom": q.get("nom", ""), "korsat": q.get("korsat", "auto"),
                                    "normalar": [q.get(f"norma{k}", "") for k in range(n)]}
                                   for q in jad.qatorlar]}
        return out

    def _saqla():
        if saqla(_yig()):
            messagebox.showinfo("Saqlandi", "[OK] Maxsus jadvallar sozlamasi saqlandi.", parent=win)
            win.destroy()
        else:
            messagebox.showerror("Xato", "Saqlab bo'lmadi!", parent=win)

    def _standart():
        if messagebox.askyesno("Standart", "Barcha jadvallar standartga qaytarilsinmi?", parent=win):
            for jad in jadvallar.values():
                jad.standartga()

    bot = ttk.Frame(win)
    bot.pack(fill=tk.X, padx=8, pady=8)
    tk.Button(bot, text="💾 Saqlash", command=_saqla, bg="#2E7D32", fg="white",
              font=("Arial", 10, "bold"), padx=16, pady=4, cursor="hand2").pack(side=tk.RIGHT, padx=4)
    ttk.Button(bot, text="Bekor qilish", command=win.destroy).pack(side=tk.RIGHT, padx=4)
    ttk.Button(bot, text="↺ Standart", command=_standart).pack(side=tk.RIGHT, padx=4)
    win.bind("<Escape>", lambda e: win.destroy())
    return win

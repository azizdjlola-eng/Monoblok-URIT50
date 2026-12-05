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


# ─── Texnik xato matnini odamga tushunarli qilish ──────────────────────────
# 2026-12-05 (egasi): ~230 joyda xato oynasi Python / MySQL matnini to'g'ridan-
# to'g'ri ko'rsatadi («2003 (HY000): Can't connect…», «[Errno 13] Permission
# denied»). Har birini qo'lda qayta yozish o'rniga, xato oynasi ochilishidan
# oldin matn shu yerda taniladi: tepada — nima bo'ldi va nima qilish kerak,
# pastda — asl texnik matn (administrator uchun, o'chirilmaydi).
# Tanilmagan matn o'zgarmaydi. Tartib muhim: aniqrog'i oldinda.
import re as _re

_I = _re.I
_XATO_QOIDALARI = [
    # Analizator porti — Errno 13 / 2 dan OLDIN (ular ham shu matnda bo'ladi)
    (_re.compile(r"could not open port|SerialException|\bCOM\d+\b.*(denied|отказано|не удается)", _I),
     "Analizator porti (COM) ochilmadi.",
     "Port boshqa dasturda band bo'lishi mumkin (ikkinchi nusxa yoki servis), "
     "yoki kabel ulanmagan. Dasturni yopib qayta oching, kabelni tekshiring."),
    # MySQL — aloqa
    (_re.compile(r"\b(2003|2005|2006|2013|2055)\b[^\n]{0,12}\(HY000\)|Can't connect to MySQL|"
                 r"Lost connection to MySQL|MySQL server has gone away|MySQL Connection not available", _I),
     "Baza (server kompyuter) bilan aloqa yo'q yoki uzildi.",
     "Server kompyuter yoqilganini va tarmoq (kabel / Wi-Fi) ishlayotganini "
     "tekshiring, keyin qayta urinib ko'ring."),
    (_re.compile(r"\b1045\b.*Access denied|Access denied for user", _I),
     "Bazaga kirish rad etildi (login yoki parol mos emas).",
     "Dasturni qayta oching. Takrorlansa — administratorga xabar bering."),
    (_re.compile(r"\b1040\b|Too many connections", _I),
     "Baza ulanishlar bilan to'lib qolgan.",
     "Bir daqiqadan keyin qayta urinib ko'ring; takrorlansa server kompyuterni qayta yoqing."),
    (_re.compile(r"\b(1205|1213)\b|Lock wait timeout|Deadlock found", _I),
     "Baza band: boshqa kompyuter shu yozuv bilan ishlayapti.",
     "Bir necha soniyadan keyin qayta urinib ko'ring."),
    (_re.compile(r"\b1062\b|Duplicate entry", _I),
     "Bunday yozuv bazada allaqachon bor (takroriy).",
     "Ro'yxatni yangilang — ehtimol u allaqachon saqlangan."),
    (_re.compile(r"\b1451\b|Cannot delete or update a parent row", _I),
     "Bu yozuvga boshqa ma'lumotlar bog'langan — o'chirib yoki o'zgartirib bo'lmaydi.",
     "Avval unga bog'liq yozuvlarni (buyurtma, natija, to'lov) ko'rib chiqing."),
    (_re.compile(r"\b1452\b|Cannot add or update a child row", _I),
     "Bog'langan yozuv (bemor, tahlil yoki vrach) bazada topilmadi.",
     "Ro'yxatni yangilang — u boshqa kompyuterda o'chirilgan bo'lishi mumkin."),
    (_re.compile(r"\b(1054|1146)\b|Unknown column|Table '[^']*' doesn't exist", _I),
     "Baza tuzilmasi dastur versiyasiga mos emas.",
     "Dasturni yangilash kerak (yoki asosiy kompyuterda dasturni bir marta oching). "
     "Administratorga xabar bering."),
    (_re.compile(r"\b1406\b|Data too long", _I),
     "Kiritilgan matn juda uzun.",
     "Matnni qisqartirib, qayta saqlang."),
    (_re.compile(r"\b1048\b|cannot be null", _I),
     "Majburiy maydon bo'sh qolgan.",
     "Barcha majburiy maydonlarni to'ldiring."),
    (_re.compile(r"\b(1366|1292|1265)\b|Incorrect (integer|decimal|date|datetime|double) value|"
                 r"Data truncated", _I),
     "Maydonlardan biriga noto'g'ri qiymat kiritilgan (raqam yoki sana).",
     "Raqam va sanalarni tekshiring."),
    # Fayllar
    (_re.compile(r"WinError 32|being used by another process|занят другим процессом", _I),
     "Fayl boshqa dasturda ochiq.",
     "Faylni (masalan Excel yoki Word'da) yoping va qayta urinib ko'ring."),
    (_re.compile(r"Errno 13|WinError 5\b|Permission denied|Отказано в доступе", _I),
     "Faylga yozishga ruxsat yo'q.",
     "Fayl boshqa dasturda ochiq bo'lishi mumkin — yoping. Yoki boshqa papkaga saqlang "
     "(masalan «Hujjatlar»)."),
    (_re.compile(r"Errno 28|No space left|недостаточно места", _I),
     "Diskda joy qolmagan.",
     "Keraksiz fayllarni o'chiring yoki boshqa diskka saqlang."),
    (_re.compile(r"Errno 2\b|WinError [23]\b|No such file or directory|Не удается найти", _I),
     "Fayl yoki papka topilmadi.",
     "Fayl o'chirilgan yoki ko'chirilgan bo'lishi mumkin; tarmoq diski ulanganini tekshiring."),
    # Printer
    (_re.compile(r"\(1801,|OpenPrinter|StartDocPrinter|Invalid printer name|имя принтера", _I),
     "Printer topilmadi yoki ishlamayapti.",
     "Printer yoqilganini va Sozlamalarda to'g'ri printer tanlanganini tekshiring."),
    # Word / Excel (COM)
    (_re.compile(r"com_error|\(-21474\d+|Word\.Application|Excel\.Application", _I),
     "Word / Excel bilan ishlashda xato.",
     "Word / Excel'dagi ochiq oynalarni (ayniqsa so'rov oynalarini) yoping va qayta urinib ko'ring."),
    # Internet / server
    (_re.compile(r"getaddrinfo failed|NameResolutionError|Name or service not known|"
                 r"Temporary failure in name resolution", _I),
     "Internet yo'q (server manzili topilmadi).",
     "Internet ulanganini tekshiring va qayta urinib ko'ring."),
    (_re.compile(r"SSLError|SSL: |CERTIFICATE_VERIFY_FAILED", _I),
     "Xavfsiz ulanish (SSL) xatosi.",
     "Kompyuter sana va vaqti to'g'riligini tekshiring, keyin qayta urinib ko'ring."),
    (_re.compile(r"Max retries exceeded|Failed to establish a new connection|NewConnectionError|"
                 r"Connection refused|ConnectionRefused|WinError 1006[015]|ConnectionResetError|"
                 r"RemoteDisconnected|Connection aborted|ConnectionError", _I),
     "Server yoki internet bilan aloqa yo'q.",
     "Internet / tarmoq ulanganini tekshiring va qayta urinib ko'ring."),
    (_re.compile(r"timed out|ReadTimeout|ConnectTimeout|TimeoutError", _I),
     "Javob kelmadi (kutish vaqti tugadi).",
     "Tarmoq sekin yoki server band — birozdan keyin qayta urinib ko'ring."),
    # Dastur fayllari
    (_re.compile(r"No module named|DLL load failed|cannot import name", _I),
     "Dastur fayli yetishmayapti yoki buzilgan.",
     "Dasturni yangilash yoki qayta o'rnatish kerak. Administratorga xabar bering."),
    (_re.compile(r"Expecting value|JSONDecodeError|Unterminated string|Expecting property name", _I),
     "Fayl yoki server javobi buzilgan (o'qib bo'lmadi).",
     "Qayta urinib ko'ring. Takrorlansa — administratorga xabar bering."),
    # Kiritilgan raqam
    (_re.compile(r"invalid literal for int|could not convert string to float|InvalidOperation", _I),
     "Raqam kutilgan joyda boshqa belgi bor.",
     "Kiritilgan raqamlarni tekshiring (faqat raqam, harf va belgilarsiz)."),
    # Dastur ichidagi xato — foydalanuvchi aybdor emas
    (_re.compile(r"'NoneType' object|object has no attribute|list index out of range|"
                 r"is not subscriptable|unsupported operand|positional argument|"
                 r"required positional|referenced before assignment|name '[^']+' is not defined|"
                 r"invalid command name|application has been destroyed|bad window path|"
                 r"tuple index out of range|object is not callable|object is not iterable|"
                 r"(^|:\s*)(?-i:'[a-z_][a-z0-9_.]*')\s*$", _I),   # oxirgisi — KeyError ('fish')
     "Dastur ichki xatosi — bu sizning xatoingiz emas.",
     "Shu oynani rasmga olib, administratorga yuboring. Oynani yopib, qayta urinib ko'rish mumkin."),
]
_TEXNIK_BELGI = "Texnik ma'lumot (administrator uchun):"


def odamcha_xato(matn):
    """Texnik xato matnini tanisa — tushunarli matn qaytaradi, aks holda None.

    Natija:  <amal> (asl matnning boshi, masalan «To'lovni saqlashda xato»)
             <nima bo'ldi>
             Nima qilish: <maslahat>

             Texnik ma'lumot (administrator uchun): <asl texnik qism>
    """
    if not isinstance(matn, str) or not matn.strip() or _TEXNIK_BELGI in matn:
        return None
    for rx, nima, maslahat in _XATO_QOIDALARI:
        m = rx.search(matn)
        if not m:
            continue
        # Amal (boshi): birinchi qator texnik qismsiz bo'lsa — butun qator,
        # aks holda birinchi «: » gacha. Texnik moslik boshida bo'lsa — yo'q.
        birinchi = matn.split("\n", 1)[0]
        if m.start() >= len(birinchi):
            boshi = birinchi
        else:
            i = birinchi.find(": ")
            boshi = birinchi[:i] if 0 < i <= m.start() else ""
        boshi = boshi.strip().rstrip(":").strip()
        if any(ch in boshi for ch in "([={_\\"):
            boshi = ""       # «HTTPConnectionPool(host=…)» — bu amal emas, texnik qism
        texnik = matn[len(boshi):].lstrip(" :\n") if boshi else matn.strip()
        if len(texnik) > 600:
            texnik = texnik[:600] + " …"
        qism = []
        if boshi and len(boshi) <= 160:
            qism.append(boshi if boshi.endswith((".", "!", "?")) else boshi + ".")
        elif boshi:
            texnik = matn.strip()[:600]
        qism += [nima, "Nima qilish: " + maslahat, "", _TEXNIK_BELGI, texnik]
        return "\n".join(qism)
    return None


_ODAMCHA_FUNKSIYALAR = ("showerror", "showwarning", "askyesno", "askokcancel",
                        "askretrycancel", "askyesnocancel")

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

    Xato / ogohlantirish / so'rov oynalarida texnik matn tanilsa —
    odamcha_xato() bilan tushunarli matn qo'shiladi (asl matn pastda qoladi).
    """
    global _TUZATILGAN
    if _TUZATILGAN:
        return
    from tkinter import messagebox as _mb
    for nom in _FUNKSIYALAR:
        asl = getattr(_mb, nom, None)
        if asl is None:
            continue

        def _oram(*a, _asl=asl, _nom=nom, **kw):
            if _nom in _ODAMCHA_FUNKSIYALAR:
                try:
                    if len(a) > 1:
                        y = odamcha_xato(a[1])
                        if y:
                            a = (a[0], y) + tuple(a[2:])
                    elif isinstance(kw.get("message"), str):
                        y = odamcha_xato(kw["message"])
                        if y:
                            kw["message"] = y
                except Exception:
                    pass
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

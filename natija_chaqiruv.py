# -*- coding: utf-8 -*-
r"""
Registratsiya → Natija (monoblok) oynasini CHAQIRISH: bemor ochilgan holda.

MUAMMO: filialda hamshira bemorga natija blankasini berishi kerak. Registratsiya
oynasida blanka chiqaradigan joy YO'Q, Natija oynasida esa hammasi bor — blanka
yaratish, saqlash, nazorat signallari, chop etish. Hamshira Natija dasturini
alohida ochib, bemorni QAYTA qidirib o'tirishi vaqt oladi.

YECHIM (egasi g'oyasi, 2026-08-15): registratsiya ro'yxatidan «Natija chiqarish»
bosiladi → Natija oynasi O'SHA BEMOR ochilgan holda oldinga chiqadi. Hamshira
odatdagidek chop etadi va X bilan yopadi. Ya'ni mavjud oyna QAYTA ISHLATILADI,
uning funksiyalari nusxalanmaydi.

NEGA FAYL ORQALI (port/soket emas):
  • internetsiz va tarmoqsiz ishlaydi — filialda shart,
  • fayrvol so'ramaydi, port band bo'lmaydi,
  • ikkala dastur turli papkada (D:\ va G:\) va turli Python'da ishlaydi.
Umumiy joy `db_config.txt` bilan bir xil: %ProgramData%\AzizMedLine.

ISHLASH TARTIBI:
  registratsiya:  vaqt = soro_yoz(sample_id)
                  yurib_turibdimi() ? 2 soniya kutib qabul_qilindimi(vaqt) : dasturni ochadi
                  (tasdiq kelmasa ham dasturni ochadi)
  monoblok:       har 0,3 soniyada yurishni_belgila() + soro_oqi() — yangi so'rov
                  bo'lsa qabul_belgila(vaqt) va bemorni ochadi;
                  yopilishda yurishni_ochir()

⚠️ 2026-12-03 NOSOZLIK (egasi skrinshoti): Natija oynasi X bilan yopilgach
«ochiqman» belgisi 20 soniya yangi bo'lib turardi. Hamshira chop etib, yopib,
keyingi bemorni bossa — registratsiya «dastur ochiq» deb faqat yashil xabar
chiqarardi, oyna esa OCHILMASDI. Endi: (1) yopilishda belgi o'chiriladi,
(2) muddat 5 soniya, (3) eng muhimi — registratsiya belgiga ishonmaydi,
Natija so'rovni OLGANINI tasdiqlashini kutadi; tasdiq bo'lmasa o'zi ochadi.
"""

import json
import os
import time

# So'rov necha soniya "yangi" hisoblanadi. Eski so'rov dastur qayta
# ochilganda ishlab ketmasligi kerak — aks holda hamshira kechagi bemorni
# ko'rib hayron bo'lardi.
SORO_MUDDAT = 90

# Monoblok tirikligi shu muddat ichida belgilansa — ishlab turibdi deymiz.
# Belgi har 0,3 soniyada yoziladi; 5 soniya — og'ir so'rov paytida ham yetadi.
# (Ilgari 20 edi — yopilgan dastur 20 soniya "ochiq" ko'rinib turardi.)
YURISH_MUDDAT = 5

# Registratsiya Natija dasturidan "so'rovni oldim" tasdig'ini shuncha kutadi.
QABUL_KUTISH_MS = 2000


def _papka() -> str:
    pd = os.environ.get("ProgramData") or r"C:\ProgramData"
    yol = os.path.join(pd, "AzizMedLine")
    os.makedirs(yol, exist_ok=True)
    return yol


def _soro_yoli() -> str:
    return os.path.join(_papka(), "natija_soro.json")


def _yurish_yoli() -> str:
    return os.path.join(_papka(), "natija_yurib_turibdi.txt")


def _qabul_yoli() -> str:
    return os.path.join(_papka(), "natija_soro_qabul.txt")


# ─────────────────────────── registratsiya tomoni ────────────────────────────

def soro_yoz(sample_id: str) -> float:
    """Natija oynasida shu bemorni ochishni so'raydi.

    So'rov vaqtini qaytaradi (tasdiqni tekshirish uchun), yozilmasa 0.0.
    (0.0 ham, vaqt ham `if` da avvalgi True/False kabi ishlaydi.)"""
    sample_id = str(sample_id or "").strip()
    if not sample_id:
        return 0.0
    vaqt = time.time()
    try:
        with open(_soro_yoli(), "w", encoding="utf-8") as f:
            json.dump({"sample_id": sample_id, "vaqt": vaqt}, f)
        return vaqt
    except Exception:
        return 0.0


# Faqat BREND qismi: kirill yozuvida (ui_til) «Monoblok Dastur» tarjima
# qilinadi, brend esa yo'q. Bu boshlanma faqat Natija dasturida bor
# («AzizMedLine LIMS - Monoblok Dastur» / «… - Xatolik»).
NATIJA_OYNA_SARLAVHA = "AzizMedLine LIMS - "


def oyna_korinadimi() -> bool:
    """Natija dasturining asosiy oynasi ekranda (yoki yig'ilgan holda) bormi.

    Tasdiq kelmaganda ikkinchi nusxani ochish-ochmaslikni hal qiladi: oyna
    bor bo'lsa — dastur band (yoki eski versiya, tasdiq yozmaydi); u
    so'rovni baribir o'qiydi (so'rov SORO_MUDDAT davomida kuchda), shuning
    uchun ikkinchi nusxa OCHILMAYDI. Oyna yo'q bo'lsa — dastur yopilgan
    yoki ko'rinmas holda qolib ketgan: yangisini ochish kerak."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        topildi = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def _har_biri(hwnd, _lp):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if n <= 0:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value.startswith(NATIJA_OYNA_SARLAVHA):
                topildi.append(hwnd)
                return False
            return True

        user32.EnumWindows(_har_biri, 0)
        return bool(topildi)
    except Exception:
        return False


def qabul_qilindimi(vaqt: float) -> bool:
    """Natija dasturi shu `vaqt` dagi so'rovni olganini tasdiqladimi."""
    if not vaqt:
        return False
    try:
        with open(_qabul_yoli(), "r", encoding="utf-8") as f:
            qabul = float((f.read() or "0").strip())
        return qabul >= vaqt
    except Exception:
        return False


def yurib_turibdimi() -> bool:
    """Natija dasturi hozir ochiqmi (yurak urishi belgisiga qarab)."""
    try:
        with open(_yurish_yoli(), "r", encoding="utf-8") as f:
            oxirgi = float((f.read() or "0").strip())
        return (time.time() - oxirgi) < YURISH_MUDDAT
    except Exception:
        return False


# ─────────────────────────── monoblok (Natija) tomoni ────────────────────────

def yurishni_belgila():
    """«Men ochiqman» — registratsiya shunga qarab dasturni qayta ochmaydi."""
    try:
        with open(_yurish_yoli(), "w", encoding="utf-8") as f:
            f.write(str(time.time()))
    except Exception:
        pass


def yurishni_ochir():
    """Dastur yopilmoqda — «ochiqman» belgisini darhol olib tashlaydi.

    Aks holda belgi YURISH_MUDDAT davomida yangi ko'rinib, registratsiya
    yopiq dasturni ochiq deb o'ylardi (2026-12-03 nosozligi)."""
    try:
        os.remove(_yurish_yoli())
    except Exception:
        pass


def qabul_belgila(vaqt: float):
    """«So'rovni oldim» — registratsiya shunda dasturni qayta ochmaydi."""
    try:
        with open(_qabul_yoli(), "w", encoding="utf-8") as f:
            f.write(repr(float(vaqt)))
    except Exception:
        pass


def soro_oqi(korilgan_vaqt: float = 0.0):
    """Yangi so'rov bo'lsa (sample_id, vaqt) qaytaradi, aks holda (None, korilgan_vaqt).

    `korilgan_vaqt` — oxirgi bajarilgan so'rov vaqti. Chaqiruvchi uni saqlab
    turadi, shuning uchun bitta so'rov IKKI MARTA bajarilmaydi.
    """
    try:
        with open(_soro_yoli(), "r", encoding="utf-8") as f:
            data = json.load(f)
        vaqt = float(data.get("vaqt") or 0)
        sid = str(data.get("sample_id") or "").strip()
    except Exception:
        return None, korilgan_vaqt

    if not sid or vaqt <= korilgan_vaqt:
        return None, korilgan_vaqt
    if (time.time() - vaqt) > SORO_MUDDAT:
        # Eskirgan so'rov — bajarmaymiz, lekin ko'rilgan deb belgilaymiz
        return None, vaqt
    return sid, vaqt

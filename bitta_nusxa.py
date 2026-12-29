# -*- coding: utf-8 -*-
"""Natija dasturi bir kompyuterda BITTA nusxada ishlaydi.

29.12.2026: Natija ikki marta ochilgan edi. Ikkala nusxa siydik xizmatini yoqib, COM4 ni
talashdi («Отказано в доступе»); bittasi yopilganda ikkinchisining xizmati ham o'chdi va
siydik natijalari 11:15 gacha kelmadi.

Ikkinchi marta ochilsa: ochiq oyna oldinga chiqadi, yangisi yopiladi. Eski nusxa yopilayotgan
bo'lsa (oynasi yo'q) — tugashi kutiladi va yangisi ochiladi. Shubhali holatda dastur OCHILADI.
"""
import os
import time

MUTEX = "Local\\AzizMedLine_Natija_dasturi"
KUTISH_S = 40          # oynasi ko'rinmayotgan nusxani kutish (yopilyapti yoki endi ochilyapti)

_mutex = None


def _pid_yoli() -> str:
    return os.path.join(os.environ.get("ProgramData") or r"C:\ProgramData", "AzizMedLine", "natija_pid.txt")


def _k32():
    import ctypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    return ctypes, k


def _ol(nom: str) -> bool:
    """Mutexni oladi. False — boshqa nusxa ishlab turibdi."""
    global _mutex
    ctypes, k = _k32()
    h = k.CreateMutexW(None, False, nom)
    xato = ctypes.get_last_error()
    if h and xato == 183:                # ERROR_ALREADY_EXISTS
        k.CloseHandle(h)
        return False
    _mutex = h
    return True


def _pid_yoz() -> None:
    try:
        with open(_pid_yoli(), "w", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except OSError:
        pass


def _oyna_top():
    """Ishlab turgan nusxaning ko'rinib turgan (yoki yig'ilgan) oynasi; topilmasa 0."""
    try:
        with open(_pid_yoli(), encoding="utf-8") as f:
            pid = int(f.read().strip())
    except (OSError, ValueError):
        return 0
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    topildi = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def har_biri(hwnd, _):
        p = wintypes.DWORD()
        u.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(wintypes.HWND(hwnd)):
            sinf = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(wintypes.HWND(hwnd), sinf, 64)
            if sinf.value == "TkTopLevel":
                topildi.append(hwnd)
        return True

    u.EnumWindows(har_biri, 0)
    return topildi[0] if topildi else 0      # birinchisi — eng ustidagi


def _oldinga(hwnd) -> None:
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    h = wintypes.HWND(hwnd)
    if u.IsIconic(h):
        u.ShowWindow(h, 9)               # SW_RESTORE
    u.SetForegroundWindow(h)


def _qotgan(hwnd) -> bool:
    import ctypes
    from ctypes import wintypes
    return bool(ctypes.windll.user32.IsHungAppWindow(wintypes.HWND(hwnd)))


def _yangisini_ochaymi() -> bool:
    import ctypes
    return ctypes.windll.user32.MessageBoxW(
        None, "Natija dasturi allaqachon ochiq, lekin javob bermayapti.\n\nYangisini ochaymi?",
        "AzizMedLine — Natija", 0x4 | 0x30 | 0x40000) == 6      # Ha/Yo'q, ogohlantirish, ustda


def ochsa_boladimi(nom=MUTEX, kutish=KUTISH_S, ol=_ol, oyna=_oyna_top, oldinga=_oldinga,
                   qotgan=_qotgan, sora=_yangisini_ochaymi, uxla=time.sleep) -> bool:
    """True — dastur ochilaversin. False — boshqa nusxa ochiq, uning oynasi oldinga chiqarildi."""
    if os.name != "nt":
        return True
    try:
        otgan = 0.0
        while not ol(nom):
            h = oyna()
            if h:
                if qotgan(h):
                    return sora()
                oldinga(h)
                return False
            if otgan >= kutish:
                return True
            uxla(0.3)
            otgan += 0.3
        _pid_yoz()
        return True
    except Exception as e:
        print(f"[OGOHLANTIRISH] bitta nusxa tekshiruvi: {e}")
        return True


def qoyib_yubor() -> None:
    """Dastur yopilayotganda: darhol qayta ochilsa kutib qolmasin."""
    global _mutex
    if _mutex:
        try:
            _k32()[1].CloseHandle(_mutex)
        except Exception:
            pass
        _mutex = None

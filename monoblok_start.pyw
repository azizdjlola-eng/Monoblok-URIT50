# -*- coding: utf-8 -*-
r"""Natija (Monoblok) dasturini konsol oynasisiz ishga tushiradi.

IKKI TUZATISH (2026-08-15):

1) Python yo'li QATTIQ YOZILMAYDI. Ilgari bu yerda
   `C:\Users\1111111111\...\python.exe` turardi — boshqa nomdagi
   foydalanuvchida fayl jimgina hech narsa qilmasdi.

2) CREATE_NO_WINDOW bilan bolaga konsol berilmaydi → `sys.stdout is None`
   bo'ladi va monoblokning birinchi print() i ("Monoblok Dastur ishga
   tushmoqda...") AttributeError bilan dasturni DARHOL o'ldiradi: oyna
   ochilmaydi, xato ham ko'rinmaydi. Shuning uchun chiqish DEVNULL ga
   yo'naltiriladi — sys.stdout haqiqiy bo'ladi, print() lar bemalol ishlaydi.
"""

import os
import subprocess
import sys

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monoblok_dastur.py")


def python_topish():
    """Bu kompyuterdagi python.exe. Topilmasa joriy interpretator."""
    yonidagi = os.path.join(os.path.dirname(sys.executable), "python.exe")
    nomzodlar = [yonidagi]
    lokal = os.environ.get("LOCALAPPDATA", "")
    if lokal:
        for v in ("Python313", "Python312", "Python311", "Python310"):
            nomzodlar.append(os.path.join(lokal, "Programs", "Python", v, "python.exe"))
    for yol in nomzodlar:
        if os.path.exists(yol):
            return yol
    return sys.executable


# 2026-12-04 (egasi: «uydagidek konsolsiz, ASUS'dagidek qora belgi bilan»):
# LIMS dagi Registratsiya tugmasi Natijani qanday ochsa, xuddi shunday —
#  * python.exe (pythonw EMAS) → qora belgi, tez; CREATE_NO_WINDOW → konsol
#    bor-u ko'rinmaydi;
#  * PYTHONIOENCODING=utf-8 SHART: ko'rinmas konsolda chiqish cp1251 bo'lib,
#    emoji'li print() «'charmap' codec» bilan Natijani yiqitardi (DEVNULL ham
#    shu kodlashda yoziladi);
#  * stdin=DEVNULL: fatal xatodagi input() ko'rinmas holda osib qo'ymasin;
#  * modul sifatida (runpy) — .pyc keshdan, ~1 s tezroq (registrator_oynasi
#    NATIJA_MODUL_ISHGA_TUSHIRUVCHI bilan bir xil).
ISHGA_TUSHIRUVCHI = (
    "import sys, runpy\n"
    "papka, yol, modul = sys.argv[1], sys.argv[2], sys.argv[3]\n"
    "sys.path.insert(0, papka)\n"
    "sys.argv = [yol]\n"
    "runpy.run_module(modul, run_name='__main__', alter_sys=True)\n"
)

papka = os.path.dirname(SCRIPT)
os.chdir(papka)
subprocess.Popen(
    [python_topish(), "-c", ISHGA_TUSHIRUVCHI, papka, SCRIPT, "monoblok_dastur"],
    cwd=papka,
    creationflags=subprocess.CREATE_NO_WINDOW,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    env=dict(os.environ, PYTHONIOENCODING="utf-8"),
)

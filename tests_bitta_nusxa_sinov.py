# -*- coding: utf-8 -*-
"""Sinov: Natija ikkinchi marta ochilmaydi; siydik xizmati o'chsa qayta yoqiladi (29.12.2026).
Haqiqiy dastur, port va baza ishlatilmaydi.

Ishga tushirish:  python -X utf8 tests_bitta_nusxa_sinov.py
"""
import ast
import logging
import os
import subprocess
import sys
import tempfile
import threading
import time

PAPKA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PAPKA)
import bitta_nusxa as bn    # noqa: E402

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    xato += haqiqiy != kutilgan
    print(("OK  " if haqiqiy == kutilgan else "XATO") + f"  {nom}: {haqiqiy!r}")


bn._pid_yoli = lambda: os.path.join(tempfile.gettempdir(), "natija_pid_sinov.txt")
NOM = f"Local\\AzizMedLine_sinov_{os.getpid()}"

# 1. Haqiqiy mutex: boshqa jarayon ushlab turganda
bola = subprocess.Popen(
    [sys.executable, "-c",
     f"import sys; sys.path.insert(0, {PAPKA!r}); import bitta_nusxa as b; print(b._ol({NOM!r}), flush=True); input()"],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
tekshir("birinchi nusxa mutexni oldi", bola.stdout.readline().strip(), "True")
chiqdi = []
tekshir("ikkinchi nusxa ochilmaydi",
        bn.ochsa_boladimi(NOM, oyna=lambda: 7, oldinga=chiqdi.append, qotgan=lambda h: False), False)
tekshir("ochiq oyna oldinga chiqdi", chiqdi, [7])
tekshir("qotgan oyna, «Ha»", bn.ochsa_boladimi(NOM, oyna=lambda: 7, qotgan=lambda h: True, sora=lambda: True), True)
tekshir("qotgan oyna, «Yo'q»", bn.ochsa_boladimi(NOM, oyna=lambda: 7, qotgan=lambda h: True, sora=lambda: False), False)
tekshir("oyna umuman chiqmadi — ochiladi", bn.ochsa_boladimi(NOM, kutish=0.6, oyna=lambda: 0), True)

# 2. Eski nusxa yopilyapti: tugashi kutiladi, keyin ochiladi
threading.Timer(1.0, lambda: bola.communicate("\n")).start()
t = time.time()
tekshir("yopilayotgan nusxadan keyin ochiladi", bn.ochsa_boladimi(NOM, kutish=20, oyna=lambda: 0), True)
tekshir("kutdi, lekin oxirigacha emas", 0.5 < time.time() - t < 10, True)
bn.qoyib_yubor()
tekshir("qo'yib yuborilgach yana olinadi", bn._ol(NOM), True)
bn.qoyib_yubor()

# 3. Haqiqiy Tk oynasi PID bo'yicha topiladi
import tkinter as tk    # noqa: E402
r = tk.Tk()
r.update()
bn._pid_yoz()
tekshir("ko'rinib turgan oyna topildi", bool(bn._oyna_top()), True)
r.withdraw()
r.update()
tekshir("yashirilgan (yopilayotgan) oyna topilmaydi", bool(bn._oyna_top()), False)
r.destroy()

# 4. Qorovul va yopilish — monoblok_dastur.py dagi haqiqiy kod
manba = open(os.path.join(PAPKA, "monoblok_dastur.py"), encoding="utf-8").read()
kerak = {"_urit_qorovul", "on_closing"}
muhit = {"threading": threading, "subprocess": subprocess, "BC20S_AVAILABLE": False,
         "BK280_AVAILABLE": False, "BK280_LIS_AVAILABLE": False}
for c in ast.parse(manba).body:
    if isinstance(c, ast.ClassDef):
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and f.name in kerak and f.name not in muhit \
                    and "urit_process" in ast.get_source_segment(manba, f):
                exec(compile(ast.Module([f], []), "monoblok", "exec"), muhit)
logging.disable(logging.CRITICAL)


class Root:
    def after(self, *a): pass
    def withdraw(self): pass
    def destroy(self): pass


class Ilova:
    def __init__(self, p, boshqa=False):
        self.root, self.urit_process, self._yopilyapti = Root(), p, False
        self.boshqa, self.yoqildi, self.hammasi = boshqa, 0, 0
    def _urit_qorovul(self): pass
    def verify_urit50_running(self): return self.boshqa
    def start_urit50_service(self): self.yoqildi += 1
    def stop_existing_urit50_processes(self): self.hammasi += 1


def uxlovchi():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


def qorovul(i):
    muhit["_urit_qorovul"](i)
    time.sleep(0.3)
    return i.yoqildi


olgan = uxlovchi()
olgan.kill()
olgan.wait()
tirik, begona = uxlovchi(), uxlovchi()
tekshir("xizmat tirik — tegilmaydi", qorovul(Ilova(tirik)), 0)
tekshir("xizmat o'chgan — qayta yoqiladi", qorovul(Ilova(olgan)), 1)
tekshir("boshqa xizmat ishlayapti — ikkinchisi yoqilmaydi", qorovul(Ilova(olgan, boshqa=True)), 0)
tekshir("sozlamada o'chiq (umuman yoqilmagan) — tegilmaydi", qorovul(Ilova(None)), 0)
i = Ilova(tirik)
import types    # noqa: E402
sys.modules["natija_chaqiruv"] = types.ModuleType("natija_chaqiruv")    # jonli «ochiqman» belgisiga tegmasin
muhit["on_closing"](i)
tekshir("yopilganda o'z xizmati to'xtadi", tirik.poll() is not None, True)
tekshir("begona xizmatga tegilmadi", (begona.poll(), i.hammasi), (None, 0))
i.urit_process = olgan
tekshir("yopilayotganda qayta yoqilmaydi", qorovul(i), 0)
begona.kill()

print("\nHAMMASI O'TDI" if not xato else f"\n{xato} ta XATO")
sys.exit(bool(xato))

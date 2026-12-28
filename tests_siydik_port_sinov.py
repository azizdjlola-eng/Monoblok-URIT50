# -*- coding: utf-8 -*-
"""Sinov: siydik analizatori kabeli boshqa USB uyaga tiqilsa port o'zi topiladi (28.12.2026).
Haqiqiy portlar ochilmaydi.

Ishga tushirish:  python -X utf8 tests_siydik_port_sinov.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import siydik_protokol as sp    # noqa: E402

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    xato += haqiqiy != kutilgan
    print(("OK  " if haqiqiy == kutilgan else "XATO") + f"  {nom}: {haqiqiy!r}")


COM1 = ("COM1", None)
CH5, CH6 = ("COM5", 0x4348), ("COM6", 0x1A86)
top = lambda portlar, band=(): sp.port_top("COM4", portlar, set(band))
tekshir("COM4 joyida - o'zi", top([COM1, ("COM4", 0x4348), CH5]), "COM4")
tekshir("kabel COM5 ga o'tgan", top([COM1, CH5]), "COM5")
tekshir("ikkita kabel - taxmin qilinmaydi", top([COM1, CH5, CH6]), "COM4")
tekshir("biri boshqa analizatorniki", top([COM1, CH5, CH6], ["COM6"]), "COM5")
tekshir("kabel ulanmagan", top([COM1]), "COM4")
tekshir("telefon/skaner porti olinmaydi", top([COM1, ("COM9", 0x04E8)]), "COM4")


class Soxta:
    def __init__(self, **k):
        self.k, self.is_open = k, True


jurnal = []
sp._portlar, sp._band_portlar, sp.serial.Serial = lambda: [COM1, CH5], set, Soxta
o = sp.BlockReader({"model": "urit50", "connection_type": "serial", "com_port": "COM4"}, log=jurnal.append)
o._open_serial()
tekshir("COM5 ochildi", o._ser.k["port"], "COM5")
tekshir("jurnalga yozildi", any("COM5 da topildi" in x for x in jurnal), True)
print(f"\n{'HAMMASI OTDI' if not xato else str(xato) + ' TA XATO'}")
sys.exit(1 if xato else 0)

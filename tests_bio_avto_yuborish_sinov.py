# -*- coding: utf-8 -*-
"""Sinov: BK-280 da «В реальном времени» o'chib qolganini sezish (28.12.2026).
Jonli portga, bazaga va holat fayllariga tegmaydi.

Ishga tushirish:  python -X utf8 tests_bio_avto_yuborish_sinov.py
"""
import os
import sys
import tempfile
import time

_TMP = tempfile.mkdtemp(prefix="bio_avto_")
os.environ["BIO_DATA_DIR"] = os.path.join(_TMP, "data")
os.environ["BIO_LOG_DIR"] = os.path.join(_TMP, "log")
os.environ["BIO_XIZMAT_SUFFIX"] = "_sinov_avto"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bio_protokol as bp       # noqa: E402
import bio_xizmat as bx         # noqa: E402
import bk280_listener as bl     # noqa: E402

xato = 0
jurnal = []
bl._log = jurnal.append
bl.get_order_by_sample_id = lambda sid: None
bp.lookup_order = lambda sid: None


def tekshir(nom, haqiqiy, kutilgan=True):
    global xato
    ok = haqiqiy == kutilgan
    xato += not ok
    print(("OK  " if ok else "XATO") + f"  {nom}" + ("" if ok else f": {haqiqiy!r} (kutilgan {kutilgan!r})"))


def natija(sid, model):
    bl._handle_result(
        f"MSH|^~\\&|BIOBASE|{model}|||20261228091206||ORU^R01|3|P|2.3.1||||0||ASCII|||\r"
        "PID|3||||Sinov Bemor|||O|||||||||||||||||||||||\r"
        f"OBR|3|{sid}|3|BIOBASE^{model}|N|20261228091206|20261228091206||||||||serum|1000|||\r"
        "OBX|0|NM|313|MOCHEVINA|4.4|mmol/L|1.7~8.3|N|||||4.4|20261228091206||1000||\r", lambda b: None, "hl7")
    time.sleep(0.02)


def sorov(sid):
    bl._avto_sorov(sid)
    time.sleep(0.02)


ochiq = lambda: bool(bl.get_status()["avto_yuborish_ochiq"])

natija("261228000001", "BK-280")
tekshir("so'ralmagan namuna qo'lda yuborilsa signal yo'q", ochiq(), False)
sorov("261228000002")
natija("261228000002", "BK-200")
natija("261228000002", "BK-280")
tekshir("avtomatik kelgan, keyin qo'lda qayta yuborilgan - signal yo'q", ochiq(), False)
sorov("261228000003")
natija("261228000003", "BK-280")
tekshir("so'ralgan, avtomatik kelmagan, qo'lda kelgan - signal", ochiq())
natija("261228000003", "BK-280")
tekshir("jurnalga bir marta yoziladi", sum("AVTO YUBORISH O'CHIQ" in x for x in jurnal), 1)
tekshir("tugma izohida ko'rinadi", "В реальном времени" in bx.holat_matni(dict(bl.get_status(), connected=True)))
natija("261228000003", "BK-200")
tekshir("birinchi avtomatik natijadan keyin o'chadi", ochiq(), False)
tekshir("izohdan ham ketadi", "В реальном времени" in bx.holat_matni(dict(bl.get_status(), connected=True)), False)
bl._cfg_live = dict(bl._cfg_live, model="mindray_bs")
sorov("261228000004")
natija("261228000004", "BK-280")
tekshir("boshqa analizatorga qo'llanmaydi", ochiq(), False)

print(f"\n{'HAMMASI OTDI' if not xato else str(xato) + ' TA XATO'}")
sys.exit(1 if xato else 0)

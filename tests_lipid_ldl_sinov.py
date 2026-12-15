# -*- coding: utf-8 -*-
"""Sinov: LDL Fridvald moslash (lipid_ldl_moslash) va yakka lipidlar ruscha nomi.

Ishga tushirish:  python tests_lipid_ldl_sinov.py
"""
import monoblok_dastur as m

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


f = m.lipid_ldl_moslash
# Blankadagi haqiqiy holat: TC 6.81, HDL 1.44, LDL 5.42, TG 2.10 -> 6.81-1.44-0.95 = 4.42
tekshir("oshgan LDL moslanadi", f(6.81, 1.44, 5.42, 2.10), 4.42)
# Moslangandan keyin yig'indi TC ga teng
_y = f(6.81, 1.44, 5.42, 2.10)
tekshir("yig'indi = TC", round(1.44 + _y + round(2.10 / 2.2, 2), 2), 6.81)
# Mos holat (1-rasm): 1.42 + 3.37 + 1.0 = 5.79 < 6.99 -> tegilmaydi
tekshir("mos lipidlar o'zgarmaydi", f(6.99, 1.42, 3.37, 2.2), None)
# Aynan teng -> tegilmaydi
tekshir("teng bo'lsa o'zgarmaydi", f(5.0, 1.0, 3.0, 2.2), None)
# Vergulli matn
tekshir("vergul bilan matn", f("6,81", "1,44", "5,42", "2,10"), 4.42)
# TG >= 4.5 -> formula ishonchsiz, tegilmaydi
tekshir("TG 4.5 dan yuqori", f(6.0, 1.0, 5.5, 5.0), None)
# Qiymat yetishmaydi
tekshir("HDL yo'q", f(6.81, "", 5.42, 2.10), None)
tekshir("TC yo'q", f(None, 1.44, 5.42, 2.10), None)
# Hisoblangan LDL manfiy chiqsa -> tegilmaydi
tekshir("manfiy natija", f(2.0, 1.8, 1.0, 2.0), None)

# Yakka lipidlar ruscha nomi (bio_blanka 'lipid' paneli a'zolari)
az = m._bb.panel_azolari('lipid')
kalitlar = {v: k for k, v in az.items()}
tekshir("TC ruscha", m._lipid_yakka_ruscha(kalitlar.get('tc')), "Общий холестерин")
tekshir("LDL ruscha", m._lipid_yakka_ruscha(kalitlar.get('ldl')), "Липопротеины низкой плотности (ЛПНП)")
tekshir("matnli id", m._lipid_yakka_ruscha(str(kalitlar.get('hdl'))), "Липопротеины высокой плотности (ЛПВП)")
tekshir("lipid emas", m._lipid_yakka_ruscha(41), None)
tekshir("id yo'q", m._lipid_yakka_ruscha(None), None)

print(f"\n{'HAMMASI OK' if not xato else str(xato) + ' ta XATO'}")
raise SystemExit(1 if xato else 0)

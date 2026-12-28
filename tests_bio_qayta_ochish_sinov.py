# -*- coding: utf-8 -*-
"""Sinov: LIS xizmati kodi yangilanganda analizator qayta ulanayotgan lahzada qayta ochilmasin
(28.12.2026 10:04 — «Подключить» bosilgach yangi ulanish uzilib qolgan).
monoblok_dastur.py dan faqat _bio_xizmat_nazorat olinadi, oyna ochilmaydi, xizmatga tegilmaydi.

Ishga tushirish:  python -X utf8 tests_bio_qayta_ochish_sinov.py
"""
import ast
import os
import sys
import types

ILDIZ = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(ILDIZ, "monoblok_dastur.py"), encoding="utf-8-sig") as f:
    daraxt = ast.parse(f.read())
fn = next(n for n in ast.walk(daraxt) if isinstance(n, ast.FunctionDef) and n.name == "_bio_xizmat_nazorat")

soat = [1000.0]
ochildi = []
holat = {"connected": False}
sys.modules["bio_xizmat"] = types.SimpleNamespace(
    kod_eskirganmi=lambda h: True, holat_oqi=lambda: dict(holat), ishlayaptimi=lambda: False,
    qayta_ishga_tushir=lambda: ochildi.append("qayta") or (True, "ok"),
    taminla=lambda: ochildi.append("ochish") or (True, "ok"))
muhit = {"time": types.SimpleNamespace(time=lambda: soat[0]),
         "threading": types.SimpleNamespace(Thread=lambda target, daemon: types.SimpleNamespace(start=target))}
exec(compile(ast.Module([fn], []), "nazorat", "exec"), muhit)
nazorat = muhit["_bio_xizmat_nazorat"]
xato = 0


def yangi():
    ochildi.clear()
    holat["connected"] = False
    return types.SimpleNamespace(_bio_qayta_ochildi=0.0, status_var=types.SimpleNamespace(set=lambda m: None),
                                 root=types.SimpleNamespace(after=lambda n, f: f()))


def qadam(o, tur, sek=5):
    soat[0] += sek
    nazorat(o, tur, {})


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    xato += haqiqiy != kutilgan
    print(("OK  " if haqiqiy == kutilgan else "XATO") + f"  {nom}: {haqiqiy!r}")


o = yangi()
for tur in ("ulangan", "ulanmagan", "ulangan", "ulangan", "ulanmagan", "ulangan"):
    qadam(o, tur)
tekshir("qayta ulanish lahzasida xizmat ochilmaydi", ochildi, [])
o = yangi()
for _ in range(11):
    qadam(o, "ulanmagan")
tekshir("50 s ulanmagan: hali kutadi", ochildi, [])
for _ in range(3):
    qadam(o, "ulanmagan")
tekshir("60 s dan keyin yangi kod bilan bir marta ochiladi", ochildi, ["qayta"])
o = yangi()
qadam(o, "ulanmagan")
holat["connected"] = True
qadam(o, "ulanmagan", 70)
tekshir("oxirgi lahzada ulanib qolsa uzilmaydi", ochildi, [])
o = yangi()
qadam(o, "ochiq")
tekshir("xizmat umuman ishlamasa darhol ochiladi", ochildi, ["ochish"])
print(f"\n{'HAMMASI OTDI' if not xato else str(xato) + ' TA XATO'}")
sys.exit(1 if xato else 0)

# -*- coding: utf-8 -*-
"""Sinov: yosh/jins jadvali normasi (norma_jadval.py, 2026-12-18).

Ishga tushirish:  python tests_norma_jadval_sinov.py
Bazaga ham, ProgramData ga ham yozmaydi (sof funksiyalar).
"""
import norma_jadval as nj

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


def kat(s):
    k = nj.kategoriya(s)
    return (k["turi"], k["birlik"], k["dan"], k["gacha"], k["jins"])


# ── Kategoriya tahlili ──────────────────────────────────────────────────────
tekshir("0 kun", kat("0 kun"), ("yosh", "kun", 0, 0, ""))
tekshir("2-5 kun", kat("2-5 kun"), ("yosh", "kun", 2, 5, ""))
tekshir("1-3 oy", kat("1-3 oy"), ("yosh", "oy", 1, 3, ""))
tekshir("<14 yosh", kat("<14 yosh"), ("yosh", "yosh", None, 13, ""))
tekshir("≥18 yosh Erkak", kat("≥18 yosh Erkak"), ("yosh", "yosh", 18, None, "Erkak"))
tekshir(">50 yosh Ayol", kat(">50 yosh Ayol"), ("yosh", "yosh", 51, None, "Ayol"))
tekshir("16< yosh", kat("16< yosh"), ("yosh", "yosh", 17, None, ""))
tekshir("12-17 (birliksiz)", kat("12-17"), ("yosh", "yosh", 12, 17, ""))
tekshir("14 yoshdan", kat("14 yoshdan"), ("yosh", "yosh", 14, None, ""))
tekshir("11 yoshgacha", kat("11 yoshgacha"), ("yosh", "yosh", None, 11, ""))
tekshir("Kattalar", kat("Kattalar"), ("kattalar", None, None, None, ""))
tekshir("Erkak", kat("Erkak"), ("jins", None, None, None, "Erkak"))
tekshir("Э (ruscha)", kat("Э"), ("jins", None, None, None, "Erkak"))
tekshir("ruscha 'года' ayol emas", nj.kategoriya("1-3 года")["jins"], "")
tekshir("Yangi tug'ilgan", kat("Yangi tug'ilgan"), ("yosh", "kun", 0, 28, ""))
tekshir("1-trimestr", kat("1-trimestr")[0], "boshqa")
tekshir("Follikulyar Ayol", kat("Follikulyar Ayol")[0], "boshqa")
tekshir("1 oy - 2 yosh", nj.kategoriya("1 oy - 2 yosh")["birlik"], "aralash")
tekshir("1-3 oy kunlarda", (nj.kategoriya("1-3 oy")["kun_dan"], nj.kategoriya("1-3 oy")["kun_gacha"]), (30, 120))

# ── Bilirubin: tanlash ──────────────────────────────────────────────────────
B = "0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205; Kattalar: 3.4-20.5"
tekshir("tug'ilgan kuni", nj.tanla(B, "Erkak", 0, 0), "24-149")
tekshir("1 kunlik", nj.tanla(B, "Ayol", 0, 1), "58-197")
tekshir("3 kunlik", nj.tanla(B, "Erkak", 0, 3), "26-205")
tekshir("5 kunlik", nj.tanla(B, "Erkak", 0, 5), "26-205")
tekshir("6 kunlik → kattalar", nj.tanla(B, "Erkak", 0, 6), "3.4-20.5")
tekshir("35 yosh", nj.tanla(B, "Ayol", 35, None), "3.4-20.5")
tekshir("oddiy norma", nj.tanla("3.4-20.5", "Erkak", 35, None), "3.4-20.5")
tekshir("yosh noma'lum → kattalar (eski holat)", nj.tanla(B, "Erkak", None, None), "3.4-20.5")
tekshir("yosh 0, kunlari noma'lum → tanlanmaydi", nj.tanla(B, "Erkak", 0, None), None)
tekshir("yosh 0, kunlari noma'lum, yil qatori bor", nj.tanla("<1 yosh: 1-2; Kattalar: 3-4", "Erkak", 0, None),
        "1-2")

# ── Blanka ko'rinishi: BILIRUBIN (kattaga oddiy, bolaga o'z qatori + kattalar) ─
def bk(*a):
    return nj.korinish(*a, True)


HAMMA = ["0 kun: 24-149", "1 kun: 58-197", "2-5 kun: 26-205", "Kattalar: 3.4-20.5"]
tekshir("bili katta: faqat raqami", bk(B, "Erkak", 35, 12800), [("3.4-20.5", False)])
tekshir("bili 3 kunlik: o'z qatori qalin + kattalar", bk(B, "Erkak", 0, 3),
        [("2-5 kun: 26-205", True), ("Kattalar: 3.4-20.5", False)])
tekshir("bili 10 yosh: oddiy kattalar normasi", bk(B, "Ayol", 10, None), [("3.4-20.5", False)])
tekshir("bili yosh noma'lum: hammasi, qalinsiz", bk(B, "", None, None), [(x, False) for x in HAMMA])
tekshir("bili yosh 0, kunlari noma'lum: hammasi, qalinsiz", bk(B, "Erkak", 0, None), [(x, False) for x in HAMMA])
tekshir("bili 18 yosh = katta", bk(B, "Erkak", 18, None), [("3.4-20.5", False)])
BL = "<14 yosh: 3-17; Kattalar: 3.4-20.5"
tekshir("bili lab normasi, 10 yosh", bk(BL, "Erkak", 10, None),
        [("<14 yosh: 3-17", True), ("Kattalar: 3.4-20.5", False)])
tekshir("bili lab normasi, 35 yosh", bk(BL, "Erkak", 35, None), [("3.4-20.5", False)])
tekshir("bilirubinmi", [nj.bilirubinmi(x) for x in ("Umumiy Bilirubin", "Билирубин общий", "IgE", None)],
        [True, True, False, False])

# ── Blanka ko'rinishi: QOLGAN HAMMA TAHLIL (yoshidan qat'i nazar hamma qatorlar) ─
A = "<14 yosh: 0-150; Kattalar: 0-200"
tekshir("ASLO 8 yosh", nj.tanla(A, "Erkak", 8, None), "0-150")
tekshir("ASLO 8 yosh blanka", nj.korinish(A, "Erkak", 8, None),
        [("<14 yosh: 0-150", True), ("Kattalar: 0-200", False)])
tekshir("ASLO 40 yosh blanka", nj.korinish(A, "Ayol", 40, None),
        [("<14 yosh: 0-150", False), ("Kattalar: 0-200", True)])
IGE = ("<1 yosh: 0.0-15.0, 1-6 yosh: 0.0-60.0, 6-10 yosh: 0.0-90.0, 10-16 yosh: 20.0-200.0, "
       ">16 yosh: 20.0-100.0")
for yosh_, kutilgan_ in ((0, 0), (4, 1), (8, 2), (14, 3), (16, 3), (17, 4), (35, 4), (70, 4)):
    k_ = nj.korinish(IGE, "Ayol", yosh_, None)
    tekshir(f"IgE {yosh_} yosh: 5 qator, mosi qalin", (len(k_), [i for i, (_s, q) in enumerate(k_) if q]),
            (5, [kutilgan_]))

# Jins + yosh
K = "0-14 yosh: 27-62; Erkak: 62-115; Ayol: 53-97"
tekshir("kreatinin erkak 40", nj.tanla(K, "Erkak", 40), "62-115")
tekshir("kreatinin bola 5 (yosh jinsdan ustun)", nj.tanla(K, "Ayol", 5), "27-62")
tekshir("kreatinin katta blanka", nj.korinish(K, "Ayol", 40),
        [("0-14 yosh: 27-62", False), ("Erkak: 62-115", False), ("Ayol: 53-97", True)])
J = "0-5 kun Erkak: 10-20; 0-5 kun Ayol: 12-22; Kattalar: 1-5"
tekshir("kun+jins erkak", nj.tanla(J, "Erkak", 0, 3), "10-20")
tekshir("kun+jins ayol", nj.tanla(J, "Ayol", 0, 3), "12-22")
tekshir("kun+jins 9 kun", nj.tanla(J, "Ayol", 0, 9), "1-5")

# Ustma-ust yosh qatorlari — eng tori
tekshir("B12 70 yosh (>18 va >60)", nj.tanla("<18 yosh: 160-1300, >18 yosh: 200-835, >60 yosh: 110-800",
                                            "Erkak", 70), "110-800")
tekshir("Kalsiy chaqaloq (<3 yosh va Chaqaloq)",
        nj.tanla("Erkak: 2.15-2.55, Ayol: 2.15-2.6, <3 yosh: 2.2-2.7, Chaqaloq: 2.0-2.6", "Ayol", 0, 5),
        "2.0-2.6")
tekshir("jadval shakli: faza bor → yo'q",
        nj.jadval_formatimi("Erkak: 1-2, Follikulyar: 3-4, 11 yoshgacha yosh: 0-1"), False)
tekshir("jadval shakli: bilirubin", nj.jadval_formatimi(B), True)
tekshir("jadval shakli: oddiy", nj.jadval_formatimi("3.4-20.5"), False)
tekshir("mos kategoriya", nj.mos_kategoriyalar(B, "Erkak", 0, 3), ["2-5 kun"])

# Bosqichli (kategoriyasiz) qatorlar qalin bo'lmaydi
KA = "<3.0 yaxshi\n3-4 xavf\n>4 yuqori xavf"
tekshir("KA bosqichlari qalinsiz", [b for _s, b in nj.korinish(KA, "Erkak", 40)], [False, False, False])

# ── Jadval ↔ matn ───────────────────────────────────────────────────────────
rows = nj.jadval_qatorlari(B)
tekshir("jadval qatorlari soni", len(rows), 4)
tekshir("1-qator", (rows[0]["dan"], rows[0]["gacha"], rows[0]["birlik"], rows[0]["norma"]),
        ("0", "0", "kun", "24-149"))
tekshir("kattalar qatori", rows[3]["birlik"], nj.KATTALAR)
tekshir("qaytib matnga (o'zgarmaydi)", nj.matnga(rows), B)
tekshir("oddiy → oddiy", nj.matnga(nj.jadval_qatorlari("3.4-20.5")), "3.4-20.5")
tekshir("jins", nj.matnga([
    {"birlik": nj.KATTALAR, "jins": "Erkak", "norma": "62-115"},
    {"birlik": nj.KATTALAR, "jins": "Ayol", "norma": "53-97"}]), "Erkak: 62-115; Ayol: 53-97")
tekshir("ochiq yuqori", nj.matnga([
    {"birlik": "yosh", "dan": "18", "gacha": "", "jins": "Ayol", "norma": "1-2"},
    {"birlik": "yosh", "dan": "", "gacha": "17", "jins": "Hammasi", "norma": "3-4"}]),
    "≥18 yosh Ayol: 1-2; 0-17 yosh: 3-4")
tekshir("matn qatori saqlanadi", nj.matnga(nj.jadval_qatorlari("1-trimestr: 36-240; Erkak: 5-10")),
        "1-trimestr: 36-240; Erkak: 5-10")
# Jadvaldan chiqqan matn yana o'sha bemorlarga o'sha normani beradi
for yosh_, kun_ in ((0, 0), (0, 1), (0, 4), (0, 20), (40, None)):
    tekshir(f"aylanma {yosh_}y {kun_}k", nj.tanla(nj.matnga(rows), "Erkak", yosh_, kun_),
            nj.tanla(B, "Erkak", yosh_, kun_))

# ── Tekshiruv (xato/ogohlantirish) ───────────────────────────────────────────
x, o = nj.tekshir_qatorlar([{"birlik": "kun", "dan": "5", "gacha": "2", "jins": "Hammasi", "norma": "1-2"}])
tekshir("dan > gacha xato", len(x), 1)
x, o = nj.tekshir_qatorlar([{"birlik": "kun", "dan": "a", "gacha": "2", "jins": "Hammasi", "norma": "1-2"}])
tekshir("son emas xato", len(x), 1)
x, o = nj.tekshir_qatorlar([{"birlik": "kun", "dan": "0", "gacha": "2", "jins": "Hammasi", "norma": "1: 2"}])
tekshir("normada «:» xato", len(x), 1)
x, o = nj.tekshir_qatorlar([
    {"birlik": "kun", "dan": "0", "gacha": "3", "jins": "Hammasi", "norma": "1-2"},
    {"birlik": "kun", "dan": "2", "gacha": "5", "jins": "Hammasi", "norma": "3-4"},
    {"birlik": nj.KATTALAR, "jins": "Hammasi", "norma": "5-6"}])
tekshir("ustma-ust ogohlantirish", (len(x), len(o)), (0, 1))
x, o = nj.tekshir_qatorlar([{"birlik": "kun", "dan": "0", "gacha": "3", "jins": "Hammasi", "norma": "1-2"}])
tekshir("kattalar yo'q ogohlantirish", (len(x), len(o)), (0, 1))
x, o = nj.tekshir_qatorlar(nj.jadval_qatorlari(B))
tekshir("bilirubin namunasi toza", (x, o), ([], []))

print()
print("XATOLAR:", xato)
raise SystemExit(1 if xato else 0)

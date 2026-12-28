# -*- coding: utf-8 -*-
"""Yosh va jinsga qarab norma — jadval ko'rinishida (egasi, 2026-12-18).

Norma bazada ilgarigidek MATN bo'lib saqlanadi (``tahlillar_norma.norma`` va
``result_template`` komponentlari), masalan::

    0 kun: 24-149; 1 kun: 58-197; 2-5 kun: 26-205; Kattalar: 3.4-20.5

Laboratoriyaga bunday yozuvni tushuntirish qiyin edi. Bu modul:

* ``qatorlar(matn)``   — matn → jadval qatorlari (Yoshdan, Yoshgacha, Birlik, Jins, Norma);
* ``matnga(qatorlar)`` — jadval → o'sha matn (eski versiyalar, filial, vrach_web
  buzilmaydi — bazaga yangi ustun qo'shilmaydi);
* ``tanla(...)``       — bemorga mos norma (↑/↓ strelka va Natija jadvali uchun);
* ``korinish(...)``    — blankada qaysi qatorlar chiqadi va qaysi biri qalin.

Blanka qoidasi (egasi, 2026-12-18, kech aniqlashtirgan):
* HAMMA tahlillar — yoshidan qat'i nazar normaning hamma qatorlari chiqadi, bemorga mosi QALIN;
* faqat BILIRUBIN: katta (18 yoshdan) — oddiy kattalar normasi («3.4-20.5»), chaqaloq
  qatorlari chiqmaydi; bola — o'ziga mos qator (qalin) va kattalar qatori;
* yosh noma'lum — hamma qatorlar.

``ochish_oyna(...)`` — tkinter jadval oynasi (tkinter faqat shu funksiyada yuklanadi,
qolgan hammasi sof funksiya — sinovda bazasiz ishlaydi).
"""
import re

KATTA_YOSH = 18

# birlik → necha kun (hafta/oy — butun birlik: «1-3 oy» = 1 oydan 4-oy boshlanguncha;
# monoblok_dastur._parse_age_days_condition bilan AYNAN bir xil hisob)
BIRLIK_KUN = {"kun": 1.0, "hafta": 7.0, "oy": 30.4375, "yosh": 365.25}
BIRLIKLAR = ("kun", "hafta", "oy", "yosh")

_BIRLIK_SOZ = (
    ("kun", r"kun|кун|дн|сут|day"),
    ("hafta", r"hafta|ҳафта|нед|week"),
    ("oy", r"oy|ой|мес|month"),
    ("yosh", r"yosh|ёш|yil|йил|лет|год|year"),
)
_BIRLIK_RE = "(?:" + "|".join(p for _, p in _BIRLIK_SOZ) + r")\w*"
_JINS_RE = re.compile(r"\b(erkak(?:lar)?|ayol(?:lar)?|эркак|аёл|male|female|men|women|woman|man)\b|"
                      r"(?<!\w)[ЭА](?=\s*$)", re.IGNORECASE)
_KATTA_SOZ = re.compile(r"^(kattalar\w*|katta|adults?|взрослые|взр\.?|umumiy|hammasi|qolganlar|"
                        r"boshqalar|norma)$", re.IGNORECASE)
_CHAQALOQ_SOZ = re.compile(r"yangi\s*tug|tug['‘ʻ`]?ilgan|chaqaloq|neonat|newborn|новорожд", re.IGNORECASE)

QATOR_AJRATGICH = r"[;\n]|,\s+(?=\S)"


def _birlik(soz):
    s = (soz or "").strip().lower()
    for b, p in _BIRLIK_SOZ:
        if re.match(p, s, re.IGNORECASE):
            return b
    return None


def _jins_norm(soz):
    s = (soz or "").strip().lower()
    if not s:
        return ""
    if s.startswith(("erkak", "эркак")) or s in ("male", "men", "man", "э"):
        return "Erkak"
    if s.startswith(("ayol", "аёл")) or s in ("female", "women", "woman", "а"):
        return "Ayol"
    return ""


def bemor_jinsi(jins):
    """Bemor jinsi (har xil yozuv) → 'Erkak' | 'Ayol' | ''."""
    s = (jins or "").strip().upper()
    if s in ("ERKAK", "ЭРКАК", "M", "MALE", "E", "Э"):
        return "Erkak"
    if s in ("AYOL", "АЁЛ", "F", "FEMALE", "A", "А", "WOMEN", "WOMAN"):
        return "Ayol"
    return ""


def kategoriya(cat):
    """Kategoriya matni → lug'at:
    turi: 'yosh' (yosh sharti bor) | 'kattalar' | 'jins' (faqat jins) | 'boshqa' (faza, trimestr...)
    birlik: 'kun'|'hafta'|'oy'|'yosh'|'aralash'|None;  dan/gacha: butun (ikkalasi ham kiradi) | None
    kun_dan/kun_gacha: kunlarda (hafta/oy/aralash uchun; yosh uchun taxminiy);  jins: ''|'Erkak'|'Ayol'."""
    matn = (cat or "").strip()
    jins = ""
    m = _JINS_RE.search(matn)
    if m:
        jins = _jins_norm(m.group(0))
    qolgan = _JINS_RE.sub(" ", matn)
    qolgan = re.sub(r"\s+", " ", qolgan).strip(" ,.-")
    d = {"turi": "boshqa", "birlik": None, "dan": None, "gacha": None,
         "kun_dan": None, "kun_gacha": None, "jins": jins, "matn": matn}
    t = qolgan.lower()
    if not t:
        d["turi"] = "jins" if jins else "boshqa"
        return d
    if _KATTA_SOZ.match(t):
        d["turi"] = "kattalar"
        return d
    if _CHAQALOQ_SOZ.search(t) and not re.search(r"\d", t):
        d.update(turi="yosh", birlik="kun", dan=0, gacha=28)
        return _kunlar(d)
    B = _BIRLIK_RE
    # «1 oy - 2 yosh» — har xil birlik
    m = re.fullmatch(rf"(\d+)\s*({B})\s*-\s*(\d+)\s*({B})", t)
    if m and _birlik(m.group(2)) != _birlik(m.group(4)):
        b1, b2 = _birlik(m.group(2)), _birlik(m.group(4))
        d.update(turi="yosh", birlik="aralash", dan=int(m.group(1)), gacha=int(m.group(3)))
        d["kun_dan"] = int(int(m.group(1)) * BIRLIK_KUN[b1])
        d["kun_gacha"] = int((int(m.group(3)) + 1) * BIRLIK_KUN[b2]) - 1
        d["birlik_dan"], d["birlik_gacha"] = b1, b2
        return d
    m = re.fullmatch(rf"(\d+)\s*(?:{B})?\s*-\s*(\d+)\s*({B})?", t)          # «2-5 kun», «12-17»
    if m:
        dan, gacha, b = int(m.group(1)), int(m.group(2)), _birlik(m.group(3)) if m.group(3) else "yosh"
        d.update(turi="yosh", birlik=b or "yosh", dan=dan, gacha=gacha)
        return _kunlar(d)
    # Bir chegarali shakllar: (naqsh, son → (dan, gacha)). «dan/gacha» — «3 kun» dan OLDIN
    # (birlik so'zidagi \w* «yoshdan» ni ham yutib yuborardi).
    bir_chegara = (
        (rf"(\d+)\s*({B}?)dan(?:\s+(?:katta|yuqori|ortiq))?", lambda n: (n, None)),
        (rf"(\d+)\s*({B}?)gacha(?:\s+{B})?", lambda n: (None, n)),
        (rf"<\s*(\d+)\s*({B})?", lambda n: (None, n - 1)),
        (rf"≤\s*(\d+)\s*({B})?", lambda n: (None, n)),
        (rf">\s*(\d+)\s*({B})?", lambda n: (n + 1, None)),
        (rf"≥\s*(\d+)\s*({B})?", lambda n: (n, None)),
        (rf"(\d+)\s*<\s*({B})?", lambda n: (n + 1, None)),   # «16< yosh» = 16 dan katta
        (rf"(\d+)\s*>\s*({B})?", lambda n: (None, n - 1)),
        (rf"(\d+)\s*({B})", lambda n: (n, n)),               # «3 kun»
    )
    for pat, fn in bir_chegara:
        m = re.fullmatch(pat, t)
        if not m:
            continue
        dan, gacha = fn(int(m.group(1)))
        b = _birlik(m.group(2)) if m.group(2) else "yosh"
        if dan is not None and dan < 0:
            dan = 0
        d.update(turi="yosh", birlik=b or "yosh", dan=dan, gacha=gacha)
        return _kunlar(d)
    return d


def _kunlar(d):
    k = BIRLIK_KUN.get(d["birlik"])
    if k is None:
        return d
    d["kun_dan"] = None if d["dan"] is None else int(d["dan"] * k)
    if d["gacha"] is None:
        d["kun_gacha"] = None
    else:
        d["kun_gacha"] = int((d["gacha"] + 1) * k) - 1 if k > 1 else d["gacha"]
    return d


def bolalik(kat):
    """Qator faqat bolalarga (18 yoshgacha) tegishlimi."""
    if kat.get("turi") != "yosh":
        return False
    if kat.get("birlik") == "yosh":
        return kat.get("gacha") is not None and kat["gacha"] < KATTA_YOSH
    kg = kat.get("kun_gacha")
    return kg is not None and kg < int(KATTA_YOSH * BIRLIK_KUN["yosh"])


def qatorlar(norma_text):
    """Norma matni → [{"kat": kategoriya(...), "norma": "26-205", "asl": qator}].
    Kategoriyasiz qator («3.4-20.5») — kat.turi = 'kattalar' (hammaga)."""
    out = []
    for p in re.split(QATOR_AJRATGICH, str(norma_text or "")):
        p = (p or "").strip()
        if not p:
            continue
        if ":" in p:
            c, n = p.split(":", 1)
            out.append({"kat": kategoriya(c), "norma": n.strip(), "asl": p})
        else:
            k = kategoriya("")
            k["turi"] = "oddiy"
            out.append({"kat": k, "norma": p, "asl": p})
    return out


def _yosh_birlikda(birlik, yosh_yil, kun):
    if birlik == "yosh":
        if yosh_yil is not None:
            return yosh_yil
        return int(kun // BIRLIK_KUN["yosh"]) if kun is not None else None
    if kun is not None:
        return kun
    if yosh_yil is not None and yosh_yil >= 1:
        return int(yosh_yil * BIRLIK_KUN["yosh"])        # taxminan — kun/oy chegaralari uchun yetarli
    return None


def mosmi(kat, jins="", yosh_yil=None, kun=None):
    """Kategoriya bemorga mosmi: True / False / None (aniqlab bo'lmaydi)."""
    pj = bemor_jinsi(jins)
    if kat.get("jins"):
        if not pj:
            return None
        if kat["jins"] != pj:
            return False
    turi = kat.get("turi")
    if turi in ("kattalar", "jins", "oddiy"):
        return True
    if turi != "yosh":
        return None
    if kat["birlik"] == "yosh":
        v = _yosh_birlikda("yosh", yosh_yil, kun)
        lo, hi = kat["dan"], kat["gacha"]
    else:
        v = _yosh_birlikda("kun", yosh_yil, kun)
        lo, hi = kat["kun_dan"], kat["kun_gacha"]
    if v is None:
        return None
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def _kenglik(kat):
    """Yosh oralig'i kengligi (kunlarda; chegarasiz — juda katta)."""
    if kat.get("birlik") == "yosh":
        lo = (kat["dan"] or 0) * BIRLIK_KUN["yosh"]
        hi = None if kat["gacha"] is None else (kat["gacha"] + 1) * BIRLIK_KUN["yosh"]
    else:
        lo, hi = kat.get("kun_dan") or 0, kat.get("kun_gacha")
    # chegarasiz: «>60 yosh» «>18 yosh» dan torroq (quyi chegarasi kattaroq)
    return 10 ** 9 - lo if hi is None else hi - lo


def jadval_formatimi(norma_text):
    """Normaning HAMMA qatori yosh / jins / «Kattalar» kategoriyali va kamida bittasi yoshli
    (jadval oynasi yozadigan shakl). Faza, trimestr, «6 oydan 16 yoshgacha» kabi qatori bor
    eski normalar — yo'q (ularni eski mantiq tanlaydi)."""
    qs = qatorlar(norma_text)
    if len(qs) < 2:
        return False
    if any(q["kat"]["turi"] not in ("yosh", "kattalar", "jins") for q in qs):
        return False
    return any(q["kat"]["turi"] == "yosh" for q in qs)


def mos_kategoriyalar(norma_text, jins="", yosh_yil=None, kun=None):
    """Bemorga mos qator(lar)ning kategoriya matni («2-5 kun», «Kattalar») — blanka qalinligi uchun."""
    qs = qatorlar(norma_text)
    return [qs[i]["kat"]["matn"] for i in _mos_indekslar(qs, jins, yosh_yil, kun)
            if qs[i]["kat"]["turi"] != "oddiy"]


def _mos_indekslar(qs, jins, yosh_yil, kun):
    """Bemorga mos qator(lar) indeksi. Ustuvorlik: yosh sharti mos (jinsli > jinssiz) →
    faqat jins → kattalar/oddiy. Faqat bitta pog'ona qaytadi."""
    yosh_j, yosh_h, jins_q, katta = [], [], [], []
    noaniq = False      # bola, lekin qaysidir yosh qatorini tekshirib bo'lmadi (kunlari noma'lum)
    for i, q in enumerate(qs):
        k = q["kat"]
        mos = mosmi(k, jins, yosh_yil, kun)
        if mos is None and k["turi"] == "yosh":
            noaniq = True
        if mos is not True:
            continue
        if k["turi"] == "yosh":
            (yosh_j if k["jins"] else yosh_h).append(i)
        elif k["turi"] == "jins" or (k["turi"] == "kattalar" and k["jins"]):
            jins_q.append(i)
        else:
            katta.append(i)
    if yosh_j or yosh_h:
        # bola yoshidagi qator — «Kattalar»/«Erkak» o'rniga shu. Bir nechta yosh qatori
        # mos kelsa (ustma-ust: «<3 yosh» va «Chaqaloq») — eng TOR oralig'i (aniqrog'i).
        tanlov = yosh_j or yosh_h
        if len(tanlov) > 1:
            kenglik = {i: _kenglik(qs[i]["kat"]) for i in tanlov}
            eng = min(kenglik.values())
            tanlov = [i for i in tanlov if kenglik[i] == eng]
        return tanlov
    if noaniq and bola_mi(yosh_yil, kun):
        # «yosh 0», tug'ilgan sanasi yo'q chaqaloq: «0 kun»/«2-5 kun» ni tekshirib bo'lmaydi —
        # kattalar normasiga solishtirish xato strelka beradi; hech qaysi qator tanlanmaydi
        return []
    if jins_q:
        return jins_q
    return katta


def yoshli(norma_text):
    """Normada yosh sharti bor qator bormi (kun/hafta/oy/yosh, chaqaloq)."""
    return any(q["kat"]["turi"] == "yosh" for q in qatorlar(norma_text))


def tanla(norma_text, jins="", yosh_yil=None, kun=None):
    """Bemorga mos norma oralig'i («26-205»). Bitta mos qator bo'lmasa — None."""
    qs = qatorlar(norma_text)
    if not qs:
        return None
    if len(qs) == 1 and qs[0]["kat"]["turi"] in ("oddiy", "kattalar"):
        return qs[0]["norma"]
    idx = _mos_indekslar(qs, jins, yosh_yil, kun)
    if len(idx) == 1:
        return qs[idx[0]]["norma"]
    return None


def bola_mi(yosh_yil=None, kun=None):
    """True — bola, False — katta, None — yosh noma'lum."""
    if yosh_yil is not None:
        return yosh_yil < KATTA_YOSH
    if kun is not None:
        return kun < int(KATTA_YOSH * BIRLIK_KUN["yosh"])
    return None


def bilirubinmi(nom):
    """Tahlil / komponent nomi bilirubinmi (blanka qoidasi faqat unda boshqacha)."""
    n = str(nom or "").lower()
    return "bilirubin" in n or "билирубин" in n


def korinish(norma_text, jins="", yosh_yil=None, kun=None, bilirubin=False):
    """Blanka uchun: [(qator_matni, qalin)].
    Hamma tahlil — yoshidan qat'i nazar HAMMA qatorlar, bemorga mosi qalin.
    bilirubin=True: katta — bolalik qatorlarisiz (bitta kattalar qatori qolsa faqat raqami);
    bola — o'ziga mos qator (qalin) + kattalar qatori; yosh noma'lum yoki chaqaloqning
    kunlari noma'lum — hamma qatorlar."""
    qs = qatorlar(norma_text)
    if not qs:
        return []
    bola = bola_mi(yosh_yil, kun)
    aniq = bola is not None or bool(bemor_jinsi(jins))
    idx = set(_mos_indekslar(qs, jins, yosh_yil, kun)) if aniq else set()
    if bilirubin and (bola is False or (bola and idx)):
        qol = [i for i, q in enumerate(qs) if not bolalik(q["kat"]) or (bola and i in idx)]
        if qol:
            idx = {yangi for yangi, i in enumerate(qol) if i in idx}
            qs = [qs[i] for i in qol]
    if len(qs) == 1:
        k = qs[0]["kat"]
        if k["turi"] in ("kattalar", "oddiy") and not k["jins"] and bola is not None:
            return [(qs[0]["norma"], False)]
        return [(qs[0]["asl"], False)]
    # Kategoriyasiz qatorlar («<3.0 yaxshi», «3-4 xavf») — bosqichlar, bemorga «mos» emas
    idx = {i for i in idx if qs[i]["kat"]["turi"] != "oddiy"}
    return [(q["asl"], i in idx) for i, q in enumerate(qs)]


def korinish_matni(norma_text, jins="", yosh_yil=None, kun=None, bilirubin=False):
    """korinish() — bitta matn («; » bilan), Natija jadvali va oddiy blanka uchun."""
    return "; ".join(s for s, _b in korinish(norma_text, jins, yosh_yil, kun, bilirubin))


# ─────────────────────────────────────────────────────────────────────────────
#  JADVAL ↔ MATN
# ─────────────────────────────────────────────────────────────────────────────
KATTALAR = "Kattalar"
MATN = "Boshqa (matn)"


def jadval_qatorlari(norma_text):
    """Oyna uchun: [{"dan": "0", "gacha": "5", "birlik": "kun"|...|KATTALAR|MATN,
    "jins": "Hammasi"|"Erkak"|"Ayol", "norma": "...", "kat_matn": "..."}]."""
    out = []
    for q in qatorlar(norma_text):
        k = q["kat"]
        r = {"dan": "", "gacha": "", "birlik": KATTALAR, "jins": k["jins"] or "Hammasi",
             "norma": q["norma"], "kat_matn": ""}
        if k["turi"] == "yosh" and k["birlik"] in BIRLIKLAR:
            r["birlik"] = k["birlik"]
            r["dan"] = "" if k["dan"] is None else str(k["dan"])
            r["gacha"] = "" if k["gacha"] is None else str(k["gacha"])
        elif k["turi"] in ("kattalar", "jins", "oddiy"):
            pass
        else:   # aralash birlik, faza, trimestr ... — o'zgarmay saqlanadi
            r["birlik"] = MATN
            r["kat_matn"] = k["matn"] if k["jins"] == "" else _JINS_RE.sub("", k["matn"]).strip()
        out.append(r)
    return out


def qator_kategoriyasi(r):
    """Jadval qatori → kategoriya matni (jinssiz bo'lsa ham)."""
    jins = r.get("jins") if r.get("jins") in ("Erkak", "Ayol") else ""
    b = r.get("birlik")
    if b == MATN:
        c = (r.get("kat_matn") or "").strip()
    elif b in BIRLIKLAR:
        dan = str(r.get("dan") or "").strip()
        gacha = str(r.get("gacha") or "").strip()
        if dan and gacha:
            c = f"{dan} {b}" if dan == gacha else f"{dan}-{gacha} {b}"
        elif gacha:
            c = f"0-{gacha} {b}"
        elif dan:
            c = f"≥{dan} {b}"
        else:
            c = ""
    else:
        c = "" if jins else KATTALAR
    return f"{c} {jins}".strip()


def matnga(rows):
    """Jadval qatorlari → bazaga yoziladigan matn. Bitta kategoriyasiz qator → faqat norma."""
    parts = []
    toza = [r for r in rows if str(r.get("norma") or "").strip()]
    if len(toza) == 1 and toza[0].get("birlik") == KATTALAR and toza[0].get("jins") not in ("Erkak", "Ayol"):
        return str(toza[0]["norma"]).strip()
    for r in toza:
        c = qator_kategoriyasi(r)
        parts.append(f"{c}: {str(r['norma']).strip()}" if c else str(r["norma"]).strip())
    return "; ".join(parts)


def tekshir_qatorlar(rows):
    """Xatolar (saqlashni to'xtatadi) va ogohlantirishlar ro'yxati."""
    xatolar, ogoh = [], []
    korilgan = []
    for i, r in enumerate(rows, 1):
        norma = str(r.get("norma") or "").strip()
        b = r.get("birlik")
        dan, gacha = str(r.get("dan") or "").strip(), str(r.get("gacha") or "").strip()
        if not norma:
            if dan or gacha or (b == MATN and r.get("kat_matn")):
                xatolar.append(f"{i}-qator: norma yozilmagan")
            continue
        if ":" in norma or ";" in norma:
            xatolar.append(f"{i}-qator: normada «:» yoki «;» bo'lmasin (har yosh — alohida qator)")
        if b in BIRLIKLAR:
            for nom, v in (("Yoshdan", dan), ("Yoshgacha", gacha)):
                if v and not v.isdigit():
                    xatolar.append(f"{i}-qator: «{nom}» butun son bo'lsin ({v})")
            if not dan and not gacha:
                xatolar.append(f"{i}-qator: yosh yozilmagan — «Kattalar» ni tanlang yoki yoshni yozing")
            if dan.isdigit() and gacha.isdigit() and int(dan) > int(gacha):
                xatolar.append(f"{i}-qator: «Yoshdan» ({dan}) «Yoshgacha» ({gacha}) dan katta")
        if b == MATN and not str(r.get("kat_matn") or "").strip():
            xatolar.append(f"{i}-qator: kategoriya matni yozilmagan")
        korilgan.append((i, r))
    # Ustma-ust tushgan yoshlar (bir xil jins)
    oraliq = []
    for i, r in korilgan:
        if r.get("birlik") in BIRLIKLAR and not xatolar:
            k = kategoriya(qator_kategoriyasi(r))
            if k["turi"] != "yosh":
                continue
            if k["birlik"] == "yosh":
                lo = int((k["dan"] or 0) * BIRLIK_KUN["yosh"])
                hi = None if k["gacha"] is None else int((k["gacha"] + 1) * BIRLIK_KUN["yosh"]) - 1
            else:
                lo, hi = k["kun_dan"] or 0, k["kun_gacha"]
            oraliq.append((i, r.get("jins") or "Hammasi", lo, hi))
    for a in range(len(oraliq)):
        for b in range(a + 1, len(oraliq)):
            i1, j1, l1, h1 = oraliq[a]
            i2, j2, l2, h2 = oraliq[b]
            if j1 != j2 and "Hammasi" not in (j1, j2):
                continue
            if (h1 is None or l2 <= h1) and (h2 is None or l1 <= h2):
                ogoh.append(f"{i1}- va {i2}-qator yoshlari ustma-ust tushadi")
    yoshli = any(r.get("birlik") in BIRLIKLAR for _i, r in korilgan)
    katta = any(r.get("birlik") == KATTALAR for _i, r in korilgan)
    if yoshli and not katta:
        ogoh.append("«Kattalar» qatori yo'q — yoshi hech bir qatorga tushmagan bemorga norma tanlanmaydi")
    return xatolar, ogoh


# ─────────────────────────────────────────────────────────────────────────────
#  OYNA
# ─────────────────────────────────────────────────────────────────────────────
def ochish_oyna(parent, norma_text, sarlavha="Norma", birlik="", namunalar=None):
    """Modal jadval oynasi. Saqlansa — yangi norma matni, bekor qilinsa — None.
    namunalar: [(tugma_matni, norma_matni)] — masalan «👶 Chaqaloq normalari»."""
    import tkinter as tk
    from tkinter import ttk, messagebox

    bili = bilirubinmi(sarlavha)
    win = tk.Toplevel(parent)
    win.title(f"Yosh va jinsga qarab norma — {sarlavha}")
    win.transient(parent)
    win.resizable(True, True)
    natija = {"matn": None}

    ttk.Label(win, text=sarlavha + (f"   ({birlik})" if birlik else ""),
              font=("Arial", 11, "bold")).pack(anchor=tk.W, padx=12, pady=(10, 2))
    ttk.Label(win, text=("Har qator — bitta yosh oralig'i. «Yoshdan» va «Yoshgacha» ikkalasi ham kiradi "
                         "(2–5 kun = 2, 3, 4, 5-kunlar). Bittasi bo'sh qolsa — chegarasiz.\n"
                         "«Kattalar» — qolgan hamma (yoshi hech bir qatorga tushmagan bemorlar). "
                         + ("Blankada: kattaga oddiy kattalar normasi; bolaga o'z qatori (qalin) va kattalar normasi."
                            if bili else "Blankada: hamma qatorlar chiqadi, bemorga mosi qalin.")),
              font=("Arial", 8), foreground="gray", justify=tk.LEFT, wraplength=640).pack(
        anchor=tk.W, padx=12)

    jad = ttk.Frame(win, padding=(12, 6))
    jad.pack(fill=tk.BOTH, expand=True)
    sarlavhalar = ("Yoshdan", "Yoshgacha", "Birlik", "Jins", "Norma", "")
    for c, s in enumerate(sarlavhalar):
        ttk.Label(jad, text=s, font=("Arial", 9, "bold")).grid(row=0, column=c, padx=3, sticky=tk.W)
    jad.columnconfigure(4, weight=1)

    qatorlar_ui = []
    oldindan = tk.StringVar()
    sinov_natija = tk.StringVar()

    def _rows():
        out = []
        for q in qatorlar_ui:
            out.append({k: v.get() for k, v in q["vars"].items()})
        return out

    def _yangila(*_a):
        try:
            oldindan.set(matnga(_rows()) or "—")
        except Exception as e:
            oldindan.set(f"? {e}")
        _sinov()

    def _joyla():
        for i, q in enumerate(qatorlar_ui, 1):
            v = q["vars"]
            matnli = v["birlik"].get() == MATN
            katta = v["birlik"].get() == KATTALAR
            for w in q["w"].values():
                w.grid_forget()
            if matnli:
                q["w"]["kat"].grid(row=i, column=0, columnspan=2, sticky=tk.EW, padx=3, pady=1)
            elif not katta:
                q["w"]["dan"].grid(row=i, column=0, padx=3, pady=1)
                q["w"]["gacha"].grid(row=i, column=1, padx=3, pady=1)
            q["w"]["birlik"].grid(row=i, column=2, padx=3, pady=1)
            q["w"]["jins"].grid(row=i, column=3, padx=3, pady=1)
            q["w"]["norma"].grid(row=i, column=4, sticky=tk.EW, padx=3, pady=1)
            q["w"]["del"].grid(row=i, column=5, padx=3, pady=1)

    def _qosh(r=None):
        r = r or {"dan": "", "gacha": "", "birlik": "kun", "jins": "Hammasi", "norma": "", "kat_matn": ""}
        v = {k: tk.StringVar(value=str(r.get(k) or "")) for k in
             ("dan", "gacha", "birlik", "jins", "norma", "kat_matn")}
        if not v["jins"].get():
            v["jins"].set("Hammasi")
        w = {
            "dan": ttk.Entry(jad, textvariable=v["dan"], width=7, justify=tk.CENTER),
            "gacha": ttk.Entry(jad, textvariable=v["gacha"], width=7, justify=tk.CENTER),
            "kat": ttk.Entry(jad, textvariable=v["kat_matn"], width=16),
            "birlik": ttk.Combobox(jad, textvariable=v["birlik"], width=13, state="readonly",
                                   values=list(BIRLIKLAR) + [KATTALAR, MATN]),
            "jins": ttk.Combobox(jad, textvariable=v["jins"], width=9, state="readonly",
                                 values=["Hammasi", "Erkak", "Ayol"]),
            "norma": ttk.Entry(jad, textvariable=v["norma"], width=22),
        }
        q = {"vars": v, "w": w}
        w["del"] = ttk.Button(jad, text="✖", width=3, command=lambda: _ochir(q))
        for var in v.values():
            var.trace_add("write", _yangila)
        v["birlik"].trace_add("write", lambda *_a: _joyla())
        qatorlar_ui.append(q)
        _joyla()
        _yangila()

    def _ochir(q):
        for w in q["w"].values():
            w.destroy()
        qatorlar_ui.remove(q)
        _joyla()
        _yangila()

    def _hammasini_qoy(matn):
        for q in list(qatorlar_ui):
            for w in q["w"].values():
                w.destroy()
        qatorlar_ui.clear()
        for r in jadval_qatorlari(matn) or [None]:
            _qosh(r)

    tug = ttk.Frame(win, padding=(12, 0))
    tug.pack(fill=tk.X)
    ttk.Button(tug, text="➕ Qator qo'shish", command=_qosh).pack(side=tk.LEFT)
    for nom, matn in (namunalar or []):
        def _namuna(m=matn, n=nom):
            if any(str(q["vars"]["norma"].get()).strip() for q in qatorlar_ui):
                if not messagebox.askyesno(n, "Jadvaldagi qatorlar namuna bilan almashtirilsinmi?",
                                           parent=win):
                    return
            _hammasini_qoy(m)
        ttk.Button(tug, text=nom, command=_namuna).pack(side=tk.LEFT, padx=(8, 0))

    # Tekshirish: shu yoshdagi bemorga qaysi norma chiqadi
    sin = ttk.LabelFrame(win, text="Tekshirish — shu bemorga qaysi norma chiqadi", padding=(8, 4))
    sin.pack(fill=tk.X, padx=12, pady=(8, 0))
    s_yosh = tk.StringVar(value="3")
    s_birlik = tk.StringVar(value="kun")
    s_jins = tk.StringVar(value="Erkak")
    ttk.Label(sin, text="Yosh:").pack(side=tk.LEFT)
    ttk.Entry(sin, textvariable=s_yosh, width=5, justify=tk.CENTER).pack(side=tk.LEFT, padx=3)
    ttk.Combobox(sin, textvariable=s_birlik, width=6, state="readonly",
                 values=list(BIRLIKLAR)).pack(side=tk.LEFT, padx=3)
    ttk.Combobox(sin, textvariable=s_jins, width=7, state="readonly",
                 values=["Erkak", "Ayol"]).pack(side=tk.LEFT, padx=3)
    ttk.Label(sin, text="→").pack(side=tk.LEFT, padx=4)
    ttk.Label(sin, textvariable=sinov_natija, font=("Arial", 9, "bold"),
              foreground="#1F5F99").pack(side=tk.LEFT)

    def _sinov(*_a):
        try:
            n = int(str(s_yosh.get()).strip())
        except ValueError:
            sinov_natija.set("yoshni son bilan yozing")
            return
        b = s_birlik.get()
        kun = int(n * BIRLIK_KUN[b]) if b != "yosh" else int(n * BIRLIK_KUN["yosh"] + 1)
        yil = n if b == "yosh" else int(kun // BIRLIK_KUN["yosh"])
        matn = matnga(_rows())
        t = tanla(matn, s_jins.get(), yil, kun)
        kor = korinish(matn, s_jins.get(), yil, kun, bili)
        qalin = [s for s, bb in kor if bb]
        if t:
            sinov_natija.set(f"{t}" + (f"   (blankada {len(kor)} qator, «{qalin[0]}» qalin)"
                                       if len(kor) > 1 and qalin else ""))
        else:
            sinov_natija.set("mos qator yo'q — strelka qo'yilmaydi")

    for var in (s_yosh, s_birlik, s_jins):
        var.trace_add("write", _sinov)

    ttk.Label(win, text="Bazaga shunday yoziladi:", font=("Arial", 8), foreground="gray").pack(
        anchor=tk.W, padx=12, pady=(8, 0))
    ttk.Label(win, textvariable=oldindan, font=("Consolas", 9), wraplength=640,
              justify=tk.LEFT).pack(anchor=tk.W, padx=12)

    past = ttk.Frame(win, padding=12)
    past.pack(fill=tk.X)

    def _saqla():
        rows = _rows()
        xatolar, ogoh = tekshir_qatorlar(rows)
        if xatolar:
            messagebox.showerror("Normada xato", "\n".join(xatolar), parent=win)
            return
        if ogoh and not messagebox.askyesno(
                "Diqqat", "\n".join(ogoh) + "\n\nShunday saqlansinmi?", parent=win):
            return
        natija["matn"] = matnga(rows)
        win.destroy()

    tk.Button(past, text="💾 Saqlash", command=_saqla, bg="#28a745", fg="white",
              font=("Arial", 10, "bold"), padx=16, pady=3, cursor="hand2").pack(side=tk.RIGHT)
    ttk.Button(past, text="Bekor", command=win.destroy).pack(side=tk.RIGHT, padx=6)

    _hammasini_qoy(norma_text or "")
    win.update_idletasks()
    win.geometry(f"{max(700, win.winfo_reqwidth())}x{max(460, win.winfo_reqheight())}")
    try:
        win.grab_set()
    except Exception:
        pass
    win.wait_window()
    return natija["matn"]

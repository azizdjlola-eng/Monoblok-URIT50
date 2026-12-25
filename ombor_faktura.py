# -*- coding: utf-8 -*-
"""
OMBOR: Didox hujjatidan kirim — hisob-faktura yoki tovar-transport yuk xati (Excel / PDF).

Hujjatda tovar nomi, soni va narxi bor; muddat YO'Q, lot faqat «ФАРМ» turida (Серия) — qutidan skaner qilinadi.
MXIK kodi tovarni ajratmaydi (hamma reagentda 03822001001000000), shuning uchun tovar NOMIDAN
topiladi: birinchi marta odam tasdiqlaydi (tovar va «1 faktura birligida nechta»), keyin eslab qolinadi.

  • «шт.» ba'zan dona, ba'zan quti (24.12.2026 namunalari: shprits «упаковка=100 шт.», soni 3000, narxi
    240 so'm — bu DONA; vakuum probirka «шт.», soni 3, narxi 68 750 — bu QUTI). Taxmin tasdiqlatiladi.
  • Bitta tovarga faktura ham, yuk xati ham keladi. Hujjat kaliti — STIR + raqam + sana (turi emas),
    shuning uchun ikkinchisi yuklansa qatorlar «kirim qilingan» bo'lib chiqadi.
  • Yuk xatida narx QQSsiz (Мерос фарм: 8 669,64 × 1,12 = 9 710).
  • Qator qisman kirim qilinishi mumkin: qolgani = fakturadagi soni − omb_faktura_qator yig'indisi.

Jadvallar oyna ochilganda yaratiladi (jadval_yarat). Yozish qoidalari — ombor_yadro.py dagidek:
bu modul commit qilmaydi.
"""
import datetime
import difflib
import hashlib
import os
import re
from decimal import Decimal, InvalidOperation

import ombor_yadro as o

QQS = Decimal("1.12")
TUR_NOMI = {"faktura": "Hisob-faktura", "ttyu": "Yuk xati"}

JADVALLAR = (
    """CREATE TABLE IF NOT EXISTS omb_faktura(
      id INT AUTO_INCREMENT PRIMARY KEY,
      kalit VARCHAR(120) NOT NULL,
      tur VARCHAR(16) NOT NULL,
      raqam VARCHAR(64) NOT NULL,
      sana DATE NOT NULL,
      stir VARCHAR(16) NOT NULL,
      firma VARCHAR(190) NULL,
      qiymat DECIMAL(16,2) NULL,
      kim VARCHAR(120) NULL,
      yozilgan DATETIME NOT NULL,
      UNIQUE KEY uq_omb_faktura (kalit)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # holat: kirim — omborga tushdi, narx — eski faktura (faqat narxi olindi), emas — omborga kirmaydi.
    """CREATE TABLE IF NOT EXISTS omb_faktura_qator(
      id INT AUTO_INCREMENT PRIMARY KEY,
      faktura_id INT NOT NULL,
      kalit VARCHAR(32) NOT NULL,
      holat VARCHAR(8) NOT NULL,
      soni DECIMAL(14,4) NOT NULL,
      tovar_id INT NULL,
      partiya_id INT NULL,
      birlik_narx DECIMAL(16,4) NULL,
      kim VARCHAR(120) NULL,
      sana DATETIME NOT NULL,
      KEY idx_omb_fq_faktura (faktura_id),
      KEY idx_omb_fq_tovar (tovar_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # Eslab qolingan moslik. tovar_id NULL — «omborga emas».
    """CREATE TABLE IF NOT EXISTS omb_faktura_nom(
      stir VARCHAR(16) NOT NULL,
      kalit VARCHAR(32) NOT NULL,
      nomi VARCHAR(255) NOT NULL,
      tovar_id INT NULL,
      koeff DECIMAL(14,4) NULL,
      PRIMARY KEY (stir, kalit)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)


def jadval_yarat(cur):
    for s in JADVALLAR:
        cur.execute(s)


# ─────────────────────────── faylni o'qish ───────────────────────────
def _siq(v):
    return "".join(str(v if v is not None else "").lower().split())


def _son(v):
    """Excel raqami yoki PDF matni («3 000,00000», «1 125 000.00») → Decimal; raqam bo'lmasa None."""
    try:
        n = Decimal(_siq(v).replace(",", "."))
        return n if n.is_finite() else None
    except InvalidOperation:
        return None


def _excel(yol):
    import openpyxl
    try:
        wb = openpyxl.load_workbook(yol, data_only=True)
    except PermissionError:
        raise ValueError("Fayl boshqa dasturda ochiq. Excelni yopib, qayta urining")
    except Exception:
        raise ValueError("Excel fayl ochilmadi. Didoxdan qayta yuklab oling")
    qatorlar = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
    wb.close()
    return qatorlar, "\n".join(str(c) for r in qatorlar for c in r if c not in (None, ""))


def _pdf(yol):
    try:
        import fitz
    except ImportError:
        raise ValueError("Bu kompyuterda PDF o'qib bo'lmaydi. Didoxdan Excel qilib yuklab oling")
    getattr(fitz, "no_recommend_layout", lambda: None)()     # aks holda print qiladi (pythonw da konsol yo'q)
    try:
        d = fitz.open(yol)
    except Exception:
        raise ValueError("PDF ochilmadi. Didoxdan qayta yuklab oling")
    toza = lambda s: (s or "").replace("\u00a0", " ").replace("\u00ad", "-")
    try:
        if not any(b.get_text().strip() for b in d):
            raise ValueError("Bu PDF rasmdan iborat, matni yo'q. Didoxning o'zidan Excel yoki PDF yuklang")
        return ([[toza(c) for c in r] for b in d for t in b.find_tables().tables for r in t.extract()],
                toza("\n".join(b.get_text() for b in d)))
    finally:
        d.close()


def _ustunlar(qator):
    """Jadval sarlavhasi → {maydon: ustun raqami} yoki None."""
    u = {}
    for i, c in enumerate(qator):
        s = _siq(c)
        if not s:
            continue
        if "каталог" in s:
            k = "mxik"
        elif "номи" in s and ("маҳсулот" in s or "товар" in s):
            k = "nomi"
        elif "ўлчов" in s:
            k = "birlik"
        elif "миқдор" in s:
            k = "soni"
        elif s in ("нарҳ", "нарх", "нарҳи", "нархи"):
            k = "narx"
        elif s == "серия":                      # faqat «ФАРМ» turidagi fakturada
            k = "seriya"
        elif "қиймат" in s and "сотиболиш" not in s:    # «ФАРМ»: yetkazuvchining o'z tannarxi — kerak emas
            k = "jami" if "ққс" in s else "qiymat"
        else:
            continue
        u.setdefault(k, i)
    return u if {"nomi", "soni", "qiymat"} <= set(u) else None


def _qatorlar(xom):
    """(tovar qatorlari, «Жами» dagi qiymat). PDF da nom keyingi betga o'tib ketsa — qo'shib qo'yiladi."""
    u, out = None, []
    for r in xom:
        yangi = _ustunlar(r)
        if yangi:
            u = yangi
            continue
        if not u or len(r) <= max(u.values()):
            continue
        nomi, soni = " ".join(str(r[u["nomi"]] or "").split()), _son(r[u["soni"]])
        if _siq(r[0]).startswith("жами") and _son(r[u["qiymat"]]) is not None:
            return out, _son(r[u["qiymat"]])
        if soni is None:
            if out and nomi and not _siq(r[0]):
                out[-1]["nomi"] += " " + nomi
        elif nomi and _son(nomi) is None:       # «1 2 3 …» ustun raqamlari qatori emas
            olish = lambda k: _son(r[u[k]]) if k in u else None
            out.append({"nomi": nomi, "birlik": " ".join(str(r[u["birlik"]] or "").split()) if "birlik" in u else "",
                        "mxik": (re.match(r"\d+", str(r[u["mxik"]] or "").strip()) or [""])[0] if "mxik" in u else "",
                        "seriya": "".join(str(r[u["seriya"]] or "").split()) if "seriya" in u else "",
                        "soni": soni, "qiymat": olish("qiymat"), "jami": olish("jami")})
    return out, None


def nom_kaliti(nomi):
    """Nomning o'zgarmas kaliti. PDF so'zni bo'lib yuboradi («хроматографичес кий») — bo'shliq hisobga olinmaydi."""
    return hashlib.md5(re.sub(r"[\W_]+", "", str(nomi).lower()).encode("utf-8")).hexdigest()


def oqi(yol):
    """Fayl → {tur, raqam, sana, firma, stir, kalit, qiymat, asl, qatorlar}. O'qilmasa — ValueError."""
    kengaytma = os.path.splitext(yol)[1].lower()
    if kengaytma not in (".xlsx", ".pdf"):
        raise ValueError("Didoxdan yuklangan Excel (.xlsx) yoki PDF faylni tanlang")
    xom, matn = (_excel if kengaytma == ".xlsx" else _pdf)(yol)
    past = matn.lower()
    if "товар-транспорт" in past or "юкхати" in past:
        tur, firma, stir = "ttyu", r"Юк жўнатувчи:\s*(.+)", r"СТИР/ЖШШИР:\s*(\d{9,14})"
    elif "фактура" in past:
        tur, firma, stir = ("faktura", r"Етказиб берувчи:\s*(.+)",
                            r"Етказиб берувчининг\s+СТИР\s+рақами\s*\(СТИР\):\s*(\d{9,14})")
    else:
        raise ValueError("Bu Didox hisob-fakturasi yoki yuk xati emas (yoki boshqa tilda yuklangan). "
                         "Didoxda o'zbekcha (kirill) ko'rinishini yuklang")
    # «… 492-сонли шартномага» — shartnoma raqami, undan keyingisi — hujjatniki.
    bosh = re.search(r"(\d\d\.\d\d\.\d{4})\s+даги\s+(\S+?)\s*-\s*сон(?:ли)?\b(?!\s*шартнома)", matn, re.I)
    firma, stir = re.search(firma, matn), re.search(stir, matn)
    if not (bosh and firma and stir):
        raise ValueError("Hujjat raqami yoki yetkazib beruvchi topilmadi. Didoxdan Excel qilib qayta yuklang")
    asl = re.search(r"(\d\d\.\d\d\.\d{4})\s+даги\s+№\s*(\S+)\s+ЭҲФ\s+га", matn, re.I)     # qo'shimcha / tuzatish
    qatorlar, jami = _qatorlar(xom)
    if not qatorlar or jami is None:
        raise ValueError("Fayldan tovarlar jadvali topilmadi. Didoxdan Excel qilib qayta yuklang")
    if any((q["qiymat"] or 0) < 0 for q in qatorlar):
        raise ValueError(f"Bu tuzatish hujjati: {asl.group(1)} dagi {asl.group(2)}-fakturadan ayiradi: "
                         f"{'; '.join(q['nomi'][:60] for q in qatorlar)}. Omborga kirim qilinmaydi" if asl else
                         "Bu tuzatish hujjati (summasi manfiy). Omborga kirim qilinmaydi")
    if any(q["qiymat"] is None or q["soni"] <= 0 for q in qatorlar):
        raise ValueError("Ba'zi qatorda soni yoki qiymati yo'q. Bunday hujjatni qo'lda kiriting")
    yig = sum(q["qiymat"] for q in qatorlar)
    if abs(yig - jami) > 1:
        raise ValueError(f"Fayl to'liq o'qilmadi: qatorlar yig'indisi {yig}, hujjatdagi «Жами» {jami}. "
                         "Didoxdan Excel qilib qayta yuklang")
    marta = {}
    for tr, q in enumerate(qatorlar, 1):
        k = nom_kaliti(q["nomi"])
        n = marta[k] = marta.get(k, 0) + 1      # bitta nom hujjatda ikki marta kelishi mumkin
        q.update(tr=tr, nom_kalit=k, kalit=k if n == 1 else nom_kaliti(f"{k}{n}"))
    raqam, stir = bosh.group(2), stir.group(1)
    return {"tur": tur, "raqam": raqam, "sana": o.sana_oqi(bosh.group(1)), "stir": stir,
            "firma": " ".join(re.sub(r"[\"«»“”]", " ", firma.group(1)).split()),
            "kalit": f"{stir}|{raqam.lstrip('0') or raqam}|{bosh.group(1)}", "qiymat": jami,
            "asl": f"{asl.group(1)} dagi {asl.group(2)}" if asl else None, "qatorlar": qatorlar}


def summa(doc, q, qqs=False):
    """Qatorning puli. Laboratoriyaga QQS qaytariladi (egasi, 24.12), shuning uchun odatda QQSsiz. Yuk xatida QQS ustuni yo'q — 12% qo'shiladi."""
    if not qqs:
        return q["qiymat"]
    return q["jami"] if q["jami"] is not None else (q["qiymat"] * QQS).quantize(Decimal("0.01"))


# ─────────────────────────── tovarni taxmin qilish ───────────────────────────
_LOTIN = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
                  "a b v g d e e j z i y k l m n o p r s t u f x s ch sh sh  i  e yu ya o q g h".split(" ")))
_LOTIN = {ord(k): v for k, v in _LOTIN.items()}
_SINONIM = {"obshiy": "umumiy", "sv": "erkin", "svobodniy": "erkin", "vektogep": "gepatit", "vata": "paxta",
            "perchatki": "qolqop", "nakonechniki": "uchligi", "fioletovaya": "binafsha", "i": "1", "ii": "2",
            "antitela": "anti", "vgs": "hcv", "treponeme": "rw", "treponema": "rw", "mochi": "siydik", "mochevie": "siydik",
            "poloski": "poloskasi"}
_BOSH_SOZ = {"ifa", "elisa", "reagent", "test", "nabor", "kit"}
# Uzoq xizmat qiladigan jihoz — ombor tovari emas (taklif, odam tasdiqlaydi).
_JIHOZ = re.compile(r"\b(штатив|дозатор|стерилизатор|термостат|центрифуга|планшет|термосумка|ящик|карандаш|микроскоп|"
                    r"холодильник|глюкометр|пульсоксиметр)", re.I)
_BREND = (("Vektor-Best", ("best", "vektogep", "vektogepd", "vekto", "vektor")), ("XEMA", ("xema",)), ("BioSystems", ("biosystems",)),
          ("Monobind", ("monobind", "accubind")))


def _sozlar(s):
    s = str(s).lower().translate(_LOTIN).replace("ts", "s")
    s = re.sub(r"['‘’ʻʼ`]", "", s)
    s = re.sub(r"(\d)(ml\b|(?<=\d{3})[a-z]{3})", r"\1 \2", s)      # «2мл», «12531ASPARTATE»
    s = re.sub(r"\bsv(t[34])\b", r"sv \1", s).replace("vektogepd", "vektogep d")       # «свТ3», «ВектогепD»
    return [x for x in re.split(r"[\W_]+", s) if x]


def _yaqin(a, b):
    if a == b:
        return True
    if min(len(a), len(b)) < 6 or a[0] != b[0]:
        return False
    return a[:6] == b[:6] or difflib.SequenceMatcher(None, a, b).ratio() >= 0.85


def _brend(sozlar):
    return next((n for n, b in _BREND if any(x in sozlar for x in b)), None)


def nom_taklif(nomi, nomlar):
    """Faktura nomiga mos yagona nom ([(id, nomi)] ichidan) yoki None. Faqat TAKLIF — odam tasdiqlaydi."""
    xom = _sozlar(nomi)
    f = {_SINONIM.get(x, x) for x in xom}
    ball = {}
    for i, n in nomlar:
        hammasi = _sozlar(n)
        if {x for x in hammasi if x.isdigit() and len(x) >= 5} & f:         # katalog raqami: 12531
            ball[i] = 100
            continue
        b1, b2 = _brend(xom), _brend(hammasi)
        if (b1 and b2 and b1 != b2) or ("ekspress" in f) != ("ekspress" in hammasi) and "ifa" in hammasi:
            continue
        t = {_SINONIM.get(x, x) for x in _sozlar(re.split(r"\s[—–-]\s", n)[0])} - _BOSH_SOZ
        if any(len(x) > 1 for x in t) and all(any(_yaqin(x, y) for y in f) for x in t):
            ball[i] = len(t)
    eng = [i for i, b in ball.items() if b == max(ball.values())]
    return eng[0] if len(eng) == 1 else None


def _dona_soni(nomi, birlik):
    """«упаковка=100 шт.», «25 шт/уп», «(8*100 тестов)», «96 wells» → qutidagi dona soni yoki None."""
    m = re.search(r"=\s*(\d+)\s*шт", birlik, re.I)
    if m:
        return int(m.group(1))
    m = (re.search(r"(\d+)\s*шт\.?\s*(?:/|в)?\s*уп", nomi, re.I) or re.search(r"упак\w*\.?\s*(\d+)\s*шт", nomi, re.I))
    if m:
        return int(m.group(1))
    m = re.search(r"(?:(\d+)\s*[*xх×]\s*)?(\d+)\s*(?:тест(?:ов|а)?\b|tests?\b|wells\b)", nomi, re.I)
    return int(m.group(1) or 1) * int(m.group(2)) if m else None


def _ml_soni(nomi):
    """«4x60mL + 4x15mL» → 300; «10 флаконов по 10 мл» → 100; «(500 мл)» → 500."""
    if not re.search(r"\d\s*(?:ml|мл)\b|(?:ml|мл)\b", nomi, re.I):
        return None
    son = r"(\d+(?:[.,]\d+)?)"
    m = re.search(rf"(\d+)\s*флакон\w*\s*по\s*{son}\s*мл", nomi, re.I)
    juft = [m.groups()] if m else re.findall(rf"(\d+)\s*[*xх×]\s*{son}", nomi, re.I)
    if juft:
        return sum(int(a) * Decimal(b.replace(",", ".")) for a, b in juft)
    m = re.search(rf"{son}\s*(?:ml|мл)", nomi, re.I)
    return Decimal(m.group(1).replace(",", ".")) if m else None


def koeff_taklif(q, t):
    """1 faktura birligida nechta ombor birligi bor — taxmin (odam tasdiqlaydi)."""
    if t["birlik"] == "ml":
        return o._d(_ml_soni(q["nomi"]) or t["qadoqda"])
    if t["birlik"] == "paket":
        return Decimal(1)
    n, donali = _dona_soni(q["nomi"], q["birlik"]), t["turi"] in ("test", "rasxodniy")
    if n and n > 1:
        if q["soni"] >= n and q["soni"] % n == 0:       # 250 «шт.», 25 шт/уп — soni donada yozilgan
            return Decimal(1)
        return Decimal(n) / 2 if t["birlik"] == "juft" else Decimal(n)
    if donali and (n == 1 or "упак" not in q["birlik"].lower()):
        return Decimal(1)
    return o._d(t["qadoqda"])


def pasport_taklif(q, tahlillar=()):
    """Yangi tovar oynasi uchun: (tanish reagent yozuvi, None) yoki (None, taxminiy maydonlar).
    Nomi bazadagi tahlilga mos kelsa — tovar o'sha nom bilan taklif qilinadi va tahlil ulanadi."""
    i = nom_taklif(q["nomi"], [(k, e["nomi"]) for k, e in enumerate(o.TANISH) if e["qadoqda"]])
    if i is not None:
        return o.TANISH[i], None
    nomi = re.sub(r"\s*\(Реагент сложнодиагностический лабораторный\)", "", q["nomi"]).strip(" ,.")[:190]
    past, ml, brend = q["nomi"].lower(), _ml_soni(q["nomi"]), _brend(_sozlar(q["nomi"]))
    ifa = "ифа" in past or "elisa" in past or brend == "Vektor-Best"
    turi = ("test" if "экспресс" in past else "kontrol" if "control serum" in past else
            "kalibrator" if "calibrator" in past else "reagent" if ifa or q["mxik"].startswith("03822") else "rasxodniy")
    dona = _dona_soni(q["nomi"], q["birlik"])
    birlik = "dona" if turi in ("test", "rasxodniy") else "test" if dona or ifa or not ml else "ml"
    soni = ml if birlik == "ml" else dona or (96 if ifa else 1 if birlik == "dona" else "")
    m = {"nomi": nomi, "turi": turi, "birlik": birlik, "qadoqda": soni, "ishlab_chiqaruvchi": brend, "tahlil": None}
    i = nom_taklif(q["nomi"], [(a["id"], a["nomi"]) for a in tahlillar]) if turi in ("reagent", "test") else None
    if i is not None:
        m["tahlil"] = next(a["nomi"] for a in tahlillar if a["id"] == i)
        m["nomi"] = m["tahlil"] + (f" — {brend}" if brend else "")
    return None, m


# ─────────────────────────── baza ───────────────────────────
def oxirgi_narxlar(cur, faktura_id=None):
    """{tovar_id: birlik narxi} — eng yangi sanali hujjatdan; faktura_id — hisobga olinmaydigan hujjat."""
    out = {}
    for r in sorted(o._q(cur, """SELECT q.id, q.tovar_id, q.birlik_narx, f.sana, f.id AS fid
                                 FROM omb_faktura_qator q JOIN omb_faktura f ON f.id = q.faktura_id
                                 WHERE q.tovar_id IS NOT NULL AND q.birlik_narx IS NOT NULL"""),
                    key=lambda r: (o.sana_oqi(r["sana"]), r["id"])):
        if r["fid"] != faktura_id:
            out[int(r["tovar_id"])] = o._d(r["birlik_narx"])
    return out


def moslash(cur, doc):
    """Hujjat qatorlariga tovar, koeffitsient va avvalgi kirimni yozadi (faqat o'qiydi)."""
    f = o._bitta(cur, "SELECT id, tur FROM omb_faktura WHERE kalit=%s", (doc["kalit"],))
    doc["id"], bor = f["id"] if f else None, {}
    if f:
        for r in o._q(cur, "SELECT kalit, holat, soni FROM omb_faktura_qator WHERE faktura_id=%s ORDER BY id",
                      (f["id"],)):
            bor.setdefault(r["kalit"], []).append((r["holat"], o._d(r["soni"])))
    # Shu firmaning boshqa raqamli hujjati, summasi bir xil — ehtimol o'sha yukning ikkinchi hujjati.
    doc["oxshash"] = next((r for r in o._q(cur, "SELECT tur, raqam, sana, qiymat, kalit FROM omb_faktura WHERE stir=%s",
                                           (doc["stir"],))
                           if r["kalit"] != doc["kalit"] and abs(o._d(r["qiymat"]) - doc["qiymat"]) <= 1
                           and abs((o.sana_oqi(r["sana"]) - doc["sana"]).days) <= 45), None)
    tovar = {int(t["id"]): t for t in o._q(cur, "SELECT * FROM omb_tovar WHERE aktiv=1")}
    nomlar = [(i, t["nomi"]) for i, t in tovar.items()]
    eslab = {}
    for r in o._q(cur, "SELECT stir, kalit, tovar_id, koeff FROM omb_faktura_nom"):
        eslab.setdefault(r["kalit"], {})[r["stir"]] = r
    doc["narxlar"] = oxirgi_narxlar(cur, doc["id"])
    for q in doc["qatorlar"]:
        q["bor"] = bor.get(q["kalit"], [])
        q["qoldi"] = max(o.NOL, o._d(q["soni"]) - sum((n for _, n in q["bor"]), o.NOL))
        q.update(tid=None, koeff=None, tasdiq=False, emas=False)
        e = eslab.get(q["nom_kalit"], {})
        oz = e.get(doc["stir"])
        r = oz or next(iter(e.values()), None)          # boshqa firmada shu nom — taklif, tasdiqsiz
        if r and r["tovar_id"] is None:
            q["emas"] = q["tasdiq"] = bool(oz)
        elif r and int(r["tovar_id"]) in tovar:
            q.update(tid=int(r["tovar_id"]), koeff=o._d(r["koeff"]), tasdiq=bool(oz))
        else:
            q["tid"] = nom_taklif(q["nomi"], nomlar)
            if q["tid"]:
                q["koeff"] = koeff_taklif(q, tovar[q["tid"]])
            else:
                q["emas"] = bool(_JIHOZ.search(q["nomi"]))
    return doc


def _narx_qoy(cur, tovar_id, birlik_narx):
    """Eski faktura: shu tovarning NARXSIZ partiyalariga narx yoziladi, qoldiq o'zgarmaydi."""
    for p in o._q(cur, "SELECT id, boshlangich FROM omb_partiya WHERE tovar_id=%s AND birlik_narx IS NULL",
                  (tovar_id,)):
        cur.execute("UPDATE omb_partiya SET birlik_narx=%s, narx_jami=%s WHERE id=%s",
                    (birlik_narx, (birlik_narx * o._d(p["boshlangich"])).quantize(Decimal("0.01")), p["id"]))
        cur.execute("UPDATE omb_harakat SET birlik_narx=%s WHERE partiya_id=%s AND birlik_narx IS NULL",
                    (birlik_narx, p["id"]))


def bolak_narxi(doc, q, soni, koeff, qqs=False):
    """(shu bo'lakning puli, 1 ombor birligi narxi)"""
    pul = (summa(doc, q, qqs) * o._d(soni) / o._d(q["soni"])).quantize(Decimal("0.01"))
    return pul, (pul / (o._d(soni) * o._d(koeff))).quantize(o._ANIQLIK)


def saqla(cur, doc, bolaklar, faqat_narx=False, qqs=False, kim=None):
    """Tayyor qatorlarni yozadi: hammasi yoki hech biri (chaqiruvchi rollback qiladi).
    bolaklar: [{q, soni, tid, koeff, emas, lot, srok, kod}]. Qaytaradi: {kirim, narx, emas} sonlari."""
    o._qulf(cur)
    f = o._bitta(cur, "SELECT id FROM omb_faktura WHERE kalit=%s", (doc["kalit"],))
    if f:
        fid = f["id"]
    else:
        cur.execute("""INSERT INTO omb_faktura (kalit, tur, raqam, sana, stir, firma, qiymat, kim, yozilgan)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (doc["kalit"], doc["tur"], doc["raqam"][:64], doc["sana"], doc["stir"],
                     o._matn(doc["firma"], 190), doc["qiymat"], o._matn(kim, 120), o._hozir()))
        fid = cur.lastrowid
    bor = {}
    for r in o._q(cur, "SELECT kalit, soni FROM omb_faktura_qator WHERE faktura_id=%s", (fid,)):
        bor[r["kalit"]] = bor.get(r["kalit"], o.NOL) + o._d(r["soni"])
    n = {"kirim": 0, "narx": 0, "emas": 0}
    for b in bolaklar:
        q, soni = b["q"], o.miqdor_oqi(b["soni"], "Soni")
        bor[q["kalit"]] = bor.get(q["kalit"], o.NOL) + soni
        if bor[q["kalit"]] > o._d(q["soni"]):
            raise ValueError(f"{q['tr']}-qator allaqachon kiritilgan yoki soni fakturadagidan ko'p: {q['nomi'][:60]}")
        tid = koeff = pid = narx = None
        if b["emas"]:
            holat = "emas"
        else:
            holat, tid, koeff = "narx" if faqat_narx else "kirim", int(b["tid"]), o.miqdor_oqi(b["koeff"], "Nechta")
            pul, narx = bolak_narxi(doc, q, soni, koeff, qqs)
            if faqat_narx:
                _narx_qoy(cur, tid, narx)
            else:
                try:
                    pid = o.kirim(cur, tid, miqdor=soni * koeff, lot=b["lot"], srok=b["srok"], narx_jami=pul,
                                  yetkazuvchi=doc["firma"], faktura=doc["raqam"], kim=kim)
                    if b.get("kod"):
                        o.kod_bogla(cur, b["kod"], tid)
                except ValueError as e:
                    raise ValueError(f"{q['tr']}-qator: {e}")
        cur.execute("""INSERT INTO omb_faktura_qator (faktura_id, kalit, holat, soni, tovar_id, partiya_id,
                           birlik_narx, kim, sana) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (fid, q["kalit"], holat, soni, tid, pid, narx, o._matn(kim, 120), o._hozir()))
        cur.execute("DELETE FROM omb_faktura_nom WHERE stir=%s AND kalit=%s", (doc["stir"], q["nom_kalit"]))
        cur.execute("INSERT INTO omb_faktura_nom (stir, kalit, nomi, tovar_id, koeff) VALUES (%s,%s,%s,%s,%s)",
                    (doc["stir"], q["nom_kalit"], q["nomi"][:255], tid, koeff))
        n[holat] += 1
    return n


def eskimi(doc, bugun=None):
    """10 kundan eski hujjat: qutilari ehtimol allaqachon omborda — «faqat narxi» taklif qilinadi."""
    return ((bugun or datetime.date.today()) - doc["sana"]).days > 10

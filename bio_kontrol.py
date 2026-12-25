# -*- coding: utf-8 -*-
"""
Bioximiya kontroli (QC): shtrix-kod, tanish va natijani avtomatik yozish.

BK-280 ning o'z QC menyusi LIS ga HECH NARSA yubormaydi (CRYSTAL dasturida Listrans faqat
namuna oynalarida ishlatiladi). Shuning uchun kontrol ODDIY NAMUNA sifatida qo'yiladi:
flakondagi yorliq skanerlanadi → LIS nomi va tahlillarini qaytaradi → natija kelganda shu
modul uni bemor natijasidan ajratib, qc_results ga yozadi.

Shtrix-kod (12 raqam):  99 + lot id (7 xona) + 90 + daraja      masalan 990000007901
  * «99» — bemor barkodi YYMMDD… bilan boshlanadi, 2099-yilgacha to'qnashmaydi;
  * oxirgi 3 raqam DSR da namuna raqami bo'lib ketadi, shuning uchun nol bo'lmasligi shart.

Barkodsiz qo'yilsa — nomi bo'yicha («kon norma», «Kantrol patalogiya» …) taniladi.
tkinter ishlatilmaydi: modul fon xizmatida (bk280_listener --xizmat) ham ishlaydi.
"""
import re
from datetime import datetime, timedelta

import bio_protokol as _bp

MANBA = "BK-280"
MAQSADSIZ = "maqsad kiritilmagan"
# «Skanerda» belgisi qo'yilmagan (NULL) parametr uchun: kundalik kontrolda o'lchanadiganlar.
# Hammasi yuborilsa har kontrolda 16+ tahlil reagenti ketardi.
ODATIY = ("233", "254", "267", "272", "310", "313", "317", "323")
DARAJA_NOMI = {1: "norma", 2: "patologiya", 3: "patologiya 2"}
TAKROR_KUN = 3       # analizator eski natijalarni qayta-qayta yuboradi (shu kunlar ichida bir xil qiymat = takror)


# ─────────────────────────── SHTRIX-KOD VA TANISH ─────────────────
def kod_yasa(lot_id, level) -> str:
    return f"99{int(lot_id):07d}{900 + daraja(level)}"


def kod_lot(kod):
    """Shtrix-kod kontrolniki bo'lsa — lot id, aks holda None."""
    m = re.fullmatch(r"99(\d{7})90[1-9]", (kod or "").strip())
    return int(m.group(1)) if m else None


def daraja(level) -> int:
    m = re.search(r"[1-9]", str(level or ""))
    return int(m.group(0)) if m else 1


_YORDAMCHI = re.compile(r"k[ao]n|k[ao]nt\w*|control\w*|[hx]\w{2,4}n|qc|nazorat|serum|lot|level|№?\d+")
_NORMA = re.compile(r"norm[ao]?l?|n[ao]rma")
_PATO = re.compile(r"p[ao]t|p[ao]t[ao]|p[ao]t[ao]l\w*|p[ao]t[ao]\w*g[iy]\w*")
_KIRILL = str.maketrans("абвгдезиклмнопрстухя", "abvgdeziklmnoprstuxa")


def _sozlar(nom) -> list:
    s = (nom or "").lower().translate(_KIRILL)
    return re.findall(r"[a-z]+|\d+", s)


def nom_darajasi(nom):
    """«kon norma» → 1, «Kantrol patalogiya» → 2, kontrol bo'lmasa None.
    HAMMA so'z tanish bo'lishi shart: «Normatova», «Norma Karimova» — bemor."""
    n = p = False
    for s in _sozlar(nom):
        if _NORMA.fullmatch(s):
            n = True
        elif _PATO.fullmatch(s):
            p = True
        elif not _YORDAMCHI.fullmatch(s):
            return None
    return 1 if n and not p else 2 if p and not n else None


def kontrolmi(sample_id, nom="") -> bool:
    """Bu natija kontrolnikimi (bazasiz, tez): bemor deb qaralmasin."""
    if kod_lot(sample_id):
        return True
    return not (sample_id or "").strip() and nom_darajasi(nom) is not None


# ─────────────────────────── BAZA ─────────────────────────────────
def ulan():
    import mysql.connector
    from monoblok_db_config import DB_CONFIG
    return mysql.connector.connect(**{**DB_CONFIG, "connection_timeout": 5})


def _q(cur, sql, args=()):
    cur.execute(sql, args)
    ustun = [d[0] for d in cur.description]
    return [r if isinstance(r, dict) else dict(zip(ustun, r)) for r in cur.fetchall()]


def ustun_tayyorla(conn):
    """qc_lot_params.skanerda (NULL — odatiy ro'yxat bo'yicha). Faqat QC oynasi chaqiradi."""
    cur = conn.cursor()
    cur.execute("""SELECT COUNT(*) FROM information_schema.columns WHERE table_schema = DATABASE()
                   AND table_name = 'qc_lot_params' AND column_name = 'skanerda'""")
    if not cur.fetchone()[0]:
        cur.execute("ALTER TABLE qc_lot_params ADD COLUMN skanerda TINYINT NULL DEFAULT NULL")
        conn.commit()
    cur.close()


def param_kodi(nomi):
    """Lot parametri nomi → kanonik kanal kodi («Xolesterin» → 254) yoki None."""
    s = (nomi or "").lower()
    if "siydik kislot" in s or "mochevaya kislota" in s:
        return "310"
    if "xolester" in s and not re.search(r"hdl|ldl|lpvp|lpnp|zich", s):
        return "254"
    k = _bp.worklist_codes_for_tahlil(None, nomi or "")
    return str(k[0]) if k else None


def parametrlar(cur, lot_id) -> dict:
    """{kanal_kodi: lot parametri}; bir kodga ikki parametr bo'lsa — birinchisi."""
    out = {}
    for r in _q(cur, "SELECT * FROM qc_lot_params WHERE lot_id=%s ORDER BY id", (lot_id,)):
        k = param_kodi(r["parameter_name"])
        if k and k not in out:
            out[k] = r
    return out


def skanerdami(kod, param) -> bool:
    b = param.get("skanerda")
    return kod in ODATIY if b is None else bool(b)


def _lot(cur, lot_id):
    r = _q(cur, "SELECT * FROM qc_lots WHERE id=%s AND analyzer_type='biochemistry'", (lot_id,))
    return r[0] if r else None


def lot_nomi(lot) -> str:
    """Analizator ekranida chiqadigan nom — barkodsiz ham shu nom bo'yicha taniladi."""
    return f"KONTROL {DARAJA_NOMI.get(daraja(lot['level']), 'norma').upper()} {lot['lot_number']}"


def aniqla(cur, sample_id, nom):
    """Natija qaysi kontrol lotiniki. Kontrol bo'lmasa yoki lot ochilmagan bo'lsa — None."""
    lid = kod_lot(sample_id)
    if lid:
        return _lot(cur, lid)
    if (sample_id or "").strip():
        return None                              # bemor barkodi — nomi qanday bo'lishidan qat'i nazar
    lotlar = _q(cur, "SELECT * FROM qc_lots WHERE analyzer_type='biochemistry' ORDER BY id DESC")
    soz = _sozlar(nom)
    for r in lotlar:
        if soz and _sozlar(r.get("control_name")) == soz:
            return r
    d = nom_darajasi(nom)
    if d is None:
        return None
    mos = [r for r in lotlar if daraja(r["level"]) == d]
    for r in mos:
        if str(r["lot_number"]).lower() in soz:
            return r
    return mos[0] if mos else None               # eng yangi ochilgan lot


# ─────────────────────────── SKANER SO'ROVIGA JAVOB ───────────────
def buyurtma(cur, sample_id):
    """bio_protokol.lookup_order shaklidagi «buyurtma» — kontrol nomi va tahlillari."""
    lot = _lot(cur, kod_lot(sample_id))
    if not lot:
        return None
    tests = [{"test_id": None, "nomi": _bp.CANONICAL_TESTS[k][0], "guruh": "BIO"}
             for k, p in parametrlar(cur, lot["id"]).items() if skanerdami(k, p)]
    # Yosh va jins to'ldirilgan: analizator bo'sh sanani o'qiy olmay yopilib qolishi mumkin
    return {"patient": {"bemor_id": None, "fish": lot_nomi(lot), "yosh": 30, "jins": "Erkak",
                        "tugilgan_sana": None, "telefon": "", "order_id": None,
                        "sample_id": sample_id, "sana_vaqt": datetime.now(), "kontrol_lot": lot["id"]},
            "tests": tests}


# ─────────────────────────── BAHOLASH ─────────────────────────────
def evaluate_westgard(values, target, sd):
    """(holat, qoida) — oxirgi qiymat bo'yicha. values eski → yangi tartibda."""
    if not values or sd <= 0:
        return 'in_control', ''
    n = len(values)
    zs = [(v - target) / sd for v in values]
    last_z = zs[-1]
    if abs(last_z) > 3.0:
        return 'out_of_control', '1-3s'
    if abs(last_z) > 2.0:
        if n >= 2 and abs(zs[-2]) > 2.0:
            if (zs[-1] > 0 and zs[-2] > 0) or (zs[-1] < 0 and zs[-2] < 0):
                return 'out_of_control', '2-2s'
        if n >= 2 and abs(zs[-1] - zs[-2]) > 4.0:
            return 'out_of_control', 'R-4s'
        return 'warning', '1-2s'
    if n >= 4:
        last4 = zs[-4:]
        if all(z > 1.0 for z in last4) or all(z < -1.0 for z in last4):
            return 'out_of_control', '4-1s'
    if n >= 10:
        last10 = zs[-10:]
        if all(z > 0 for z in last10) or all(z < 0 for z in last10):
            return 'out_of_control', '10x'
    return 'in_control', ''


def _maqsad(p):
    t, s = p.get("target_value"), p.get("sd_value")
    return (float(t), float(s)) if t and s and float(s) > 0 else None


def _baho(qiymatlar, p):
    m = _maqsad(p)
    if not m:
        return "in_control", MAQSADSIZ
    return evaluate_westgard(qiymatlar, *m)


def qayta_baho(cur, param_id) -> int:
    """Maqsad/SD o'zgarganda shu parametrning hamma natijalarini qayta baholaydi."""
    p = _q(cur, "SELECT * FROM qc_lot_params WHERE id=%s", (param_id,))
    if not p:
        return 0
    rows = _q(cur, "SELECT id, measured_value FROM qc_results WHERE lot_param_id=%s ORDER BY measured_at, id",
              (param_id,))
    q = []
    for r in rows:
        q.append(float(r["measured_value"]))
        holat, qoida = _baho(q[-10:], p[0])
        cur.execute("UPDATE qc_results SET westgard_status=%s, note=%s WHERE id=%s", (holat, qoida or None, r["id"]))
    return len(rows)


# ─────────────────────────── NATIJANI YOZISH ──────────────────────
def _son(v):
    try:
        return round(float(str(v).replace(",", ".")), 4)
    except ValueError:
        return None


def yoz(conn, res, vaqt=None, lot=None) -> dict:
    """bio_protokol.parse_message natijasi → qc_results. Kontrol bo'lmasa None.
    {'lot':…, 'yangi': [{kod, nomi, qiymat, holat, qoida, maqsad, sd, boshqa}]}
    lot berilsa — faqat shu lotga tegishli bo'lsa yoziladi (tarixdan yuklash)."""
    if not kontrolmi(res.get("sample_id"), res.get("name")) and not res.get("name"):
        return None
    cur = conn.cursor()
    try:
        topildi = aniqla(cur, res.get("sample_id"), res.get("name"))
        if not topildi or (lot and int(topildi["id"]) != int(lot)):
            return None
        vaqt = (vaqt or datetime.now()).replace(microsecond=0)
        params = parametrlar(cur, topildi["id"])
        yangi = []
        for kod, t in res.get("tests", {}).items():
            q = _son(t.get("value"))
            if q is None or kod not in _bp.CANONICAL_TESTS:
                continue
            p = params.get(kod)
            if not p:                            # lotda yo'q tahlil o'lchandi (masalan TG) — parametr ochiladi
                nomi = _bp.canonical_name(kod)
                cur.execute("INSERT INTO qc_lot_params (lot_id, parameter_name, unit) VALUES (%s,%s,%s)",
                            (topildi["id"], nomi, t.get("unit") or ""))
                p = params[kod] = {"id": cur.lastrowid, "parameter_name": nomi}
            # Analizator har safar shu namunaning HAMMA eski natijalarini qayta yuboradi
            atrof = timedelta(days=TAKROR_KUN)
            if any(abs(float(r["measured_value"]) - q) < 0.00006 for r in _q(
                    cur, "SELECT measured_value FROM qc_results WHERE lot_param_id=%s AND measured_at BETWEEN %s AND %s",
                    (p["id"], vaqt - atrof, vaqt + atrof))):
                continue
            eski = _q(cur, """SELECT measured_value FROM qc_results WHERE lot_param_id=%s AND measured_at <= %s
                              ORDER BY measured_at DESC, id DESC LIMIT 9""", (p["id"], vaqt))
            tarix = [float(r["measured_value"]) for r in reversed(eski)] + [q]
            holat, qoida = _baho(tarix, p)
            cur.execute("""INSERT INTO qc_results (lot_param_id, measured_value, measured_at, source, westgard_status, note)
                           VALUES (%s,%s,%s,%s,%s,%s)""", (p["id"], q, vaqt, MANBA, holat, qoida or None))
            m = _maqsad(p)
            yangi.append({"kod": kod, "nomi": p["parameter_name"], "qiymat": q, "holat": holat, "qoida": qoida,
                          "maqsad": m and m[0], "sd": m and m[1]})
        if any(e["holat"] == "out_of_control" for e in yangi):
            almashgan = _almashgan(cur, topildi, params, vaqt)
            for e in yangi:
                e["boshqa"] = almashgan
        conn.commit()
        return {"lot": topildi, "yangi": yangi}
    except Exception:
        conn.rollback()
        raise
    finally:
        cur.close()


def _almashgan(cur, lot, params, vaqt):
    """Shu soatdagi natijalar boshqa darajadagi kontrolga yaqinmi — o'sha kontrol nomi (flakon
    almashgan). Bitta tahlilning o'zi dalil emas (temir balandligi kalibrovkadan ham bo'ladi):
    kamida 3 ta tahlil bo'lsin va kamida 3/4 qismi boshqasiga yaqin chiqsin."""
    oxirgi = {}
    for kod, p in params.items():
        r = _q(cur, """SELECT measured_value FROM qc_results WHERE lot_param_id=%s AND measured_at BETWEEN %s AND %s
                       ORDER BY measured_at DESC, id DESC LIMIT 1""", (p["id"], vaqt - timedelta(hours=1), vaqt))
        if r and _maqsad(p):
            oxirgi[kod] = float(r[0]["measured_value"])
    d = daraja(lot["level"])
    for r in _q(cur, "SELECT * FROM qc_lots WHERE analyzer_type='biochemistry' ORDER BY id DESC"):
        if daraja(r["level"]) == d:
            continue
        juft = [(q, _maqsad(params[k])[0], m[0]) for k, p in parametrlar(cur, r["id"]).items()
                if k in oxirgi and (m := _maqsad(p)) for q in [oxirgi[k]]]
        yaqin = sum(abs(q - u) < abs(q - o) for q, o, u in juft)
        if len(juft) >= 3 and yaqin * 4 >= len(juft) * 3:
            return lot_nomi(r)
    return None


def ogoh_matni(e) -> str:
    """Chegaradan chiqqan bitta natija — oyna uchun qator."""
    s = f"{e['nomi']}: {e['qiymat']:g}   (maqsad {e['maqsad']:g} ± {e['sd']:g}, qoida {e['qoida']})"
    if e.get("boshqa"):
        s += f"\n      Natijalar «{e['boshqa']}» ga yaqin — flakonlar almashgan bo'lishi mumkin"
    return s


# ─────────────────────────── OMBOR ────────────────────────────────
def ombordan_yech(conn, natija) -> int:
    """Kontrolga ketgan reagentni ombordan yechadi (tur «qc»). Ombor hisobi yoqilmagan yoki
    tahlilga reagent bog'lanmagan bo'lsa — hech narsa qilmaydi. Yechilgan tahlillar soni."""
    import ombor_yadro as om
    cur = conn.cursor(dictionary=True)
    try:
        if not om.boshlanish(cur):
            return 0
        conn.commit()                            # _qulf tranzaksiyaning birinchi so'rovi bo'lishi shart
    except Exception:
        conn.rollback()
        return 0                                 # ombor jadvallari yo'q
    finally:
        cur.close()
    n = 0
    for e in natija["yangi"]:
        # Bilirubinning ikkala qismi LIMS da bitta tahlil — reagenti bir marta yechiladi
        tid = None if e["kod"] == "321" else _bp.canonical_tahlil_id(e["kod"])
        if not tid:
            continue
        cur = conn.cursor(dictionary=True)
        try:
            om.tranzaksiya(conn)
            om._qulf(cur)
            retsept = om.retseptlar(cur).get(int(tid)) or {}
            for tovar_id, miqdor in retsept.items():
                om.chiqim(cur, "qc", miqdor, tovar_id=tovar_id, tahlil_id=tid, kim=MANBA,
                          sabab=lot_nomi(natija["lot"]))
            conn.commit()
            n += bool(retsept)
        except Exception as x:                   # qoldiq yetmadi va h.k. — kontrol natijasiga ta'sir qilmasin
            conn.rollback()
            print(f"[bio_kontrol] ombor: {e['nomi']}: {x}")
        finally:
            cur.close()
    return n


# ─────────────────────────── ESKI NATIJALARDAN YUKLASH ────────────
def tarixdan(conn, papkalar, lot_id, kunlar=30, hozir=None) -> dict:
    """RAW fayllardan kontrol natijalarini yuklaydi (ombor yechilmaydi, ogohlantirish yo'q)."""
    import os
    hozir = hozir or datetime.now()
    dan = hozir - timedelta(days=kunlar)
    fayllar = {}
    for papka in papkalar:
        for ildiz, _d, nomlar in os.walk(papka):
            for f in nomlar:
                m = re.search(r"bk280_raw_(\d{8}_\d{6})", f)
                if m and f.endswith(".txt"):
                    v = datetime.strptime(m.group(1), "%Y%m%d_%H%M%S")
                    if v >= dan:
                        fayllar[f] = (v, os.path.join(ildiz, f))
    out = {"fayl": 0, "yangi": 0}
    for v, yol in sorted(fayllar.values()):
        with open(yol, "r", encoding="utf-8", errors="replace") as fh:
            res = _bp.parse_message(fh.read())
        n = yoz(conn, res, v, lot=lot_id)
        if n:
            out["fayl"] += 1
            out["yangi"] += len(n["yangi"])
    return out


# ─────────────────────────── YORLIQ ───────────────────────────────
_CODE128 = (
    "212222222122222221121223121322131222122213122312132212221213221312231212112232122132122231113222"
    "123122123221223211221132221231213212223112312131311222321122321221312212322112322211212123212321"
    "232121111323131123131321112313132113132311211313231113231311112133112331132131113123113321133121"
    "313121211331231131213113213311213131311123311321331121312113312311332111314111221411431111111224"
    "111422121124121421141122141221112214112412122114122411142112142211241211221114413111241112134111"
    "111242121142121241114212124112124211411212421112421211212141214121412121111143111341131141114113"
    "114311411113411311113141114131311141411131211412211214211232")


def code128(raqamlar) -> list:
    """Code128-C chiziqlar: [True/False, …] — har biri bir modul."""
    s = str(raqamlar)
    if not s.isdigit() or len(s) % 2:
        raise ValueError("Code128-C faqat juft sonli raqam uchun")
    v = [105] + [int(s[i:i + 2]) for i in range(0, len(s), 2)]
    v.append((105 + sum(i * x for i, x in enumerate(v[1:], 1))) % 103)
    eni = "".join(_CODE128[x * 6:x * 6 + 6] for x in v) + "2331112"
    out = []
    for i, w in enumerate(eni):
        out += [i % 2 == 0] * int(w)
    return out


def yorliq_rasmi(lot, eni=320, boyi=240):
    """Flakon yorlig'i (PIL rasm): shtrix-kod, raqami, nomi, lot va muddat."""
    from PIL import Image, ImageDraw, ImageFont
    kod = kod_yasa(lot["id"], lot["level"])
    m = code128(kod)
    bir = max(1, (eni - 4) // (len(m) + 14))     # butun nuqta: chiziq kengligi bir tekis bo'lsin
    im = Image.new("L", (eni, boyi), 255)
    d = ImageDraw.Draw(im)
    x0, y0, h = (eni - bir * len(m)) // 2, max(4, boyi // 30), int(boyi * 0.44)
    for i, qora in enumerate(m):
        if qora:
            d.rectangle([x0 + i * bir, y0, x0 + i * bir + bir - 1, y0 + h], fill=0)

    def yoz_(matn, y, olcham, qalin):
        while olcham > 6:
            f = ImageFont.truetype("arialbd.ttf" if qalin else "arial.ttf", olcham)
            w = d.textlength(matn, font=f)
            if w <= eni - 6:
                break
            olcham -= 1
        d.text(((eni - w) / 2, y), matn, font=f, fill=0)

    birlik = boyi / 100
    muddat = lot.get("expiry_date")
    yoz_(kod, y0 + h + 1.5 * birlik, int(10 * birlik), False)
    yoz_("KONTROL " + DARAJA_NOMI.get(daraja(lot["level"]), "").upper(), y0 + h + 13 * birlik, int(15 * birlik), True)
    yoz_(f"Lot {lot['lot_number']}" + (f"  •  {muddat:%d.%m.%Y} gacha" if hasattr(muddat, "strftime") else ""),
         y0 + h + 31 * birlik, int(12 * birlik), False)
    return im


def qogoz_yuzasi(printer) -> float:
    """Printerda sozlangan qog'oz yuzasi, mm² (bilib bo'lmasa — juda katta son)."""
    try:
        import win32ui
        dc = win32ui.CreateDC()
        dc.CreatePrinterDC(printer)
        try:
            return dc.GetDeviceCaps(8) / dc.GetDeviceCaps(88) * dc.GetDeviceCaps(10) / dc.GetDeviceCaps(90) * 645.16
        finally:
            dc.DeleteDC()
    except Exception:
        return 1e9


def yorliq_chop(lot, printer, nusxa=1, fayl=None):
    """Yorliqni printerga (GDI) yuboradi. Katta qog'ozda (A4) — chap yuqorida 50×30 mm.
    fayl — sinov uchun («Microsoft Print to PDF»)."""
    import win32ui
    from PIL import ImageWin
    dc = win32ui.CreateDC()
    dc.CreatePrinterDC(printer)
    try:
        w, h = dc.GetDeviceCaps(8), dc.GetDeviceCaps(10)            # HORZRES, VERTRES
        dx, dy = dc.GetDeviceCaps(88), dc.GetDeviceCaps(90)         # LOGPIXELSX/Y
        eni, boyi = min(w, int(50 / 25.4 * dx)), min(h, int(30 / 25.4 * dy))
        dib = ImageWin.Dib(yorliq_rasmi(lot, eni, boyi).convert("RGB"))
        dc.StartDoc(lot_nomi(lot), fayl) if fayl else dc.StartDoc(lot_nomi(lot))
        for _ in range(max(1, int(nusxa))):
            dc.StartPage()
            dib.draw(dc.GetHandleOutput(), (0, 0, eni, boyi))
            dc.EndPage()
        dc.EndDoc()
    finally:
        dc.DeleteDC()

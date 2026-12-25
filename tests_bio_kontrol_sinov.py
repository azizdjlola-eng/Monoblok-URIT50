# -*- coding: utf-8 -*-
"""
Bioximiya kontroli sinovi (bio_kontrol.py): shtrix-kod, nom bo'yicha tanish, skaner javobi,
takror natijalar, Westgard, yorliq. Jonli bazaga ULANMAYDI — xotiradagi SQLite.

    py -3 -X utf8 tests_bio_kontrol_sinov.py
    py -3 -X utf8 tests_bio_kontrol_sinov.py --baza     shu kompyuterdagi MySQL da, vaqtinchalik bazalarda
                                                        (LIMS_PAPKA — tests/_sinov_db.py turgan LIMS papkasi)
"""
import datetime as dt
import os
import sqlite3
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
import bio_kontrol as bk
import bio_protokol as bp

BAZA = "--baza" in sys.argv
OK = XATO = 0


def tek(nom, haqiqiy, kutilgan=True):
    global OK, XATO
    if haqiqiy == kutilgan:
        OK += 1
    else:
        XATO += 1
        print(f"  ✗ {nom}: kutilgan {kutilgan!r}, chiqdi {haqiqiy!r}")


class Kursor:
    def __init__(self, c, dictionary=False):
        self.c, self.d = c.cursor(), dictionary

    def execute(self, sql, args=()):
        self.c.execute(sql.replace("%s", "?").replace(" FOR UPDATE", ""),
                       [a.strftime("%Y-%m-%d %H:%M:%S") if isinstance(a, dt.datetime) else a for a in args])

    def fetchall(self):
        r = self.c.fetchall()
        return [dict(zip([x[0] for x in self.c.description], q)) for q in r] if self.d else r

    description = property(lambda s: s.c.description)
    lastrowid = property(lambda s: s.c.lastrowid)

    def close(self):
        self.c.close()


class Ulanish:
    def __init__(self):
        self.c = sqlite3.connect(":memory:")
        self.c.executescript("""
            CREATE TABLE qc_lots(id INTEGER PRIMARY KEY, lot_number TEXT, analyzer_type TEXT, level TEXT,
                                 expiry_date TEXT, description TEXT, control_name TEXT);
            CREATE TABLE qc_lot_params(id INTEGER PRIMARY KEY, lot_id INT, parameter_name TEXT,
                                       target_value REAL, sd_value REAL, unit TEXT, skanerda INT);
            CREATE TABLE qc_results(id INTEGER PRIMARY KEY, lot_param_id INT, measured_value REAL, measured_at TEXT,
                                    source TEXT, westgard_status TEXT, note TEXT);
            INSERT INTO qc_lots VALUES (7,'046','biochemistry','Level 1',NULL,NULL,NULL),
                                       (8,'038','biochemistry','Level 2',NULL,NULL,NULL),
                                       (9,'111','hematology','Level 1',NULL,NULL,NULL);""")
        # Jonli bazadagi lot parametrlarining nomlari
        for lot in (7, 8):
            for n in ("Alanin aminotransferaza (ALT)", "Albumin", "Alfa-amilaza", "Alfa-amilaza pankreaticheskiy",
                      "Aspartat aminotransferaza (AST)", "Bog'langan bilirubin", "Gamma-glutamil transferaza (GGT)",
                      "Glyukoza", "Ishqoriy fosfataza (IF)", "Kaliy K", "Kalsiy Ca", "Kreatinin",
                      "Laktatdegidrogenaza (LDG)", "Magniy Mg", "Mochevina", "Natriy Na",
                      "Siydik kislota (Mochevaya kislota)", "Temir  Fe", "Umumiy bilirubin", "Umumiy oqsil",
                      "Xolesterin"):
                self.c.execute("INSERT INTO qc_lot_params(lot_id,parameter_name) VALUES (?,?)", (lot, n))

    def cursor(self, dictionary=False):
        return Kursor(self.c, dictionary)

    def commit(self):
        self.c.commit()

    def rollback(self):
        self.c.rollback()

    def soni(self, shart="1"):
        return self.c.execute(f"SELECT COUNT(*) FROM qc_results WHERE {shart}").fetchone()[0]


if BAZA:
    import atexit
    import mysql.connector
    import qc_module
    sys.path.insert(0, os.path.join(os.environ.get("LIMS_PAPKA", r"D:\AzizMedLine_LIMS"), "tests"))
    from _sinov_db import sinov_db
    _d = sinov_db()
    if _d["host"] not in ("127.0.0.1", "localhost"):
        sys.exit("Faqat shu kompyuterdagi MySQL da yuritiladi")
    _a = mysql.connector.connect(**_d)
    _bazalar, _ochiq = [], []

    def _tozala():
        for u in _ochiq:
            u.close()
        for nom in _bazalar:
            _a.cursor().execute(f"DROP DATABASE IF EXISTS {nom}")
    atexit.register(_tozala)

    class _Xom:
        """Sinovdagi `c.c.execute(...)` — SQLite dagidek darhol fetch qilinadigan so'rov."""
        def __init__(self, u):
            self.u = u

        def execute(self, sql, args=()):
            k = self.u.cursor(buffered=True)
            k.execute(sql.replace("?", "%s"), args)
            self.u.commit()                     # o'qish ham tranzaksiya ochadi — ALTER ni to'sib qo'yadi
            return k

    _SqliteUlanish = Ulanish

    class Ulanish:
        """Bo'sh bazada jadvallarni qc_module ning o'zi yaratadi, qatorlar SQLite dagidek."""
        soni = _SqliteUlanish.soni

        def __init__(self):
            nom = f"lab_sinov_kontrol_{len(_bazalar) + 1}"
            _a.cursor().execute(f"CREATE DATABASE {nom} CHARACTER SET utf8mb4")
            _bazalar.append(nom)
            self.ulan = lambda: mysql.connector.connect(**dict(_d, database=nom))
            qc_module._db_conn = self.ulan
            u = self.u = self.ulan()
            _ochiq.append(u)
            self.c = _Xom(u)
            # Eski baza: skanerda ustuni yo'q. Oyna ochilganda qo'shiladi, ikkinchi marta ham xatosiz
            asl, qc_module.bio_kontrol.ustun_tayyorla = bk.ustun_tayyorla, lambda conn: None
            tek("jadvallar", qc_module._ensure_qc_tables_sync())
            qc_module.bio_kontrol.ustun_tayyorla = asl
            bor = lambda: len(self.c.execute("SHOW COLUMNS FROM qc_lot_params LIKE 'skanerda'").fetchall())
            tek("eski bazada ustun yo'q", bor(), 0)
            if len(_bazalar) == 1:              # boshqa kompyuter jadvalni band qilib turibdi
                k = u.cursor(buffered=True)
                k.execute("SELECT * FROM qc_lot_params")
                b = dt.datetime.now()
                tek("band bo'lsa — qotmaydi", (qc_module._ensure_qc_tables_sync(), dt.datetime.now() - b < dt.timedelta(seconds=15)),
                    (False, True))
                u.commit()
            tek("ustun qo'shiladi", (qc_module._ensure_qc_tables_sync(), qc_module._ensure_qc_tables_sync(), bor()),
                (True, True, 1))
            s = _SqliteUlanish().c
            for j, ustunlar in (("qc_lots", "id,lot_number,analyzer_type,level"), ("qc_lot_params", "id,lot_id,parameter_name")):
                for q in s.execute(f"SELECT {ustunlar} FROM {j}"):
                    self.c.execute(f"INSERT INTO {j} ({ustunlar}) VALUES ({','.join('?' * len(q))})", q)

        def __getattr__(self, n):
            return getattr(self.u, n)


def xabar(nom, qiymatlar, barkod="7"):
    obx = "".join(f"OBX|{i}|NM|{k}|T{k}|{v}|U|0~1|N|||F||{v}|20261224101215||\r" for i, (k, v) in enumerate(qiymatlar, 1))
    return (f"MSH|^~\\&|BIOBASE|BK-280|||20261224101215||ORU^R01|1|P|2.3.1||||0||ASCII|||\r"
            f"PID|11||||{nom}|||O|||||||||||||||||||||||\r"
            f"OBR|7|{barkod}|7|BIOBASE^BK-280|N||20261224101215|||||||||||||||||||||||||||||||||||||||\r" + obx)


natija = lambda *a, **k: bp.parse_message(xabar(*a, **k))

# ── Shtrix-kod ──
K = bk.kod_yasa(7, "Level 1")
tek("kod", K, "990000007901")
tek("kod → lot", bk.kod_lot(K), 7)
tek("2-daraja kodi", bk.kod_yasa(8, "Level 2"), "990000008902")
for b in ("261225228906", "", None, "7", "99000000790", "990000007000", "046"):
    tek(f"bemor kodi {b}", bk.kod_lot(b), None)
tek("analizator parseri kodni barkod deb biladi", natija("X", [("272", "5")], K)["sample_id"], K)

# ── Nom bo'yicha tanish (haqiqiy arxivdagi yozilishlar) ──
for n in ("kon norma", "human norma", "Human Norma", "Kantrol norma", "human kon norma", "norma", "KONTROL NORMA 046", "кон норма", "humon norma",
          "humnan norma"):
    tek(n, bk.nom_darajasi(n), 1)
for n in ("kon patologiya", "kon patalogiya", "Kantrol patalogiya", "human patalogiya", "patolo", "pata", "kon pat", "контрол патология",
          "HUMAN PATAOLOGIYA", "human pataogiya", "human patologiay"):
    tek(n, bk.nom_darajasi(n), 2)
for n in ("Normatova Nargiza", "Normamatova", "Norma Karimova", "Patidinova Zulfiya", "standart", "stada", "kon", "",
          None, "Konov Alisher", "Kantemir", "norma patologiya", "Karimov Ali",
          "Normurodova Kumush", "human kon", "Patima Hasan", "Hasan Norma aka"):
    tek(f"bemor: {n}", bk.nom_darajasi(n), None)
tek("barkodli bemor «norma» deb yozilsa ham bemor", bk.kontrolmi("261225228906", "kon norma"), False)

# ── Skaner so'roviga javob ──
c = Ulanish()
od = bk.buyurtma(c.cursor(), K)
tek("ekrandagi nom", od["patient"]["fish"], "KONTROL NORMA 046")
kodlar = [a for a, *_ in bp.worklist_items(od, bp.DEFAULT_MODEL, code_map={})]
tek("odatiy tahlillar", sorted(kodlar), sorted(bk.ODATIY))
c.c.execute("UPDATE qc_lot_params SET skanerda=1 WHERE lot_id=7")
hammasi = bk.buyurtma(c.cursor(), K)
kodlar = [a for a, *_ in bp.worklist_items(hammasi, bp.DEFAULT_MODEL, code_map={})]
tek("hammasi belgilansa", len(kodlar) == len(set(kodlar)) and {"236", "246", "320", "321", "310", "254"} <= set(kodlar))
c.c.execute("UPDATE qc_lot_params SET skanerda=0 WHERE lot_id=7 AND parameter_name='Glyukoza'")
tek("belgi olinsa ketmaydi", "272" in [a for a, *_ in bp.worklist_items(bk.buyurtma(c.cursor(), K), bp.DEFAULT_MODEL, code_map={})], False)
q = bp.parse_qry(f"MSH|^~\\&|BIOBASE|BK-280|||20261224101215||QRY^Q02|1|P|2.3.1||||||ASCII|||\rQRD|20261224101215|R|D|1|||RD|{K}|OTH|||T|\rQRF|BK-280|||||RCT|COR|ALL||\r")
d = bp.build_dsr(q, hammasi, bp.DEFAULT_MODEL, code_map={})
dsp = {x.split("|")[1]: x.split("|")[3] for x in d.split("\r") if x.startswith("DSP|")}
tek("DSR hajmi", len(d) <= 1015)
tek("DSR: ism, tug'ilgan sana, jins, barkod, №", (dsp["3"], len(dsp["4"]), dsp["5"], dsp["21"], dsp["22"]),
    ("KONTROL NORMA 046", 14, "M", K, "901"))
tek("lot o'chirilgan", bk.buyurtma(c.cursor(), bk.kod_yasa(99, "Level 1")), None)
tek("gematologiya loti — bioximiya kodi emas", bk.buyurtma(c.cursor(), bk.kod_yasa(9, "Level 1")), None)

# ── Yozish va takrorlar ──
c = Ulanish()
t = dt.datetime(2026, 12, 24, 10, 12)
bir = [("233", "22.9309")]
n = bk.yoz(c, natija("kon norma", bir), t)
tek("birinchi natija", (n["lot"]["id"], [(e["kod"], e["qiymat"], e["qoida"]) for e in n["yangi"]]), (7, [("233", 22.9309, bk.MAQSADSIZ)]))
uch = bir + [("317", "46.4754"), ("310", "287.192")]
tek("keyingi xabarda faqat yangilari", len(bk.yoz(c, natija("kon norma", uch), t + dt.timedelta(seconds=20))["yangi"]), 2)
tek("soatlab keyin qayta yuborilgani", bk.yoz(c, natija("kon norma", uch), t + dt.timedelta(hours=5))["yangi"], [])
tek("qayta o'lchov — oxirgi qiymat yoziladi", [e["qiymat"] for e in bk.yoz(
    c, natija("kon norma", uch + [("233", "27.5")]), t + dt.timedelta(hours=5))["yangi"]], [27.5])
tek("undan keyin yana hammasi kelsa", bk.yoz(c, natija("kon norma", uch + [("233", "27.5")]), t + dt.timedelta(hours=6))["yangi"], [])
tek("eski fayl keyin o'qilsa ham takrorlanmaydi", bk.yoz(c, natija("kon norma", bir), t - dt.timedelta(minutes=5))["yangi"], [])
tek("barkod bilan", bk.yoz(c, natija("KONTROL PATOLOGIYA 038", [("272", "11.1")], bk.kod_yasa(8, "Level 2")), t)["lot"]["id"], 8)
tek("barkod nomdan ustun", bk.yoz(c, natija("kon norma", [("272", "11.3")], bk.kod_yasa(8, "Level 2")), t)["lot"]["id"], 8)
j = c.soni()
tek("bemor (barkodli)", bk.yoz(c, natija("Karimov Ali", [("272", "5")], "261225228906"), t), None)
tek("bemor (barkodsiz)", bk.yoz(c, natija("Karimov Ali", [("272", "5")]), t), None)
tek("bemordan hech narsa yozilmadi", c.soni(), j)
tek("lotda yo'q tahlil — parametr ochiladi", bk.yoz(c, natija("kon norma", [("308", "1.2")]), t)["yangi"][0]["nomi"], "Trigliserid")
tek("raqam bo'lmagan qiymat", bk.yoz(c, natija("kon norma", [("313", "----")]), t)["yangi"], [])
c.c.execute("UPDATE qc_lots SET control_name='BioRad L1' WHERE id=8")
tek("lotga biriktirilgan nom", bk.yoz(c, natija("biorad l1", [("323", "100")]), t)["lot"]["id"], 8)
c.c.execute("INSERT INTO qc_lots (id,lot_number,analyzer_type,level) VALUES (12,'099','biochemistry','Level 1')")
tek("yangi lot ochilsa «kon norma» — yangisiga", bk.yoz(c, natija("kon norma", [("323", "99")]), t)["lot"]["id"], 12)
tek("nomda eski lot raqami", bk.yoz(c, natija("KONTROL NORMA 046", [("323", "98")]), t)["lot"]["id"], 7)

# ── Baholash ──
c = Ulanish()
c.c.execute("UPDATE qc_lot_params SET target_value=4.81, sd_value=0.24 WHERE lot_id=7 AND parameter_name='Glyukoza'")
c.c.execute("UPDATE qc_lot_params SET target_value=11.7, sd_value=0.6 WHERE lot_id=8 AND parameter_name='Glyukoza'")
gl = lambda v, kun: bk.yoz(c, natija("kon norma", [("272", v)]), t + dt.timedelta(days=kun))["yangi"][0]
tek("chegarada", (gl("4.9", 0)["holat"]), "in_control")
tek("2SD dan oshdi", (lambda e: (e["holat"], e["qoida"]))(gl("5.35", 1)), ("warning", "1-2s"))
tek("ikki marta ketma-ket", (lambda e: (e["holat"], e["qoida"]))(gl("5.36", 2)), ("out_of_control", "2-2s"))
e = gl("11.4", 3)
tek("bitta tahlil — flakon almashgan demaydi", (e["holat"], e["boshqa"]), ("out_of_control", None))
for n_, a, b in (("Kreatinin", 114, 291), ("Mochevina", 8.92, 22.8), ("Temir  Fe", 20.4, 36)):
    for lot, v in ((7, a), (8, b)):
        c.c.execute("UPDATE qc_lot_params SET target_value=?, sd_value=? WHERE lot_id=? AND parameter_name=?", (v, v / 20, lot, n_))
e = bk.yoz(c, natija("kon norma", [("272", "11.5"), ("323", "285"), ("313", "22"), ("267", "35")]), t + dt.timedelta(days=9))["yangi"][-1]
tek("flakon almashgan", (e["holat"], e["boshqa"]), ("out_of_control", "KONTROL PATOLOGIYA 038"))
e = bk.yoz(c, natija("kon norma", [("272", "4.8"), ("323", "115"), ("313", "9"), ("267", "35.1")]), t + dt.timedelta(days=19))["yangi"][-1]
tek("faqat temir baland — almashgan emas", (e["holat"], e["boshqa"]), ("out_of_control", None))
e["boshqa"] = "KONTROL PATOLOGIYA 038"
tek("oyna matni", "flakonlar almashgan" in bk.ogoh_matni(e) and "20.4" in bk.ogoh_matni(e))
pid = c.c.execute("SELECT id FROM qc_lot_params WHERE lot_id=7 AND parameter_name='Glyukoza'").fetchone()[0]
c.c.execute("UPDATE qc_lot_params SET target_value=11, sd_value=5 WHERE id=?", (pid,))
tek("maqsad o'zgarsa hammasi qayta baholanadi", (bk.qayta_baho(c.cursor(), pid), c.soni(f"westgard_status='out_of_control' AND lot_param_id={pid}")), (6, 0))

# ── Bazasiz ombor: kontrol natijasiga xalaqit bermaydi ──
tek("ombor jadvallari yo'q", bk.ombordan_yech(c, {"lot": {"level": "Level 1", "lot_number": "046"}, "yangi": [e]}), 0)

# ── Haqiqiy ombor (faqat MySQL): kontrolga ketgan reagent yechiladi ──
if BAZA:
    import ombor_yadro as om
    c = Ulanish()
    k = c.cursor()
    om.jadval_yarat(k, c)
    glu, bil = (int(bp.canonical_tahlil_id(x)) for x in ("272", "320"))
    tov = {}
    for tid, nomi in ((glu, "Glyukoza"), (bil, "Bilirubin")):
        tov[tid] = om.tovar_qosh(k, nomi, "reagent", birlik="ml", qadoqda=100)
        om.kirim(k, tov[tid], qadoq=1, srok=dt.date.today() + dt.timedelta(days=300))
        om.retsept_qoy(k, tid, tov[tid], "0.3")
    c.commit()
    qol = lambda tid: (next(float(x["qoldiq"]) for x in om.partiyalar(k, tugagan_ham=True) if x["tovar_id"] == tov[tid]), c.commit())[0]
    n = bk.yoz(c, natija("kon norma", [("272", "5"), ("320", "12"), ("321", "5"), ("313", "9")]), t)
    tek("hisob yoqilmagan — yechilmaydi", (bk.ombordan_yech(c, n), qol(glu)), (0, 100.0))
    om.boshla(k)
    c.commit()
    u2 = c.ulan()
    u2.autocommit = True                         # LIS xizmati har safar yangi ulanish ochadi
    tek("glyukoza va bilirubin bir martadan", (bk.ombordan_yech(u2, n), qol(glu), qol(bil)), (2, 99.7, 99.7))
    u2.close()
    r = k.execute("SELECT tur, kim, sabab FROM omb_harakat WHERE tur='qc' LIMIT 1") or k.fetchall()
    c.commit()
    tek("daftarda kontrol nomi", r, [("qc", bk.MANBA, "KONTROL NORMA 046")])
    om.chiqim(k, "qc", "99.7", tovar_id=tov[glu])
    c.commit()
    tek("reagent tugagan bo'lsa ham natija qoladi, bilirubin yechiladi", (bk.ombordan_yech(c, n) >= 1, c.soni(), qol(bil)), (True, 4, 99.4))

# ── Tarixdan yuklash ──
c = Ulanish()
with tempfile.TemporaryDirectory() as p:
    for i, (nom, qiy) in enumerate((("kon norma", bir), ("kon norma", uch), ("kon patologiya", [("272", "11")]), ("Aliyev", uch))):
        with open(os.path.join(p, f"bk280_raw_20261224_10{i:02d}00.txt"), "w", encoding="utf-8", newline="") as f:
            f.write(xabar(nom, qiy))
    with open(os.path.join(p, "bk280_raw_20250101_100000.txt"), "w", encoding="utf-8") as f:
        f.write(xabar("kon norma", [("272", "4")]))
    tek("tarix", bk.tarixdan(c, [p, p], 7, 30, hozir=t + dt.timedelta(days=1)), {"fayl": 2, "yangi": 3})
    tek("tarix ikkinchi marta", bk.tarixdan(c, [p], 7, 30, hozir=t + dt.timedelta(days=1))["yangi"], 0)
tek("vaqti fayldan", str(c.c.execute("SELECT MIN(measured_at) FROM qc_results").fetchone()[0]), "2026-12-24 10:00:00")

# ── Oylik Word hisoboti (faqat MySQL): oy bo'yicha so'rov natijalarni topadi ──
if BAZA:
    import types
    from docx import Document
    c = Ulanish()
    for kun, q in ((1, "40"), (2, "42"), (40, "90")):       # 40 kun keyingisi boshqa oyniki
        bk.yoz(c, natija("kon norma", [("272", q)]), dt.datetime(2026, 11, 1, 9) + dt.timedelta(days=kun))
    asl = qc_module.__file__, os.startfile, sys.modules.get("monoblok_dastur")
    with tempfile.TemporaryDirectory() as p:
        qc_module.__file__, os.startfile = os.path.join(p, "qc_module.py"), lambda *_a: None
        sys.modules["monoblok_dastur"] = types.ModuleType("monoblok_dastur")    # OneDrive'ga yuborilmaydi
        try:
            jad = lambda oy: [[k.text for k in r.cells] for r in Document(
                qc_module._generate_qc_word_report_sync(7, oy)).tables[0].rows[1:]]
            tek("noyabr hisoboti", [(r[6], r[7]) for r in jad("2026-11") if r[6] != "0"], [("2", "41.0")])
            tek("dekabr hisoboti", [(r[6], r[7]) for r in jad("2026-12") if r[6] != "0"], [("1", "90.0")])
            tek("natijasiz oy", [r for r in jad("2026-10") if r[6] != "0"], [])
        finally:
            qc_module.__file__, os.startfile = asl[:2]
            sys.modules.pop("monoblok_dastur")
            if asl[2]:
                sys.modules["monoblok_dastur"] = asl[2]

# ── Yorliq ──
tek("modullar soni (12 raqam)", len(bk.code128(K)), 101)
try:
    from reportlab.graphics.barcode import code128 as rl
    for kod in (K, "990000008902", "261225228906", "000102030405", "959697989900"):
        b = rl.Code128(kod, barWidth=1, quiet=0)
        b.validate(); b.encode(); b.decompose()
        # reportlab: «A…Z» — chiziq, «a…z» — bo'shliq
        etalon = [ch.isupper() for ch in b.decomposed for _ in range(ord(ch.lower()) - 96)]
        tek(f"reportlab bilan bir xil {kod}", bk.code128(kod), etalon)
except ImportError:
    print("  (reportlab yo'q — chiziqlar solishtirilmadi)")
lot = {"id": 7, "lot_number": "046", "level": "Level 1", "expiry_date": dt.date(2027, 5, 31)}
for o in ((320, 240), (240, 160), (590, 354)):
    im = bk.yorliq_rasmi(lot, *o)
    qator = [im.getpixel((x, o[1] // 5)) < 128 for x in range(o[0])]
    x0, x1 = qator.index(True), o[0] - 1 - qator[::-1].index(True)
    bir_ = (x1 - x0 + 1) // 101
    tek(f"rasm {o}: chiziqlar aniq", [qator[x0 + i * bir_] for i in range(101)], bk.code128(K))
    tek(f"rasm {o}: chetida bo'sh joy", x0 >= 7 * bir_)

print(f"\n{OK} o'tdi, {XATO} xato")
sys.exit(bool(XATO))

# -*- coding: utf-8 -*-
"""
Norma seed — kod ichidagi hardcoded normalarni (eski TEST_NORMAS) BAZAGA ko'chiradi.

Maqsad (egasi talabi): normalar FAQAT bazadan olinsin — chunki norma o'zgaradi va
mijoz uni bazadan tahrirlashi kerak (kodda hardcoded bo'lsa iloji yo'q).

`norma_seed.json` — bir marta kod-lug'atdan ajratilgan norma ma'lumoti (84 ta).
Dastur startda `seed_normalar()` ni chaqiradi: DB da YO'Q normalarni qo'shadi
(idempotent — mavjudini o'zgartirmaydi, qiymatlar lug'atdagidek → xatti-harakat saqlanadi).
"""

import os
import sys
import csv
import json
import re


def _json_yol() -> str:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        for c in (base, os.path.join(base, "_internal")):
            p = os.path.join(c, "norma_seed.json")
            if os.path.exists(p):
                return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "norma_seed.json")


def _paket():
    """MIJOZ buildi (v1.0.73): ochiq seed yo'q — demo yoki (pullik litsenziyada) to'liq shifrlangan paket.
    (katalog, normalar) yoki None (paket modul/fayl yo'q — bizning build)."""
    try:
        from litsenziya import paket
        k, n, manba = paket.katalog_va_normalar()
        if manba:
            return k, n
    except Exception:
        pass
    return None


def normalar_yukla() -> list:
    p = _json_yol()
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    pk = _paket()
    return list(pk[1]) if pk else []


def _db_config() -> dict:
    """db_config ni baza_sozlama orqali (yoki zaxira) o'qiydi."""
    try:
        import baza_sozlama
        return baza_sozlama.oqi()
    except Exception:
        cfg = {"host": "127.0.0.1", "user": "root", "password": "azizmed2026",
               "database": "lab_tizim", "port": 3306}
        for base in (os.path.dirname(os.path.abspath(__file__)),):
            p = os.path.join(base, "db_config.txt")
            if os.path.exists(p):
                try:
                    with open(p, "r", encoding="utf-8") as f:
                        for line in f:
                            line = line.strip()
                            if not line or line.startswith("#") or "=" not in line:
                                continue
                            k, v = line.split("=", 1)
                            k = k.strip().upper(); v = v.strip()
                            if k in ("HOST", "DB_HOST"): cfg["host"] = v
                            elif k in ("USER", "DB_USER"): cfg["user"] = v
                            elif k in ("PASS", "DB_PASS", "PASSWORD"): cfg["password"] = v
                            elif k in ("DB", "DB_NAME", "DATABASE"): cfg["database"] = v
                            elif k in ("PORT", "DB_PORT"):
                                try: cfg["port"] = int(v)
                                except ValueError: pass
                except Exception:
                    pass
        return cfg


def seed_avto() -> int:
    """
    O'z ulanishini ochib normalarni seed qiladi (dastur startida chaqiriladi).
    Startni HECH QACHON to'smaydi (xato bo'lsa 0 qaytadi). Idempotent.
    """
    try:
        import mysql.connector
        cfg = _db_config()
        # TLS lokal bazada o'chiq — har ulanishga ~1 soniya qo'shardi (startni sekinlatardi)
        _h = str(cfg.get("host", "") or "").strip().lower()
        _ssl = {"ssl_disabled": True} if _h in ("127.0.0.1", "localhost", "::1", "") else {}
        conn = mysql.connector.connect(
            host=cfg["host"], user=cfg["user"], password=cfg["password"],
            database=cfg["database"], port=int(cfg.get("port", 3306)),
            connection_timeout=5, use_pure=True, **_ssl)
        try:
            _ensure_norma_table(conn)     # tahlillar_norma KAFOLATLI mavjud bo'lsin
            n1 = seed_normalar(conn)      # tahlillar_norma (normalar)
            normalar_yozuvini_tuzat(conn)  # «16< yosh» → «>16 yosh» (faqat mijoz o'zgartirmagan matn)
            ifa_normalarini_tuzat(conn)    # IFA «Manfiy/Musbat» → raqam (KP); noto'g'ri birliklar
            n2 = seed_katalog(conn)       # tahlillar (xizmat katalogi + narxlar)
            n3 = seed_mkb10(conn)         # mkb10 (XKT-10 tashxis lug'ati)
            n4 = seed_dorilar(conn)       # dorilar (retsept lug'ati, 18-BOSQICH)
            return n1 + n2 + n3 + n4
        finally:
            conn.close()
    except Exception:
        return 0


# ── Normalar yozuvi bir xil (v1.0.75, egasi 2026-10-10) ──────────────────────────────────────────
# Belgi doim raqamdan OLDIN: «16< yosh» → «>16 yosh». Natija (monoblok_dastur._parse_age_condition)
# ikkala tartibni ham bir xil tushunadi — ma'no o'zgarmaydi, faqat yozuv.
# Aniq almashtirishlar: seed matni AYNAN shu bo'lsa (mijoz tahrirlamagan) — ma'no tuzatishlari ham:
#   PSA «61< yosh» = 61 yoshdan KATTA edi (61 yoshli erkak hech bir qatorga tushmasdi) → «>60 yosh»;
#   Insulin «12< yosh qandli diabet» — tashxis sharti, yosh bo'yicha avtomatik qalin bo'lmasin;
#   AT-TPO «>50 yosh Ayol: 0.0-50.0» — «Ayol: 0.0-50.0» bilan aynan bir xil (ortiqcha qator);
#   GFR «90<» — hech qanday oraliq ajratilmasdi (strelka yo'q edi) → «>90».
NORMA_ANIQ_ALMASHTIRISH = {
    "0-40 yosh Erkak: 0.0-4.0, 41-60 yosh Erkak: 0.0-5.5, 61< yosh Erkak: 0.0-7.0, Ayol: 0.0-0.45":
        "0-40 yosh Erkak: 0.0-4.0, 41-60 yosh Erkak: 0.0-5.5, >60 yosh Erkak: 0.0-7.0, Ayol: 0.0-0.45",
    "<12 yosh: 0.0-10.0, >12 yosh: 2.0-24.9, 12< yosh qandli diabet: 25.0-100.0":
        "<12 yosh: 0.0-10.0, >12 yosh: 2.0-24.9, Qandli diabetda (12 yoshdan katta): 25.0-100.0",
    "Erkak: 0.0-30.0, Ayol: 0.0-50.0, >50 yosh Ayol: 0.0-50.0": "Erkak: 0.0-30.0, Ayol: 0.0-50.0",
    "90<": ">90",
    # Testosteron ИФА: 20-39 yosh erkak qatori tushib qolgan edi (2026-12-18) — «IFA» dagi bilan bir xil
    "12-19 yosh Erkak: 1.0-38.0, 40-55 yosh Erkak: 6.9-21.0, "
    ">55 yosh Erkak: 5.9-18.1, <18 yosh Ayol: 0.2-2.5, >18 yosh Ayol: 0.0-4.6":
        "12-19 yosh Erkak: 1.0-38.0, 20-39 yosh Erkak: 8.6-29.0, 40-55 yosh Erkak: 6.9-21.0, "
        ">55 yosh Erkak: 5.9-18.1, <18 yosh Ayol: 0.2-2.5, >18 yosh Ayol: 0.0-4.6",
    # IFA aliaslar (2026-12-05, docs/IFA_NORMALAR_TEKSHIRUV.md): chegara oralig'ida «teshik»
    # (1.00 dan 1.1 gacha hech qaysi qatorga tushmaydi) va soxta yuqori «tom» (40, 200)
    "0-1.00 Manfiy (-), 1.1-40 Musbat (+)": "0-1.0 Manfiy (-), >1.0 Musbat (+)",
    "0-20 Manfiy (-), 20-200 Musbat (+)": "0-20 Manfiy (-), >20 Musbat (+)",
    "1.1-10.00  Manfiy (-),  0-1  Musbat (+)": "0-1.0 Musbat (+), >1.0 Manfiy (-)",
    "0.0-10.01 Manfiy(-), >10 Musbat (+)": ">10.0 Musbat (+), 0-10.0 Manfiy (-)",
    "0-1.001   Manfiy": "0-0.9 Manfiy (-)\n0.9-1.1 Shubhali (chegaraviy) - qayta tekshirish\n>1.1 Musbat (+)",
}
_TESKARI_YOSH_RE = re.compile(
    r"(?<![\d.<>≤≥])(\d+)\s*([<>])\s*(yosh|лет|год)(?=\s*(?:erkak|ayol|эркак|аёл)?\s*:)", re.IGNORECASE)


def yozuv_bir_xil(norma):
    """Norma matnining bir xil yozuvi (o'zgarmasa — o'zi qaytadi)."""
    if not norma:
        return norma
    s = NORMA_ANIQ_ALMASHTIRISH.get(str(norma).strip(), norma)
    return _TESKARI_YOSH_RE.sub(lambda m: ("<" if m.group(2) == ">" else ">") + m.group(1) + " " + m.group(3), s)


def normalar_yozuvini_tuzat(conn) -> int:
    """tahlillar_norma dagi eski yozuvlarni bir xil qiladi. Faqat matn o'qilgandan beri o'zgarmagan
    qator yangilanadi (WHERE norma=eski). Idempotent, har startda arzon (bir SELECT). Qaytaradi: soni."""
    try:
        cur = conn.cursor()
        cur.execute("SELECT id, norma FROM tahlillar_norma WHERE norma IS NOT NULL AND norma <> ''")
        n = 0
        for _id, norma in cur.fetchall():
            yangi = yozuv_bir_xil(norma)
            if yangi != norma:
                cur.execute("UPDATE tahlillar_norma SET norma=%s WHERE id=%s AND norma=%s", (yangi, _id, norma))
                n += cur.rowcount or 0
        conn.commit()
        cur.close()
        return n
    except Exception:
        return 0


# ── IFA normalari (2026-12-05, egasi: mijozda «Xlamidiya IgG IFA» Manfiy/Musbat bo'lib qolgan) ──
# IFA (ИФА, ELISA) natijasi RAQAM bo'ladi — pozitivlik koeffitsiyenti (KP, S/CO): 1.0 gacha
# manfiy, 1.0 dan yuqori musbat (Gepatit B/C IFA kabi). Manfiy/Musbat tanlovi faqat EKSPRESS
# (tezkor kasseta) testlarida. Natija oynasida «Javob variantlari» to'ldirilgan bo'lsa raqam
# kiritib bo'lmaydi (ro'yxat chiqadi) — shuning uchun variantlar ham tozalanadi.
# Faqat AYNAN sifat holatidagi qator o'zgaradi (mijoz raqamli norma yozgan bo'lsa — tegilmaydi).
IFA_KP_NORMA = "0-1.0 Manfiy (-), >1.0 Musbat (+)"
IFA_KP_BIRLIK = "KP"
_SIFAT_NORMA = {"manfiy (-)", "manfiy(-)", "manfiy", "manfiy (-).", "манфий (-)", "манфий",
                "отрицательно", "отрицательный", "отр", "negative", "neg", "(-)", "-"}
_SIFAT_VARIANT_RE = re.compile(
    r"^(manfiy|musbat|kuchsiz|shubhali|aniqlanmadi|aniqlandi|манфий|мусбат|отриц|полож|"
    r"сомнит|negative|positive|neg|pos|\(?[+-]+\)?$)", re.IGNORECASE)
_IFA_NOM_RE = re.compile(r"\b(IFA|ИФА|ELISA)\b", re.IGNORECASE)
_EKSPRESS_NOM_RE = re.compile(r"ekspress|экспресс|express|tezkor|kasseta", re.IGNORECASE)

# Aniq noto'g'ri birliklar: (nomida bo'lishi kerak, eski birlik, yangi birlik)
IFA_BIRLIK_TUZATISH = [
    ("Askarida", "INR", IFA_KP_BIRLIK),            # INR — koagulogramma birligi, IFA emas
    ("Lyambliya", "INR", IFA_KP_BIRLIK),
    ("AT-TPO", "", "ME/ml"),
    ("AT-TPO", "mg/dl", "ME/ml"),
    ("Vitamin B12", "μU/ml", "pg/ml"),
    ("LG (LH)", "MEd/l", "ME/l"),
    ("XGCh", "Ed/l", "mME/ml"),
]
# Indeks (KP) testlari — norma «0.0-1.000» → «Manfiy/Musbat» izohli (ranglar ishlasin)
_IFA_KP_ESKI_NORMA = {"0.0-1.000", "0-1.000", "0.0-1.0", "0-1.0", "0-1"}
_IFA_KP_NOMLAR_RE = re.compile(r"Askarida|Lyambliya", re.IGNORECASE)


def ifa_sifat_holatidami(nomi, guruh, norma, javob_variantlari, result_template=None) -> bool:
    """IFA testi noto'g'ri «Manfiy/Musbat» (sifat) holatida saqlanganmi."""
    nomi = (nomi or "").strip()
    if not nomi or _EKSPRESS_NOM_RE.search(nomi) or (result_template or "").strip():
        return False
    if (guruh or "").strip().upper() != "IFA" and not _IFA_NOM_RE.search(nomi):
        return False
    if "torch" in nomi.lower():
        return False                   # TORCH — alohida shakl (IgM/IgG jadvali)
    n = (norma or "").strip().lower()
    if n not in _SIFAT_NORMA:
        return False                   # raqamli norma bor — mijoz o'zi yozgan, tegilmaydi
    variantlar = [v.strip() for v in re.split(r"[,;\n]", javob_variantlari or "") if v.strip()]
    return all(_SIFAT_VARIANT_RE.match(v) for v in variantlar)


def ifa_normalarini_tuzat(conn) -> int:
    """IFA testlarini raqamli (KP) normaga o'tkazadi + aniq noto'g'ri birliklarni tuzatadi.
    Idempotent, har startda arzon. Qaytaradi: o'zgargan qatorlar soni."""
    n = 0
    try:
        cur = conn.cursor()
        cur.execute("SHOW COLUMNS FROM tahlillar_norma")
        ustunlar = {r[0] for r in cur.fetchall()}
        ro = "response_options" if "response_options" in ustunlar else "NULL"
        rt = "result_template" if "result_template" in ustunlar else "NULL"
        cur.execute(f"SELECT id, tahlil_nomi, guruh, norma, {ro}, {rt}, birlik FROM tahlillar_norma")
        for _id, nomi, guruh, norma, javob, shablon, birlik in cur.fetchall():
            if ifa_sifat_holatidami(nomi, guruh, norma, javob, shablon):
                sets = "norma=%s, type='numeric'" + (", response_options=NULL" if ro != "NULL" else "")
                args = [IFA_KP_NORMA]
                if not (birlik or "").strip():
                    sets += ", birlik=%s"
                    args.append(IFA_KP_BIRLIK)
                cur.execute(f"UPDATE tahlillar_norma SET {sets} WHERE id=%s AND norma=%s",
                            args + [_id, norma])
                n += cur.rowcount or 0
                continue
            if _IFA_KP_NOMLAR_RE.search(nomi or "") and (norma or "").strip() in _IFA_KP_ESKI_NORMA:
                cur.execute("UPDATE tahlillar_norma SET norma=%s WHERE id=%s AND norma=%s",
                            (IFA_KP_NORMA, _id, norma))
                n += cur.rowcount or 0
            for qism, eski, yangi in IFA_BIRLIK_TUZATISH:
                if qism.lower() in (nomi or "").lower() and (birlik or "").strip() == eski \
                        and (_IFA_NOM_RE.search(nomi or "") or (guruh or "").upper() == "IFA"):
                    cur.execute("UPDATE tahlillar_norma SET birlik=%s WHERE id=%s AND "
                                "COALESCE(birlik,'')=%s", (yangi, _id, eski))
                    n += cur.rowcount or 0
                    break
            # Gepatit B/C IFA kabi KP normali, birligi bo'sh — «KP» qo'yiladi
            if (norma or "").strip() == IFA_KP_NORMA and not (birlik or "").strip():
                cur.execute("UPDATE tahlillar_norma SET birlik=%s WHERE id=%s AND COALESCE(birlik,'')=''",
                            (IFA_KP_BIRLIK, _id))
                n += cur.rowcount or 0
        conn.commit()
        cur.close()
    except Exception:
        try:
            conn.rollback()
        except Exception:
            pass
    return n


def _ensure_norma_table(conn):
    """tahlillar_norma jadvalini yaratadi (agar yo'q bo'lsa). Natija (monoblok) oynasi
    SHU jadvalni so'raydi — registrator ochilmagan fresh installда yo'q bo'lsa
    "1146 doesn't exist" beradi. seed_avto ni ikkala ilova ham startда chaqirgani uchun
    bu yerда kafolatlaymiz (qaysi oyna avval ochilsa ham)."""
    try:
        cur = conn.cursor()
        cur.execute("""
            CREATE TABLE IF NOT EXISTS tahlillar_norma (
              id INT AUTO_INCREMENT PRIMARY KEY,
              guruh VARCHAR(50) NOT NULL, tahlil_nomi VARCHAR(255) NOT NULL,
              norma TEXT, birlik VARCHAR(50), yosh VARCHAR(100), jins VARCHAR(50),
              fazasikli VARCHAR(100), trimestr1 VARCHAR(100), trimestr2 VARCHAR(100),
              trimestr3 VARCHAR(100), type VARCHAR(50) DEFAULT 'numeric',
              min_val DECIMAL(10,2), max_val DECIMAL(10,2),
              min_val_m DECIMAL(10,2), max_val_m DECIMAL(10,2),
              min_val_f DECIMAL(10,2), max_val_f DECIMAL(10,2),
              result_template TEXT, standard_blank_path VARCHAR(500),
              is_calculated BOOLEAN DEFAULT FALSE, formula TEXT,
              created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
              updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
              UNIQUE KEY unique_tahlil (guruh, tahlil_nomi)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        conn.commit(); cur.close()
    except Exception:
        pass


def _nom_kalit(nom) -> str:
    """Seed nomini bazadagi bilan solishtirish kaliti: «ИФА»/«IFA» so'zlari,
    ortiqcha bo'shliq va katta-kichik harf farqi hisobga olinmaydi.

    Sabab (2026-11-11): katalogdagi IFA tahlillari nomidan kirillcha «ИФА»
    olib tashlandi ('Askarida IgG IFA ИФА' -> 'Askarida IgG IFA'). Seed esa
    har startda nomi bazada YO'Q tahlilni qo'shardi — eski nom yana yangi
    tahlil bo'lib qaytib kelardi (qayta nomlangan 129-tahlil ham shunday)."""
    s = re.sub(r"(?<!\w)(?:ИФА|IFA)(?!\w)", " ", str(nom or ""), flags=re.IGNORECASE)
    s = re.sub(r"\s+([,)])", r"\1", s)
    s = re.sub(r"\(\s*,?\s*\)", "", s)
    s = re.sub(r",\s*\)", ")", s)
    return re.sub(r"\s+", " ", s).strip(" ,").lower()


def seed_normalar(conn, faqat_yoq: bool = True) -> int:
    """
    tahlillar_norma ga kod-lug'at normalarini qo'shadi.
    faqat_yoq=True → faqat DB da bo'lmagan tahlil_nomi larni qo'shadi (mavjudni buzmaydi).
    Qaytaradi: qo'shilgan qatorlar soni. Idempotent.
    """
    rows = normalar_yukla()
    if not rows:
        return 0
    cur = conn.cursor()
    try:
        # result_template ustuni juda eski bazada bo'lmasligi mumkin — unda
        # avvalgidek faqat normalar seed qilinadi (start to'xtamasin).
        try:
            cur.execute("SELECT tahlil_nomi, result_template FROM tahlillar_norma")
            shablon_ustuni = True
        except Exception:
            cur.execute("SELECT tahlil_nomi, NULL FROM tahlillar_norma")
            shablon_ustuni = False
        mavjud = {}
        for _nom, _sh in cur.fetchall():
            mavjud[(_nom or "").strip()] = bool((_sh or "").strip())
        mavjud_kalit = {_nom_kalit(n) for n in mavjud}
        qoshildi = 0
        for r in rows:
            nom = (r.get("tahlil_nomi") or "").strip()
            if not nom:
                continue
            # Nomi faqat «ИФА/IFA» bilan farq qiladigan norma bor — bu O'SHA tahlil
            # (qayta nomlangan), yangisini qo'shmaymiz.
            if faqat_yoq and nom not in mavjud and _nom_kalit(nom) in mavjud_kalit:
                continue
            shablon = ((r.get("result_template") or "").strip() or None) if shablon_ustuni else None
            if faqat_yoq and nom in mavjud:
                # Panel shabloni (LIPID SPEKTRI, BUYRAK PANELI ...) bo'sh qolgan
                # o'rnatishda faqat SHABLON to'ldiriladi — usiz Natija oynasi panel
                # o'rniga oddiy "Natija Kiriting" ni ochardi (MED ISHONCH, 2026-10-27).
                # Mijoz o'zi tahrirlagan shablon ustidan yozilmaydi.
                if shablon and not mavjud[nom]:
                    cur.execute(
                        "UPDATE tahlillar_norma SET result_template=%s "
                        "WHERE tahlil_nomi=%s AND (result_template IS NULL OR result_template='')",
                        (shablon, nom))
                    mavjud[nom] = True
                    qoshildi += 1
                continue
            if shablon_ustuni:
                cur.execute(
                    "INSERT INTO tahlillar_norma "
                    " (guruh, tahlil_nomi, norma, birlik, type, min_val, max_val, "
                    "  min_val_m, max_val_m, min_val_f, max_val_f, result_template) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (r.get("guruh") or "", nom, r.get("norma"), r.get("birlik"),
                     r.get("type"), r.get("min_val"), r.get("max_val"),
                     r.get("min_val_m"), r.get("max_val_m"),
                     r.get("min_val_f"), r.get("max_val_f"), shablon))
            else:
                cur.execute(
                    "INSERT INTO tahlillar_norma "
                    " (guruh, tahlil_nomi, norma, birlik, type, min_val, max_val, "
                    "  min_val_m, max_val_m, min_val_f, max_val_f) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (r.get("guruh") or "", nom, r.get("norma"), r.get("birlik"),
                     r.get("type"), r.get("min_val"), r.get("max_val"),
                     r.get("min_val_m"), r.get("max_val_m"),
                     r.get("min_val_f"), r.get("max_val_f")))
            mavjud[nom] = bool(shablon)
            mavjud_kalit.add(_nom_kalit(nom))
            qoshildi += 1
        conn.commit()
        return qoshildi
    finally:
        cur.close()


# ─────────────────── KATALOG (tahlillar / xizmatlar + narxlar) ───────────────
# `katalog_seed.json` — build vaqtida ENG OXIRGI bazadan eksport qilinadi
# (build/katalog_export.py). Yangi kompyuter to'liq xizmat ro'yxati bilan
# o'rnatiladi (ilgari faqat ~30 ta hardcoded default bor edi).

def _katalog_json_yol() -> str:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        for c in (base, os.path.join(base, "_internal")):
            p = os.path.join(c, "katalog_seed.json")
            if os.path.exists(p):
                return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "katalog_seed.json")


def katalog_yukla() -> list:
    p = _katalog_json_yol()
    if os.path.exists(p):
        try:
            with open(p, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    pk = _paket()
    return list(pk[0]) if pk else []


def seed_katalog(conn, faqat_yoq: bool = True) -> int:
    """tahlillar (xizmat katalogi) ni seed qiladi — DB da YO'Q nomlarni qo'shadi.
    Idempotent; mavjud tahlil narxini BUZMAYDI (faqat yangi nomlar)."""
    rows = katalog_yukla()
    if not rows:
        return 0
    cur = conn.cursor()
    try:
        cur.execute("SELECT nomi FROM tahlillar")
        mavjud = set((r[0] or "").strip() for r in cur.fetchall())
        mavjud_kalit = {_nom_kalit(n) for n in mavjud}
        qoshildi = 0
        for r in rows:
            nom = (r.get("nomi") or "").strip()
            if not nom or (faqat_yoq and nom in mavjud):
                continue
            # Nomi faqat «ИФА/IFA» bilan farq qiladi — tahlil bor, faqat qayta
            # nomlangan. Eski nom bilan ikkinchi nusxa qo'shilmasin.
            if faqat_yoq and _nom_kalit(nom) in mavjud_kalit:
                continue
            # id — MASHINALARARO BIR XIL katalog ID (Natija oynasi natijani tahlil_id
            # bo'yicha bog'laydi). Seed'da id bo'lsa AYNAN o'sha id bilan qo'shamiz →
            # har o'rnatishda ALT=39 va h.k. Agar id band bo'lsa (kam ehtimol) id'siz.
            _sid = r.get("id")
            try:
                if _sid is not None:
                    cur.execute(
                        "INSERT INTO tahlillar(id, nomi, narxi, sample, turi, soha, aktiv) "
                        "VALUES(%s,%s,%s,%s,%s,%s,%s)",
                        (int(_sid), nom, int(r.get("narxi") or 0), r.get("sample"),
                         r.get("turi"), r.get("soha"), 1 if r.get("aktiv", 1) else 0))
                else:
                    raise ValueError("id yo'q")
            except Exception:
                try:
                    cur.execute(
                        "INSERT INTO tahlillar(nomi, narxi, sample, turi, soha, aktiv) "
                        "VALUES(%s,%s,%s,%s,%s,%s)",
                        (nom, int(r.get("narxi") or 0), r.get("sample"), r.get("turi"),
                         r.get("soha"), 1 if r.get("aktiv", 1) else 0))
                except Exception:
                    cur.execute("INSERT INTO tahlillar(nomi, narxi) VALUES(%s,%s)",
                                (nom, int(r.get("narxi") or 0)))
            mavjud.add(nom)
            mavjud_kalit.add(_nom_kalit(nom))
            qoshildi += 1
        conn.commit()
        return qoshildi
    finally:
        cur.close()


# ─────────────── MKB-10 (XKT-10/ICD-10) tashxis kodlari lug'ati ──────────────
# `mkb10_seed.csv` — milliy XKT-10 lug'ati (15900+ qator: kod, nomi_uz, nomi_ru,
# daraja). Vrach kabineti (diagnoz) va UZI protokoli (klinik tashxis) SHU
# jadvaldan qidiradi (vrach_web/app.py: /api/mkb10). Foydalanuvchi TAHRIRLAMAYDI
# va har kompyuterda bir xil bo'lishi shart — shuning uchun sinxron orqali EMAS,
# faqat shu LOKAL fayldan (bir marta, jadval bo'sh bo'lsa) to'ldiriladi.

def _mkb10_csv_yol() -> str:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        for c in (base, os.path.join(base, "_internal")):
            p = os.path.join(c, "mkb10_seed.csv")
            if os.path.exists(p):
                return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "mkb10_seed.csv")


def mkb10_yukla() -> list:
    yol = _mkb10_csv_yol()
    if not os.path.exists(yol):
        return []
    try:
        with open(yol, "r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def seed_mkb10(conn) -> int:
    """mkb10 jadvalini `mkb10_seed.csv` (to'liq milliy XKT-10 lug'ati) dan
    to'ldiradi. Jadval ustunlari: kod, nomi (o'zbekcha — ILGARIDAN mavjud,
    ba'zilari qo'lda kiritilgan), nomi_ru, daraja.

    Qo'lda kiritilgan/tahrirlangan qatorlar SAQLANADI — `nomi` ustuniga
    tegilmaydi, faqat YO'Q kodlar qo'shiladi va bo'sh nomi_ru/daraja
    to'ldiriladi. `COUNT(*) >= CSV qatorlar soni` bo'lsa qimmat solishtiruv
    butunlay o'tkazib yuboriladi (arzon tez-yo'l — keyingi startlarda)."""
    cur = conn.cursor()
    try:
        rows = mkb10_yukla()
        if not rows:
            return 0
        try:
            cur.execute("SELECT COUNT(*) FROM mkb10")
            (mavjud_soni,) = cur.fetchone()
        except Exception:
            return 0          # jadval hali yo'q (eski ensure_schema) — keyingi startda
        if mavjud_soni and int(mavjud_soni) >= len(rows):
            return 0          # allaqachon to'liq (yoki qo'lda ko'proq qo'shilgan)

        cur.execute("SELECT kod, nomi_ru, daraja FROM mkb10")
        mavjud = {k: (ru, dj) for k, ru, dj in cur.fetchall()}

        yangi, toldirish = [], []
        for r in rows:
            kod = (r.get("kod") or "").strip()
            nomi_uz = (r.get("nomi_uz") or "").strip()
            if not kod or not nomi_uz:
                continue
            nomi_ru = (r.get("nomi_ru") or "").strip()
            try:
                daraja = int(r.get("daraja") or 4)
            except (TypeError, ValueError):
                daraja = 4
            if kod not in mavjud:
                yangi.append((kod, nomi_uz, nomi_ru, daraja))
            else:
                eski_ru, eski_dj = mavjud[kod]
                if not eski_ru and nomi_ru:
                    toldirish.append((nomi_ru, daraja, kod))

        BATCH = 1000
        for i in range(0, len(yangi), BATCH):
            cur.executemany(
                "INSERT IGNORE INTO mkb10 (kod, nomi, nomi_ru, daraja) "
                "VALUES (%s,%s,%s,%s)", yangi[i:i + BATCH])
        for i in range(0, len(toldirish), BATCH):
            cur.executemany(
                "UPDATE mkb10 SET nomi_ru=%s, daraja=%s WHERE kod=%s",
                toldirish[i:i + BATCH])
        conn.commit()
        return len(yangi)
    finally:
        cur.close()


# ─────────────────── Dorilar lug'ati (retsept uchun) ────────────────────
# `dorilar_seed.csv` — ko'p ishlatiladigan dorilar (nomi, doza, shakl, guruh,
# usul). NIMA UCHUN KERAK: dori nomini qo'lda yozishda imlo xatosi ketadi
# (ayniqsa chet el nomlarida), xato yozilgan nom esa retseptda ham, keyingi
# qidiruvda ham qolib ketadi. MKB-10 bilan bir xil yechim — tayyor lug'atdan
# tanlash.
#
# mkb10 dan FARQI: bu jadvalni vrach TO'LDIRADI (o'zi ishlatadigan dorini
# qo'shadi) va qo'shgani sinxron orqali filialga ham boradi. Shu sabab seed
# faqat YO'Q qatorlarni qo'shadi — vrach tahrirlagan qator TEGILMAYDI.

def _dorilar_csv_yol() -> str:
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
        for c in (base, os.path.join(base, "_internal")):
            p = os.path.join(c, "dorilar_seed.csv")
            if os.path.exists(p):
                return p
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "dorilar_seed.csv")


def dorilar_yukla() -> list:
    yol = _dorilar_csv_yol()
    if not os.path.exists(yol):
        return []
    try:
        with open(yol, "r", encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))
    except Exception:
        return []


def seed_dorilar(conn) -> int:
    """`dorilar` jadvalini `dorilar_seed.csv` dan to'ldiradi.

    IDEMPOTENT va NOZIK: faqat (nomi, doza) juftligi YO'Q qatorlar qo'shiladi.
    Vrach qo'shgan yoki tahrirlagan yozuvlar hech qachon bosilmaydi.
    `COUNT(*) >= CSV qatorlar soni` bo'lsa butunlay o'tkazib yuboriladi
    (arzon tez-yo'l — keyingi startlarda bazaga tegilmaydi).
    """
    cur = conn.cursor()
    try:
        rows = dorilar_yukla()
        if not rows:
            return 0
        try:
            cur.execute("SELECT COUNT(*) FROM dorilar")
            (mavjud_soni,) = cur.fetchone()
        except Exception:
            return 0          # jadval hali yo'q (eski ensure_schema) — keyingi startda
        if mavjud_soni and int(mavjud_soni) >= len(rows):
            return 0

        cur.execute("SELECT nomi, doza FROM dorilar")
        mavjud = {(n or "", d or "") for n, d in cur.fetchall()}

        yangi = []
        for r in rows:
            nomi = (r.get("nomi") or "").strip()
            doza = (r.get("doza") or "").strip()
            if not nomi:
                continue
            if (nomi, doza) in mavjud:
                continue
            mavjud.add((nomi, doza))
            yangi.append((nomi[:190], doza[:60],
                          (r.get("shakl") or "").strip()[:60] or None,
                          (r.get("guruh") or "").strip()[:80] or None,
                          (r.get("usul") or "").strip()[:255] or None))

        BATCH = 500
        for i in range(0, len(yangi), BATCH):
            cur.executemany(
                "INSERT IGNORE INTO dorilar (nomi, doza, shakl, guruh, usul) "
                "VALUES (%s,%s,%s,%s,%s)", yangi[i:i + BATCH])
        conn.commit()
        return len(yangi)
    finally:
        cur.close()

# -*- coding: utf-8 -*-
"""
OMBOR YADROSI — laboratoriya moddiy hisobi (tovar, partiya, sarf, jurnal).

Talablar: docs/REJA_2027_01.md 9-bo'lim. Tuzilma izohi: docs/OMBOR_REJA.md.

ASOSIY QOIDALAR
  • Tovar va partiya alohida: har partiyaning o'z loti, muddati, narxi, qoldig'i.
  • Qoldiq SAQLANMAYDI — omb_harakat yig'indisidan hisoblanadi (bitta haqiqat).
    omb_harakat.miqdor ishorali: kirim +, chiqim −.
  • Hech narsa o'chirilmaydi: xato yozuv teskari yozuv bilan tuzatiladi.
  • Buyurtma sarfi saqlash joylariga ULANMAYDI. order_items ni 10 dan ortiq joy
    yozadi, filial sinxroni esa DELETE+INSERT qiladi. Buning o'rniga `tenglashtir`
    buyurtmadagi tahlil sonini omb_buyurtma dagi hisoblangan son bilan solishtirib,
    faqat FARQNI yozadi. Kalit (order_id, tahlil_id) — order_items.id EMAS.
  • Bemorni ro'yxatga olish ombor tufayli to'xtamaydi: `tenglashtir` buyurtma
    saqlangandan KEYIN, O'Z ulanishida ishlaydi; partiya yetmasa «partiyasiz» yozadi.
  • Retseptura o'zgarsa eski buyurtmalar qayta hisoblanmaydi.

`ombor_material` / `ombor_harakat` jadvallari stomatologiyaniki (material_ombor.py),
shuning uchun bu yerda hamma jadval `omb_` bilan boshlanadi. MAHALLIY jadvallar:
ombor bitta — asosiy laboratoriyada; filial buyurtmasi sinxron bilan kelgach hisoblanadi.

Bu modul commit qilmaydi: chaqiruvchi `tranzaksiya(conn)` dan keyin chaqiradi, muvaffaqiyatda
commit, ValueError da ROLLBACK qiladi. Faqat `tenglashtir` o'zi commit qiladi.
Har qanday kursor (oddiy yoki dictionary) bilan ishlaydi.
"""

import bisect
import datetime
import re
from decimal import Decimal, InvalidOperation

TOVAR_TURLARI = ("reagent", "kontrol", "kalibrator", "test", "rasxodniy")
# Qo'lda yoziladigan chiqim turlari. «bemor» va «qaytarish» ni faqat tenglashtir yozadi.
CHIQIM_TURLARI = ("qc", "kalibrovka", "qayta", "brak", "muddat", "rasxod")
NOL = Decimal("0")
_ANIQLIK = Decimal("0.0001")


def _tanish(nomi, firma, birlik, qadoqda, kodlar=(), tahlil=None, sarf=None, turi="reagent", saqlash="2–8 °C",
            quti=None):
    return {"nomi": nomi, "firma": firma, "birlik": birlik, "qadoqda": qadoqda, "kodlar": kodlar,
            "tahlil": tahlil, "sarf": sarf, "turi": turi, "saqlash": saqlash, "quti": quti}


# Laboratoriyada ishlatiladigan reagentlar (egasi yuborgan yorliq suratlari, 24.12.2026, va fakturalar). `kodlar` —
# kod_kaliti ko'rinishida, `tahlil` — tahlillar.nomi (faol). sarf=None: bitta tahlilga necha ml
# ketishi analizator dasturiga bog'liq, foydalanuvchi yozadi. qadoqda=None: faqat nom taklif qilinadi.
_VB, _X, _BS = "Vektor-Best", "XEMA", "BioSystems"
TANISH = (
    _tanish("Troponin I IFA — Vektor-Best A-9106", _VB, "test", 96, ("VB:009106",), "Troponin I miqdoriy IFA", 1),
    _tanish("Ferritin IFA — Vektor-Best T-8552", _VB, "test", 96, ("VB:008552",), "Ferritin IFA", 1),
    _tanish("Anti-HBsAg IFA — Vektor-Best D-0562", _VB, "test", 96, ("VB:000562",),
            "Anti HBsAg (Antitelo) immunitet IFA", 1),
    _tanish("Gepatit D antitela IFA — Vektor-Best D-0954", _VB, "test", 96, ("VB:000954",),
            "Gepatit D (D-antitela, IFA)", 1),
    _tanish("Kortizol IFA — XEMA K210", _X, "test", 96, ("XEMA:210",), "Kortizol IFA", 1),
    _tanish("Testosteron IFA — XEMA K209", _X, "test", 96, ("XEMA:209",), "Testesteron IFA", 1),
    _tanish("CA 15-3 IFA — XEMA K226", _X, "test", 96, ("XEMA:226",), "CA15-3 (ko'krak saratoni belgisi) IFA", 1),
    _tanish("Umumiy PSA IFA — XEMA K221", _X, "test", 96, ("XEMA:221",), "Umumiy PSA IFA", 1),
    _tanish("FSG IFA — XEMA K203", _X, "test", 96, ("XEMA:203",), "FSG (FSH) IFA", 1),
    _tanish("LG IFA — XEMA K202", _X, "test", 96, ("XEMA:202",), "LG (LH) IFA", 1),
    _tanish("Progesteron IFA — XEMA K207", _X, "test", 96, ("XEMA:207",), "Progesteron IFA", 1),
    _tanish("IgE umumiy IFA — XEMA K200", _X, "test", 96, ("XEMA:200",), "IgE umumiy (Allergiya uchun) IFA", 1),
    _tanish("T3 erkin IFA — XEMA K213", _X, "test", 96, ("XEMA:213",), "T3 erkin IFA", 1),
    _tanish("Helicobacter pylori IgG IFA — XEMA K119", _X, "test", 96, ("XEMA:119",),
            "Helicobakter pylori IgG IFA", 1),
    _tanish("Vitamin B12 IFA — Monobind 7625-300A", "Monobind", "test", 96, ("GTIN:00816870020365", "7625-300A"),
            "Vitamin B12 IFA", 1),
    _tanish("Temir (Iron Ferrozine) — BioSystems 21509", _BS, "ml", 300, ("GTIN:08435287155099",), "Temir Fe"),
    _tanish("Glyukoza — BioSystems 12503 / 11504", _BS, "ml", 500, ("GTIN:08435287125030",), "Glyukoza"),
    _tanish("AST — BioSystems 12531", _BS, "ml", 250, ("GTIN:08435287125313",), "Aspartat aminotransferaza (AST)"),
    # Shtrix-kodi yo'q, nomidan tanlanadi. Bir tomchi ~0,1 ml; 10 flakon × 10 ml.
    _tanish("Soliklon Anti-A — Mediklon", "Mediklon", "ml", 100, (), "Qon guruhi va rezus faktorini aniqlash", "0.1"),
    _tanish("Soliklon Anti-B — Mediklon", "Mediklon", "ml", 100, (), "Qon guruhi va rezus faktorini aniqlash", "0.1"),
    _tanish("Soliklon Anti-D super — Mediklon", "Mediklon", "ml", 100, (), "Qon guruhi va rezus faktorini aniqlash",
            "0.1"),
    # Quyidagilar fakturalardan (2026, 25.12.2026 da qo'shildi). Shtrix-kodi hali noma'lum: birinchi skanerda
    # shu tovarga bog'lanadi. Nomdagi katalog raqami faktura qatorini topadi. Bitta tahlilga almashib olinadigan
    # ikki xil qadoq BITTA tovar: alohida bo'lsa, tahlilga ulanganda ikkalasidan ham yechilardi.
    _tanish("ALT — BioSystems 21533 / 11568", _BS, "ml", 600, (), "Alanin aminotransferaza (ALT)"),
    _tanish("Bilirubin umumiy — BioSystems 21506", _BS, "ml", 600, (), "Bilirubin"),
    _tanish("Bilirubin bog'langan — BioSystems 21504", _BS, "ml", 300, (), "Bilirubin"),
    _tanish("Kreatinin — BioSystems 12502", _BS, "ml", 500, (), "Kreatinin"),
    _tanish("Mochevina — BioSystems 21516", _BS, "ml", 600, (), "Mochevina"),
    _tanish("Kalsiy — BioSystems 21570 / 11570", _BS, "ml", 600, (), "Kalsiy Ca"),
    _tanish("Magniy — BioSystems 21797", _BS, "ml", 150, (), "Magniy Mg"),
    _tanish("Umumiy oqsil — BioSystems 11572", _BS, "ml", 250, (), "Umumiy oqsil"),
    _tanish("Albumin — BioSystems 12547", _BS, "ml", 250, (), "Albumin"),
    _tanish("Siydik kislota — BioSystems 11521", _BS, "ml", 200, (), "Siydik kislota (Mochevaya kislota)"),
    _tanish("Umumiy xolesterin — BioSystems 11505", _BS, "ml", 200, (), "Umumiy xolesterin (TC)"),
    _tanish("Triglitserid — BioSystems 11528", _BS, "ml", 200, (), "Trigliserid-TG"),
    _tanish("HDL — BioSystems 12757", _BS, "ml", 80, (), "HDL-Yuqori zichlikli lipoprotein"),
    _tanish("LDL — BioSystems 12785", _BS, "ml", 80, (), "LDL-Past zichlikli lipoprotein"),
    _tanish("Xolinesteraza — BioSystems 21588", _BS, "ml", 150, (), "Xolinesteraza (CHE)"),
    _tanish("CRP avtomat — BioSystems 22921", _BS, "ml", 300, (), "REVMOPROBA to'liq (avtomat)"),
    _tanish("RF avtomat — BioSystems 22922", _BS, "ml", 300, (), "REVMOPROBA to'liq (avtomat)"),
    _tanish("ASLO avtomat — BioSystems 22923", _BS, "ml", 150, (), "REVMOPROBA to'liq (avtomat)"),
    _tanish("CRP lateks (qo'lda) — 40043 / 31012", None, "test", 100, (), "REVMOPROBA to'liq (qo'lda)", 1),
    _tanish("RF lateks (qo'lda) — 40053 / 31014", None, "test", 100, (), "REVMOPROBA to'liq (qo'lda)", 1),
    _tanish("ASLO lateks (qo'lda) — 40063 / 31086", None, "test", 100, (), "REVMOPROBA to'liq (qo'lda)", 1),
    _tanish("ACHTV (APTT) — 33002", None, "ml", 24, (), "KOAGULOGRAMMA to'liq"),
    _tanish("Trombin vaqti — 34002", None, "ml", 9, (), "KOAGULOGRAMMA to'liq"),
    _tanish("Fibrinogen — 32002", None, "ml", 10, (), "KOAGULOGRAMMA to'liq"),
    _tanish("Lyse M-30CFL — qon analizatori uchun", None, "ml", 500, (), "Qonning umumiy tahlili", saqlash=None),
    # Poloskalar har xil analizatorniki, buyurtmada qaysi biri ishlatilgani yozilmaydi: umumiy soni yuritiladi.
    _tanish("Siydik poloskasi — URIT 14G / 11G, DIRUI H11, U-11", None, "dona", 100, (), "Siydikning umumiy tahlili", 1,
            saqlash=None),
    _tanish("HBsAg ekspress — gepatit B", None, "dona", 25, (), "Gepatit B (HBsAg, ekspress)", 1, "test", None),
    _tanish("HCV ekspress — gepatit C", None, "dona", 25, (), "Gepatit C (HCV-Ab, ekspress)", 1, "test", None),
    _tanish("HAV ekspress — gepatit A", None, "dona", 40, (), "Gepatit A (IgM, ekspress)", 1, "test", None),
    _tanish("RW ekspress — sifilis", None, "dona", 25, (), "RW sifilis (ekspress)", 1, "test", None),
    _tanish("TORCH ekspress — 5 tasi birda", None, "dona", 20, (), "TORCH test IgM va IgG (to'liq)", 1, "test", None),
    _tanish("Pylori ekspress — Helicobacter IgG", None, "dona", 25, (), "Helicobakter pylori AB (ekspress)", 1, "test", None),
    _tanish("TTG IFA", None, "test", 96, (), "TTG (TSH) IFA", 1),
    _tanish("T4 erkin IFA — 96 test", None, "test", 96, (), "T4 erkin IFA", 1),
    _tanish("AT-TPO IFA — 96 test", None, "test", 96, (), "AT-TPO IFA", 1),
    _tanish("Vitamin D IFA", None, "test", 96, (), "Vitamin D (25-OH) IFA", 1),
    _tanish("Askarida IFA", None, "test", 96, (), "Askarida IgG IFA", 1),
    _tanish("Lyambliya IFA", None, "test", 96, (), "Lyambliya-antitela IFA", 1),
    _tanish("Gepatit HBsAg IFA — Vektor-Best", _VB, "test", 96, (), "Gepatit B (HBsAg, IFA)", 1),
    _tanish("Anti-HCV IFA — Vektor-Best", _VB, "test", 96, (), "Gepatit C (Anti-HCV, IFA)", 1),
    _tanish("Gepatit A IgG IFA — Vektor-Best", _VB, "test", 96, (), "Gepatit A (IgG, IFA)", 1),
    _tanish("Prolaktin IFA — 96 test", None, "test", 96, (), "Prolaktin IFA", 1),
    _tanish("Insulin IFA — 96 test", None, "test", 96, (), "Insulin IFA", 1),
    _tanish("XGCh IFA", None, "test", 96, (), "XGCh (Homiladorlik gormoni) IFA", 1),
    _tanish("Pepsinogen I IFA — Vektor-Best", _VB, "test", 96, (), "Pepsinogen I (PGI) IFA", 1),
    _tanish("Pepsinogen II IFA — Vektor-Best", _VB, "test", 96, (), "Pepsinogen II (PGII) IFA", 1),
) + (_tanish("Qo'lqop", None, "juft", 50, turi="rasxodniy", saqlash=None),      # 100 talik quti = 50 juft
) + tuple(_tanish(n, None, b, None, turi="rasxodniy", saqlash=None, quti=q) for n, b, q in (
    # quti — fakturada yozilgan qadoq: faqat yangi tovar oynasida taklif qilinadi.
    ("Shprits 2 ml", "dona", 100), ("Shprits 5 ml", "dona", None), ("Shprits 10 ml", "dona", None),
    ("Spirt", "ml", None), ("Paxta", "paket", None), ("Vakuum probirka EDTA (binafsha)", "dona", 100),
    ("Probirka EDTA 1,5 ml", "dona", None),
    ("Vakuum probirka biokimyo", "dona", 100), ("Vakuum probirka gel (sariq)", "dona", 100),
    ("Vakuum probirka sitrat (ko'k)", "dona", 100), ("Vakuum probirka ignasi", "dona", 100),
    ("Igna-kapalak 23G", "dona", 100), ("Probirka oddiy", "dona", None), ("Pipetka uchligi", "dona", None)))

# Rasxodniy nimaga ketadi (omb_tovar.sarf_asosi): sarf kunga emas, shunday tashriflar soniga bog'lanadi.
# NULL — nomidan topiladi (sarf_asosi). Idish qoidasi registratsiya_xulosa.PROBIRKA bilan bir xil.
SARF_ASOSLARI = (("edta", "Umumiy qon (binafsha)"), ("zardob", "Bioximiya, IFA (qizil, sariq)"),
                 ("sitrat", "Koagulogramma (ko'k)"), ("siydik", "Siydik tahlili"), ("qon", "Qon olingan bemorlar"),
                 ("bemor", "Hamma bemorlar"), ("kun", "Bemorga bog'lanmaydi"))
_ASOS_NOMDAN = (("edta", r"edta|binafsha"), ("sitrat", r"sitrat|ko'k"), ("siydik", r"siydik"), ("bemor", r"qo'lqop"),
                ("zardob", r"probirka (biokimyo|gel|oddiy)|sariq|qizil|uchligi"),
                ("qon", r"shprits|spirt|paxta|igna|jgut|plastir"))
# Umumiy qon bilan birga shuncha yoki kamroq bioximiya (ALT, saxar...) va ekspress-testlar o'sha EDTA probirkadan
# qilinadi: avval umumiy qon, keyin sentrifuga. Alohida zardob probirkasi olinmaydi (egasi, 25.12.2026).
MAYDA_BIO = 5
_QONSIZ = re.compile(r"surtma|mazok|zamburug|kanasi|demodik|sperm|najas|axlat", re.I)      # TEST, lekin qondan emas
SARF_OSHDI = Decimal("1.3")
ENG_KAM_TASHRIF = 20        # shundan kam tashrifdan «1 bemorga qancha» hisoblanmaydi: tasodif katta

JADVALLAR = (
    """CREATE TABLE IF NOT EXISTS omb_sozlama(
      kalit VARCHAR(40) PRIMARY KEY,
      qiymat VARCHAR(190) NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_tovar(
      id INT AUTO_INCREMENT PRIMARY KEY,
      nomi VARCHAR(190) NOT NULL,
      turi VARCHAR(16) NOT NULL,
      ishlab_chiqaruvchi VARCHAR(120) NULL,
      birlik VARCHAR(16) NOT NULL DEFAULT 'test',
      qadoqda DECIMAL(14,4) NOT NULL DEFAULT 1,
      saqlash VARCHAR(120) NULL,
      min_qoldiq DECIMAL(14,4) NOT NULL DEFAULT 0,
      ochilgach_kun INT NULL,
      kunlik_sarf DECIMAL(14,4) NULL,
      sarf_asosi VARCHAR(16) NULL,
      aktiv TINYINT NOT NULL DEFAULT 1,
      UNIQUE KEY uq_omb_tovar_nomi (nomi)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_kod(
      kod VARCHAR(64) PRIMARY KEY,
      tovar_id INT NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_partiya(
      id INT AUTO_INCREMENT PRIMARY KEY,
      tovar_id INT NOT NULL,
      lot VARCHAR(64) NULL,
      srok DATE NULL,
      kelgan_sana DATE NOT NULL,
      yetkazuvchi VARCHAR(190) NULL,
      faktura VARCHAR(64) NULL,
      boshlangich DECIMAL(14,4) NOT NULL,
      narx_jami DECIMAL(16,2) NULL,
      birlik_narx DECIMAL(16,4) NULL,
      ochilgan_sana DATE NULL,
      tugagan_sana DATE NULL,
      takror_kalit VARCHAR(64) NULL,
      kim VARCHAR(120) NULL,
      yozilgan DATETIME NOT NULL,
      UNIQUE KEY uq_omb_partiya_takror (takror_kalit)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_retsept(
      tahlil_id INT NOT NULL,
      tovar_id INT NOT NULL,
      miqdor DECIMAL(14,4) NOT NULL,
      PRIMARY KEY (tahlil_id, tovar_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_retsept_tarix(
      id INT AUTO_INCREMENT PRIMARY KEY,
      tahlil_id INT NOT NULL,
      tovar_id INT NOT NULL,
      eski DECIMAL(14,4) NULL,
      yangi DECIMAL(14,4) NULL,
      kim VARCHAR(120) NULL,
      sana DATETIME NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_buyurtma(
      order_id INT NOT NULL,
      tahlil_id INT NOT NULL,
      soni INT NOT NULL,
      sana DATETIME NOT NULL,
      PRIMARY KEY (order_id, tahlil_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_harakat(
      id INT AUTO_INCREMENT PRIMARY KEY,
      tovar_id INT NOT NULL,
      partiya_id INT NULL,
      tur VARCHAR(16) NOT NULL,
      miqdor DECIMAL(14,4) NOT NULL,
      birlik_narx DECIMAL(16,4) NULL,
      order_id INT NULL,
      tahlil_id INT NULL,
      bemor_id INT NULL,
      filial_id INT NULL,
      jurnal_id INT NULL,
      sabab VARCHAR(255) NULL,
      kim VARCHAR(120) NULL,
      sana DATETIME NOT NULL,
      KEY idx_omb_h_partiya (partiya_id),
      KEY idx_omb_h_tovar (tovar_id, sana),
      KEY idx_omb_h_order (order_id, tahlil_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_analizator(
      id INT AUTO_INCREMENT PRIMARY KEY,
      nomi VARCHAR(120) NOT NULL,
      model VARCHAR(120) NULL,
      aktiv TINYINT NOT NULL DEFAULT 1,
      UNIQUE KEY uq_omb_analizator (nomi)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # Kalibrovka va sifat nazorati (QC) — bitta jurnal, `tur` bilan ajraladi.
    """CREATE TABLE IF NOT EXISTS omb_jurnal(
      id INT AUTO_INCREMENT PRIMARY KEY,
      tur VARCHAR(16) NOT NULL,
      analizator_id INT NULL,
      tahlil_id INT NOT NULL,
      daraja VARCHAR(32) NULL,
      reagent_partiya_id INT NULL,
      material_partiya_id INT NULL,
      sarf_soni DECIMAL(14,4) NOT NULL,
      natija VARCHAR(500) NULL,
      izoh VARCHAR(255) NULL,
      keyingi_sana DATE NULL,
      kim VARCHAR(120) NULL,
      sana DATETIME NOT NULL,
      KEY idx_omb_jurnal (tur, tahlil_id, sana)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS omb_inventar(
      id INT AUTO_INCREMENT PRIMARY KEY,
      partiya_id INT NOT NULL,
      hisobiy DECIMAL(14,4) NOT NULL,
      haqiqiy DECIMAL(14,4) NOT NULL,
      sabab VARCHAR(255) NULL,
      kim VARCHAR(120) NULL,
      sana DATETIME NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
)


# ─────────────────────────── yordamchilar ───────────────────────────
def _q(cur, sql, args=()):
    """SELECT → lug'atlar ro'yxati (kursor turidan qat'i nazar)."""
    cur.execute(sql, args)
    nomlar = [u[0] for u in cur.description]
    return [dict(r) if isinstance(r, dict) else dict(zip(nomlar, r)) for r in cur.fetchall()]


def _bitta(cur, sql, args=()):
    r = _q(cur, sql, args)
    return r[0] if r else None


def _d(v):
    return Decimal(str(v if v is not None else 0)).quantize(_ANIQLIK)


def miqdor_oqi(v, nom="Miqdor", nol_mumkin=False):
    """«1 200,5» → Decimal. Musbat bo'lmasa ValueError."""
    try:
        n = Decimal(str(v).replace("\u00a0", "").replace(" ", "").replace(",", "."))
        if not n.is_finite():
            raise InvalidOperation
        n = n.quantize(_ANIQLIK)
    except (InvalidOperation, ValueError):
        raise ValueError(f"{nom} raqam bo'lishi kerak")
    if n < 0 or (n == 0 and not nol_mumkin):
        raise ValueError(f"{nom} musbat bo'lsin")
    return n


def sana_oqi(v, nom="Sana"):
    """date / datetime / «31.12.2027» / «2027-12-31» → date; bo'sh → None."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime.datetime):
        return v.date()
    if isinstance(v, datetime.date):
        return v
    s = str(v).strip()
    for matn, f in ((s, "%d.%m.%Y"), (s[:10], "%Y-%m-%d")):
        try:
            return datetime.datetime.strptime(matn, f).date()
        except ValueError:
            pass
    raise ValueError(f"{nom} noto'g'ri: {s} (masalan 31.12.2027)")


def srok_oqi(v, nom="Yaroqlilik muddati"):
    """Qutidagi yozuv → date: «31.12.2027», «31/12/2027», «31122027», «2027-12-31».
    Kuni yozilmagan bo'lsa («08/2027», «2027-08») — o'sha oyning oxirgi kuni."""
    if v is None or isinstance(v, datetime.date):
        return sana_oqi(v, nom)
    s = "".join(str(v).split()).replace("/", ".").replace("-", ".")
    if not s:
        return None
    if s.isdigit() and len(s) == 8:
        s = f"{s[:2]}.{s[2:4]}.{s[4:]}"
    q = s.split(".")
    try:
        if not all(x.isdigit() for x in q):
            raise ValueError
        if len(q[0]) == 4:
            q.reverse()
        if len(q[-1]) != 4:
            raise ValueError
        n = [int(x) for x in q]
        if len(n) == 3:
            return datetime.date(n[2], n[1], n[0])
        if len(n) == 2:
            keyingi = datetime.date(n[1] + n[0] // 12, n[0] % 12 + 1, 1) if 1 <= n[0] <= 12 else None
            if keyingi:
                return keyingi - datetime.timedelta(days=1)
    except (ValueError, OverflowError):
        pass
    raise ValueError(f"{nom} noto'g'ri: {v} (masalan 31.12.2027 yoki 08/2027)")


def _matn(v, n):
    return (" ".join(str(v or "").split()))[:n] or None


def _hozir():
    return datetime.datetime.now().replace(microsecond=0)


def _qulf(cur):
    """Ombor yozuvlarini navbatga qo'yadi: ikki kompyuter bitta partiyani birdan
    yechib, qoldiqni manfiy qilib yubormasin. Tranzaksiya tugaguncha ushlanadi —
    BIRINCHI so'rov bo'lsin (REPEATABLE READ da keyingi o'qishlar yangi holatni ko'rsin)."""
    if not _q(cur, "SELECT kalit FROM omb_sozlama WHERE kalit='qulf' FOR UPDATE"):
        raise RuntimeError("Ombor jadvallari tayyor emas (jadval_yarat chaqirilmagan)")


def tranzaksiya(conn):
    """Yozishdan oldin SHART: dastur ulanishi autocommit=True bilan ochiladi — unda
    `_qulf` darhol bo'shaydi va ROLLBACK hech narsani qaytarmaydi (kirim chala qoladi)."""
    conn.autocommit = False


def jadval_yarat(cur, conn=None):
    for s in JADVALLAR:
        cur.execute(s)
    cur.execute("INSERT IGNORE INTO omb_sozlama (kalit, qiymat) VALUES ('qulf', '1')")
    if conn is not None:
        conn.commit()


def ustun_tayyorla(conn):
    """Eski bazaga omb_tovar.sarf_asosi ustunini qo'shadi. Bo'lmasa ham ombor ishlayveradi (asos nomidan topiladi),
    shuning uchun boshqa kompyuter jadvalni band qilib tursa uzoq kutilmaydi."""
    cur = conn.cursor()
    try:
        cur.execute("SELECT * FROM omb_tovar WHERE 1=0")
        nomlar = [u[0] for u in cur.description]
        cur.fetchall()
        # O'z o'qishimiz tranzaksiyani ochiq qoldirmasin: Natija ulanishi autocommit=False, unda keyingi
        # `tenglashtir` «ochiq tranzaksiya bor» deb to'xtab, ombor ro'yxati bo'sh chiqardi (28.12.2026).
        conn.commit()
        if "sarf_asosi" in nomlar:
            return True
        try:
            cur.execute("SET SESSION lock_wait_timeout=5")
        except Exception:
            pass                            # SQLite (sinov)
        cur.execute("ALTER TABLE omb_tovar ADD COLUMN sarf_asosi VARCHAR(16) NULL")
        conn.commit()
        return True
    except Exception:
        conn.rollback()
        return False
    finally:
        cur.close()


# ─────────────────────────── sozlama ───────────────────────────
def boshlanish(cur):
    """Ombor hisobi boshlangan vaqt; None — hali yoqilmagan (sarf yechilmaydi)."""
    r = _bitta(cur, "SELECT qiymat FROM omb_sozlama WHERE kalit='boshlanish'")
    if not r or not r["qiymat"]:
        return None
    return datetime.datetime.strptime(r["qiymat"], "%Y-%m-%d %H:%M:%S")


def boshla(cur, vaqt=None):
    """Hisobni yoqadi. Shu vaqtdan OLDINGI buyurtmalar ombordan yechilmaydi.
    Bir marta: keyin sanani surish eski buyurtmalarni birdan yechib yuborardi."""
    _qulf(cur)
    if boshlanish(cur):
        raise ValueError("Ombor hisobi allaqachon boshlangan")
    vaqt = (vaqt or _hozir()).replace(microsecond=0)
    cur.execute("INSERT INTO omb_sozlama (kalit, qiymat) VALUES ('boshlanish', %s)",
                (vaqt.strftime("%Y-%m-%d %H:%M:%S"),))
    return vaqt


# ─────────────────────────── tovar va shtrix-kod ───────────────────────────
def _tovar_maydon(m):
    """Berilgan tovar maydonlarini tekshirib, bazaga yoziladigan ko'rinishga keltiradi."""
    out = {}
    for k, v in m.items():
        bosh = v in (None, "")
        if k == "nomi":
            v = _matn(v, 190)
            if not v:
                raise ValueError("Tovar nomini yozing")
        elif k == "turi":
            if v not in TOVAR_TURLARI:
                raise ValueError(f"Noma'lum tovar turi: {v}")
        elif k == "birlik":
            v = _matn(v, 16) or "test"
        elif k == "qadoqda":
            v = miqdor_oqi(v, "Qadoqdagi son")
        elif k == "min_qoldiq":
            v = miqdor_oqi(v or 0, "Minimal qoldiq", nol_mumkin=True)
        elif k in ("ishlab_chiqaruvchi", "saqlash"):
            v = _matn(v, 120)
        elif k == "ochilgach_kun":
            if not bosh and not (str(v).strip().isdigit() and int(v) > 0):
                raise ValueError("Ochilgandan keyingi muddat musbat butun son (kun) bo'lsin")
            v = None if bosh else int(v)
        elif k == "kunlik_sarf":
            v = None if bosh else miqdor_oqi(v, "Kunlik sarf")
        elif k == "sarf_asosi":
            if not bosh and v not in dict(SARF_ASOSLARI):
                raise ValueError(f"Noma'lum sarf asosi: {v}")
            v = None if bosh else v
        elif k == "aktiv":
            v = 1 if v else 0
        else:
            raise ValueError(f"Noma'lum maydon: {k}")
        out[k] = v
    return out


def tovar_qosh(cur, nomi, turi, birlik="test", qadoqda=1, min_qoldiq=0,
               ishlab_chiqaruvchi=None, saqlash=None, ochilgach_kun=None,
               kunlik_sarf=None, kod=None, sarf_asosi=None):
    m = _tovar_maydon({"nomi": nomi, "turi": turi, "ishlab_chiqaruvchi": ishlab_chiqaruvchi,
                       "birlik": birlik, "qadoqda": qadoqda, "saqlash": saqlash,
                       "min_qoldiq": min_qoldiq, "ochilgach_kun": ochilgach_kun,
                       "kunlik_sarf": kunlik_sarf, **({"sarf_asosi": sarf_asosi} if sarf_asosi else {})})
    if _bitta(cur, "SELECT id FROM omb_tovar WHERE nomi=%s", (m["nomi"],)):
        raise ValueError(f"Bunday tovar bor: {m['nomi']}")
    cur.execute(f"INSERT INTO omb_tovar ({', '.join(m)}) VALUES ({','.join(['%s'] * len(m))})",
                tuple(m.values()))
    tid = cur.lastrowid
    if kod:
        kod_bogla(cur, kod, tid)
    return tid


def tovar_tahrir(cur, tovar_id, **maydonlar):
    """Faqat berilgan maydonlarni o'zgartiradi. Qoldiq birlikda saqlanadi, shuning uchun
    harakati bor tovarning birligi o'zgarmaydi. `qadoqda` faqat keyingi kirimlarga ta'sir qiladi."""
    m = _tovar_maydon(maydonlar)
    if not m:
        return
    t = _tovar(cur, tovar_id)
    if m.get("birlik", t["birlik"]) != t["birlik"] and _bitta(
            cur, "SELECT id FROM omb_harakat WHERE tovar_id=%s LIMIT 1", (t["id"],)):
        raise ValueError(f"Bu tovarda kirim-chiqim bor, birligini ({t['birlik']}) o'zgartirib bo'lmaydi")
    if "nomi" in m and _bitta(cur, "SELECT id FROM omb_tovar WHERE nomi=%s AND id<>%s", (m["nomi"], t["id"])):
        raise ValueError(f"Bunday tovar bor: {m['nomi']}")
    if m.get("aktiv") == 0 and any(True for _ in partiyalar(cur, t["id"])):
        raise ValueError("Omborda qoldig'i bor tovarni yashirib bo'lmaydi")
    cur.execute(f"UPDATE omb_tovar SET {', '.join(k + '=%s' for k in m)} WHERE id=%s",
                tuple(m.values()) + (t["id"],))


def tovar_ochir(cur, tovar_id, kim=None):
    """Tovarni ro'yxatdan olib tashlaydi; shtrix-kodi va nomi bo'shaydi, tahlildan uziladi.
    Kirim-chiqimi bo'lmasa butunlay o'chadi (True). Bo'lsa — yashiriladi, tarix va hisobot saqlanadi (False)."""
    _qulf(cur)
    t = _tovar(cur, tovar_id)
    qoldiq = sum((p["qoldiq"] for p in partiyalar(cur, t["id"])), NOL)
    if qoldiq > 0:
        raise ValueError(f"Omborda {qoldiq.normalize():f} {t['birlik']} qoldig'i bor. Avval «Qancha qoldi / Tugadi» da "
                         "«Tugadi» ni bosing, keyin o'chiring")
    for r in _q(cur, "SELECT tahlil_id FROM omb_retsept WHERE tovar_id=%s", (t["id"],)):
        retsept_qoy(cur, r["tahlil_id"], t["id"], 0, kim=kim)
    cur.execute("DELETE FROM omb_kod WHERE tovar_id=%s", (t["id"],))
    if any(_bitta(cur, f"SELECT id FROM {j} WHERE tovar_id=%s LIMIT 1", (t["id"],)) for j in ("omb_harakat", "omb_partiya")):
        oxiri = f" (o'chirilgan {t['id']})"         # nomi noyob: shu nomda yangi tovar ochilsin
        cur.execute("UPDATE omb_tovar SET aktiv=0, nomi=%s WHERE id=%s", (t["nomi"][:190 - len(oxiri)] + oxiri, t["id"]))
        return False
    cur.execute("DELETE FROM omb_tovar WHERE id=%s", (t["id"],))
    return True


def _tovar(cur, tovar_id):
    t = _bitta(cur, "SELECT * FROM omb_tovar WHERE id=%s", (int(tovar_id),))
    if not t:
        raise ValueError("Tovar topilmadi")
    return t


# Skaner klaviatura kabi yozadi: Windows rus tilida tursa «EIA» o'rniga «УШФ» keladi.
_RUSDAN = str.maketrans("йцукенгшщзхъфывапролджэячсмитьбюЙЦУКЕНГШЩЗХЪФЫВАПРОЛДЖЭЯЧСМИТЬБЮ",
                        "qwertyuiop[]asdfghjkl;'zxcvbnm,.QWERTYUIOP{}ASDFGHJKL:\"ZXCVBNM<>")
_GS = "\x1d"                                # GS1: uzunligi o'zgaruvchan maydon oxiri
_GTIN_FIRMA = {"08435287": "BioSystems", "00816870": "Monobind"}


def _kod_toza(kod):
    return "".join(str(kod or "").split()).translate(_RUSDAN)[:64]


def _yymmdd(s):
    """GS1 sanasi; kuni 00 bo'lsa — oyning oxirgi kuni."""
    return srok_oqi(f"{s[2:4]}/20{s[:2]}" if s[4:] == "00" else f"{s[4:]}.{s[2:4]}.20{s[:2]}")


def _vektor_best(k):
    """0091061604270012800063 = 009106 (REF) 160427 (muddat) 00128 (lot) 00063 (quti raqami)."""
    m = re.fullmatch(r"(00\d{4})(\d{6})(\d{5})\d{5}", k)
    if not m:
        return None
    ref, d, lot = m.groups()
    return {"firma": "Vektor-Best", "kalit": "VB:" + ref, "lot": lot.lstrip("0") or None,
            "srok": srok_oqi(f"{d[:2]}.{d[2:4]}.20{d[4:]}")}


def _xema(k):
    """2104022122027 = 210 (REF) 402 (lot) 2 (lot bo'lagi) 12 2027 (muddat).
    Bo'lak yozilmagan (213309102027) yoki «/» bilan (221312/2012027) bo'lishi ham mumkin.
    Lot to'rt raqamli bo'lsa kod 13 belgiga sig'maydi va REF ning birinchi raqami tushib qoladi:
    2641021012027 = [2]26 4102 1 01 2027. Bunda REF tanish ro'yxatdan tiklanadi.
    Lot yil raqami va oydan boshlanadi (402 = 2024-02) — bo'linish to'g'riligi shundan tekshiriladi."""
    oy_yil = r"(0[1-9]|1[0-2])(20\d\d)"
    for qolip in (r"(\d{3})(\d{3,4})[/.](\d)", r"(\d{3})(\d{3})(\d?)", r"(\d{3})(\d{4})(\d)",
                  r"(\d{2})(\d{4})(\d)"):                # «/» ruscha tilda «.» bo'lib keladi
        m = re.fullmatch(qolip + oy_yil, k)
        if not m:
            continue
        ref, lot, bolak, oy, yil = m.groups()
        if not 1 <= int(lot[1:3]) <= 12 or (int(yil) - int(lot[0])) % 10 > 5:
            continue
        if len(ref) == 2:
            r = {x for t in TANISH for x in t["kodlar"] if x.startswith("XEMA:") and x.endswith(ref)}
            if len(r) != 1:
                continue
            ref = r.pop()[5:]
        return {"firma": "XEMA", "kalit": "XEMA:" + ref, "lot": f"{lot}/{bolak}" if bolak else lot,
                "srok": srok_oqi(f"{oy}/{yil}")}
    return None


def _gtin(g):
    """GTIN-14 nazorat raqami to'g'rimi."""
    return sum(int(x) * (3 if i % 2 == 0 else 1) for i, x in enumerate(g)) % 10 == 0


def _gs1_havola(k):
    """GS1 Digital Link QR: https://firma.com/01/08435287155099/10/0003539?17=280709"""
    m = re.match(r"https?:.*?/01/(\d{14})(?=[/?#]|$)", k, re.I)
    if not m or not _gtin(m.group(1)):
        return None
    lot, srok = re.search(r"/10/([^/?#]+)", k), re.search(r"[?&]17=(\d{6})", k)
    return {"firma": _GTIN_FIRMA.get(m.group(1)[:8]), "kalit": "GTIN:" + m.group(1),
            "lot": lot.group(1) if lot else None, "srok": _yymmdd(srok.group(1)) if srok else None}


def _gs1(k):
    """(01) tovar, (17) muddat, (10) lot — BioSystems, Monobind va boshqalar."""
    k = re.sub(r"^\][A-Za-z]\d", "", k)
    if k.startswith("(01)"):
        k = re.sub(r"\((\d{2,3})\)", lambda m: (_GS if m.start() else "") + m.group(1), k)
    k = k.lstrip(_GS)
    m = re.match(r"01(\d{14})", k)
    if not m:
        return None
    g = m.group(1)
    if not _gtin(g):
        return None                         # nazorat raqami noto'g'ri — bu GS1 emas
    out = {"firma": _GTIN_FIRMA.get(g[:8]), "kalit": "GTIN:" + g, "lot": None, "srok": None}
    k = k[16:].lstrip(_GS)
    while k:
        ai = k[:2]
        if ai in ("11", "13", "15", "17") and re.match(r"\d{6}", k[2:]):
            if ai == "17":
                out["srok"] = _yymmdd(k[2:8])
            k = k[8:].lstrip(_GS)
        elif ai in ("10", "21"):
            q, _, k = k[2:].partition(_GS)
            if ai == "10":
                # Skaner GS belgisini yubormasa lot oxiriga muddat yopishib qoladi.
                m = None if out["srok"] or k else re.fullmatch(r"(.+?)17(\d{6})", q)
                if m:
                    try:
                        out["srok"], q = _yymmdd(m.group(2)), m.group(1)
                    except ValueError:
                        pass
                out["lot"] = q if 0 < len(q) <= 20 else None
        elif ai == "20" and re.match(r"\d{2}", k[2:]):
            k = k[4:].lstrip(_GS)
        elif re.match(r"24[01]|30|37", k):  # katalog raqami, soni — kerak emas, o'tkazib yuboriladi
            _, _, k = k.partition(_GS)
        else:
            break
    return out


def kod_ajrat(kod):
    """Zavod kodi ichidagi ma'lumot: {firma, kalit, lot, srok} yoki None (oddiy kod).
    `kalit` — tovarning o'zgarmas qismi: Vektor-Best va XEMA kodi har lotda (har qutida) boshqacha."""
    xom = str(kod or "").strip(" \t\r\n").translate(_RUSDAN).replace(" ", "")
    for fn, k in ((_vektor_best, _kod_toza(kod)), (_xema, _kod_toza(kod)), (_gs1, xom), (_gs1_havola, xom)):
        try:
            a = fn(k)
        except ValueError:                  # ichidagi sana noto'g'ri — bu tuzilma emas
            a = None
        if a:
            return a
    return None


def kod_kaliti(kod):
    """Bazaga yoziladigan ko'rinish: ajratilsa — tovar qismi, aks holda kodning o'zi."""
    a = kod_ajrat(kod)
    return a["kalit"] if a else _kod_toza(kod)


def lot_mos(partiya_lot, lot):
    """XEMA kodida lot bo'lagi ba'zan yo'q: «309» yorliqdagi «309/2» ga ham mos."""
    p, n = (" ".join(str(x or "").split()).upper() for x in (partiya_lot, lot))
    return bool(n) and (p == n or p.startswith(n + "/"))


def kod_bogla(cur, kod, tovar_id):
    """Zavod shtrix-kodini tovarga bog'laydi. Kod boshqa tovarniki bo'lsa — xato."""
    kalit = kod_kaliti(kod)
    if not kalit:
        raise ValueError("Shtrix-kod bo'sh")
    if re.search(r"https?:|www\.|einfo\.", kalit, re.I):
        raise ValueError("Bu yo'riqnoma havolasi (QR), tovar kodi emas. Yonidagi boshqa kodni skaner qiling")
    _tovar(cur, tovar_id)
    bor = kod_top(cur, kod)
    if bor:
        if int(bor["id"]) == int(tovar_id):
            return
        raise ValueError(f"Bu shtrix-kod boshqa tovarniki: {bor['nomi']}")
    cur.execute("INSERT INTO omb_kod (kod, tovar_id) VALUES (%s,%s)", (kalit, int(tovar_id)))


def kod_top(cur, kod):
    """Skaner qilingan kod → tovar lug'ati yoki None (birinchi marta kelgan tovar)."""
    sql = "SELECT t.* FROM omb_kod k JOIN omb_tovar t ON t.id=k.tovar_id WHERE k.kod=%s"
    kalit, toliq = kod_kaliti(kod), _kod_toza(kod)
    t = _bitta(cur, sql, (kalit,))
    if t or (kalit == toliq and not re.match(r"(VB|XEMA|GTIN):", kalit)):
        return t
    # Kod ajratgichdan oldin (24.12.2026 gacha) to'liq holda saqlangan yozuvlar.
    eski = next((r["kod"] for r in _q(cur, "SELECT kod FROM omb_kod") if kod_kaliti(r["kod"]) == kalit), None)
    return _bitta(cur, sql, (eski,)) if eski else None


def kod_oxshash(cur, kod):
    """Tuzilishi noma'lum firma kodi har lotda boshqacha bo'lsa: boshi bir xil saqlangan kodning tovari
    (faqat TAKLIF — foydalanuvchi tasdiqlaydi). EAN/UPC da bosh qism firmaniki, u solishtirilmaydi."""
    k = _kod_toza(kod)
    if len(k) < 10 or kod_ajrat(kod) or (k.isdigit() and len(k) <= 13 and _gtin(k.zfill(14))):
        return None
    mos = {}
    for r in _q(cur, "SELECT kod, tovar_id FROM omb_kod"):
        b = r["kod"]
        if abs(len(b) - len(k)) > 2 or kod_ajrat(b) or re.match(r"(VB|XEMA|GTIN):", b):
            continue
        n = next((i for i, (x, y) in enumerate(zip(b.lower(), k.lower())) if x != y), min(len(b), len(k)))
        if n >= max(5, len(k) // 3):
            mos[r["tovar_id"]] = max(n, mos.get(r["tovar_id"], 0))
    eng = [t for t, n in mos.items() if n == max(mos.values())]
    return _tovar(cur, eng[0]) if len(eng) == 1 else None


def tanish_top(kod):
    """Kod bo'yicha tanish reagent (bazada hali yo'q bo'lsa ham) yoki None."""
    kalit = kod_kaliti(kod).upper()
    return next((t for t in TANISH if kalit and kalit in t["kodlar"]), None)


def _nom_kalit(s):
    return " ".join(str(s or "").split()).lower()


def tahlillar(cur):
    """Ombordan sarf ulanadigan faol laboratoriya tahlillari."""
    return sorted(({"id": int(t["id"]), "nomi": " ".join(str(t["nomi"]).split()), "narxi": _d(t.get("narxi"))}
                   for t in _q(cur, "SELECT * FROM tahlillar")
                   if t.get("aktiv", 1) and (t.get("soha") or "lab") == "lab" and (t.get("turi") or "test") == "test"),
                  key=lambda t: t["nomi"].lower())


def tanish_qosh(cur, kim=None):
    """Suratlardagi tanish reagentlarni ro'yxatga qo'shadi va tahliliga ulaydi. Qoldiq yozilmaydi.
    Borlari (kodi yoki nomi bo'yicha) o'zgarmaydi, faqat ulanmagan bo'lsa ulanadi. Qaytaradi: (yangi, ulangan)."""
    nomdan = {_nom_kalit(t["nomi"]): t["id"] for t in tahlillar(cur)}
    yangi = ulangan = 0
    for e in TANISH:
        if not e["qadoqda"]:
            continue
        t = next(filter(None, (kod_top(cur, k) for k in e["kodlar"])), None) or _bitta(
            cur, "SELECT * FROM omb_tovar WHERE nomi=%s", (e["nomi"],))
        if t:
            tid = t["id"]
        else:
            tid = tovar_qosh(cur, e["nomi"], e["turi"], birlik=e["birlik"], qadoqda=e["qadoqda"],
                             ishlab_chiqaruvchi=e["firma"], saqlash=e["saqlash"])
            yangi += 1
        for k in e["kodlar"]:
            if not _bitta(cur, "SELECT kod FROM omb_kod WHERE kod=%s", (k,)) and not kod_top(cur, k):
                cur.execute("INSERT INTO omb_kod (kod, tovar_id) VALUES (%s,%s)", (k, tid))
        tahlil = nomdan.get(_nom_kalit(e["tahlil"]))
        if tahlil and e["sarf"] and (not t or t["birlik"] == e["birlik"] or e["birlik"] == "test") and not _bitta(
                cur, "SELECT tovar_id FROM omb_retsept WHERE tovar_id=%s LIMIT 1", (tid,)):
            retsept_qoy(cur, tahlil, tid, e["sarf"], kim=kim)
            ulangan += 1
    return yangi, ulangan


def kodlar(cur):
    """{tovar_id: [kod, ...]} — qidiruv uchun."""
    out = {}
    for r in _q(cur, "SELECT kod, tovar_id FROM omb_kod ORDER BY kod"):
        out.setdefault(int(r["tovar_id"]), []).append(r["kod"])
    return out


def tovar_kodlari(cur, tovar_id):
    return [r["kod"] for r in _q(cur, "SELECT kod FROM omb_kod WHERE tovar_id=%s ORDER BY kod",
                                 (int(tovar_id),))]


# ─────────────────────────── harakat, partiya, qoldiq ───────────────────────────
def _harakat(cur, tovar_id, partiya_id, tur, miqdor, narx=None, order_id=None, tahlil_id=None,
             bemor_id=None, filial_id=None, jurnal_id=None, sabab=None, kim=None):
    cur.execute("""INSERT INTO omb_harakat (tovar_id, partiya_id, tur, miqdor, birlik_narx, order_id,
                       tahlil_id, bemor_id, filial_id, jurnal_id, sabab, kim, sana)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (tovar_id, partiya_id, tur, _d(miqdor), narx, order_id, tahlil_id, bemor_id,
                 filial_id, jurnal_id, _matn(sabab, 255), _matn(kim, 120), _hozir()))
    return cur.lastrowid


def kirim(cur, tovar_id, qadoq=None, miqdor=None, lot=None, srok=None, narx_jami=None,
          yetkazuvchi=None, faktura=None, kelgan_sana=None, kim=None, takror_kalit=None):
    """Yangi partiya. `qadoq` (quti soni) yoki `miqdor` (test/dona) — bittasi beriladi.
    `takror_kalit` — oyna ochilganda yaratiladi: «Saqlash» ikki marta bosilsa ham
    bitta partiya bo'ladi. Qaytaradi: partiya id."""
    _qulf(cur)
    takror_kalit = _matn(takror_kalit, 64)
    if takror_kalit:
        bor = _bitta(cur, "SELECT id FROM omb_partiya WHERE takror_kalit=%s", (takror_kalit,))
        if bor:
            return bor["id"]
    t = _tovar(cur, tovar_id)
    if not t["aktiv"]:                      # boshqa kompyuterda hozirgina o'chirilgan
        raise ValueError("Bu tovar o'chirilgan. Oynani yangilang (F5)")
    if (qadoq in (None, "")) == (miqdor in (None, "")):
        raise ValueError("Quti sonini yoki dona/test sonini kiriting (bittasini)")
    if miqdor in (None, ""):
        n = (miqdor_oqi(qadoq, "Quti soni") * _d(t["qadoqda"])).quantize(_ANIQLIK)
    else:
        n = miqdor_oqi(miqdor)
    kelgan = sana_oqi(kelgan_sana, "Kelgan sana") or datetime.date.today()
    muddat = srok_oqi(srok)
    if muddat and muddat < kelgan:
        raise ValueError("Yaroqlilik muddati kelgan sanadan oldin — tekshiring")
    if not muddat and t["turi"] != "rasxodniy":
        raise ValueError("Yaroqlilik muddatini kiriting")
    jami = miqdor_oqi(narx_jami, "Narx", nol_mumkin=True) if narx_jami not in (None, "") else None
    birlik = (jami / n).quantize(_ANIQLIK) if jami is not None else None
    cur.execute("""INSERT INTO omb_partiya (tovar_id, lot, srok, kelgan_sana, yetkazuvchi, faktura,
                       boshlangich, narx_jami, birlik_narx, takror_kalit, kim, yozilgan)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (t["id"], _matn(lot, 64), muddat, kelgan, _matn(yetkazuvchi, 190), _matn(faktura, 64),
                 n, jami, birlik, takror_kalit, _matn(kim, 120), _hozir()))
    pid = cur.lastrowid
    _harakat(cur, t["id"], pid, "kirim", n, birlik, kim=kim)
    return pid


def ochildi(cur, partiya_id, sana=None):
    """Partiya (flakon) ochildi — ochilgandan keyingi muddat shu kundan hisoblanadi."""
    s = sana_oqi(sana) or datetime.date.today()
    cur.execute("UPDATE omb_partiya SET ochilgan_sana=%s WHERE id=%s", (s, int(partiya_id)))


def _yaroqli_gacha(p):
    """Oxirgi yaroqli kun: srok va (ochilgan bo'lsa) ochilgach_kun dan qaysi biri oldin."""
    kunlar = [sana_oqi(p["srok"])]
    och = sana_oqi(p["ochilgan_sana"])
    if och and p["ochilgach_kun"]:
        kunlar.append(och + datetime.timedelta(days=int(p["ochilgach_kun"])))
    kunlar = [k for k in kunlar if k]
    return min(kunlar) if kunlar else None


def partiyalar(cur, tovar_id=None, bugun=None, tugagan_ham=False):
    """Partiyalar qoldig'i bilan, FEFO tartibida (muddati eng yaqin — birinchi)."""
    bugun = bugun or datetime.date.today()
    shart, args = ("WHERE p.tovar_id=%s", (int(tovar_id),)) if tovar_id else ("", ())
    out = []
    for p in _q(cur, f"""
            SELECT p.id, p.tovar_id, t.nomi, t.turi, t.birlik, t.ochilgach_kun, p.lot, p.srok,
                   p.kelgan_sana, p.yetkazuvchi, p.faktura, p.boshlangich, p.birlik_narx,
                   p.ochilgan_sana, COALESCE(h.q, 0) AS qoldiq, h.oxirgi
            FROM omb_partiya p
            JOIN omb_tovar t ON t.id = p.tovar_id
            LEFT JOIN (SELECT partiya_id, SUM(miqdor) AS q, MAX(sana) AS oxirgi FROM omb_harakat
                       WHERE partiya_id IS NOT NULL GROUP BY partiya_id) h ON h.partiya_id = p.id
            {shart}""", args):
        p["qoldiq"] = _d(p["qoldiq"])
        if p["qoldiq"] <= 0 and not tugagan_ham:
            continue
        p["yaroqli_gacha"] = _yaroqli_gacha(p)
        p["otgan"] = bool(p["yaroqli_gacha"] and p["yaroqli_gacha"] < bugun)
        out.append(p)
    cheksiz = datetime.date.max
    out.sort(key=lambda p: (p["yaroqli_gacha"] or cheksiz, sana_oqi(p["kelgan_sana"]), p["id"]))
    return out


def lot_rejasi(t, ps, bugun=None):
    """Bitta tovar lotlari qaysi tartibda ketadi. ps — `partiyalar` (FEFO tartibida, tugagani ham bo'lishi mumkin).
    Qaytaradi {partiya id: {"avval": hozir shu lot ishlatiladi, "yetadi": qaysi kungacha yetadi yoki None,
    "ortadi": muddati kelguncha ishlatib ulgurilmaydi}} — faqat qoldig'i bor yaroqli lotlar."""
    bugun, tez = bugun or datetime.date.today(), t.get("kunlik")
    out, jami = {}, NOL
    ketgan = max(NOL, t["qoldiq"] - t["taxminiy"]) if t.get("taxminiy") is not None else NOL
    for p in ps:
        if p["qoldiq"] <= 0 or p["otgan"]:
            continue
        jami += p["qoldiq"]
        yetadi = bugun + datetime.timedelta(days=min(3650, int(max(NOL, jami - ketgan) / tez))) if tez else None
        out[int(p["id"])] = {"avval": not out, "yetadi": yetadi,
                             "ortadi": bool(yetadi and p["yaroqli_gacha"] and yetadi > p["yaroqli_gacha"])}
    return out


def _yech(cur, tovar_id, kerak, tur, partiyasiz=False, bugun=None, **h):
    """FEFO bo'yicha yaroqli partiyalardan yechadi. Yetmasa: partiyasiz=True — qolgani
    partiyasiz yoziladi; aks holda ValueError (hech narsa yozilmaydi)."""
    kerak = _d(kerak)
    yaroqli = [p for p in partiyalar(cur, tovar_id, bugun) if not p["otgan"]]
    bor = sum((p["qoldiq"] for p in yaroqli), NOL)
    if bor < kerak and not partiyasiz:
        t = _tovar(cur, tovar_id)
        raise ValueError(f"Qoldiq yetmaydi: {t['nomi']} — yaroqli {bor.normalize():f} {t['birlik']}")
    for p in yaroqli:
        if kerak <= 0:
            break
        n = min(kerak, p["qoldiq"])
        _harakat(cur, tovar_id, p["id"], tur, -n, p["birlik_narx"], **h)
        kerak -= n
    if kerak > 0:
        _harakat(cur, tovar_id, None, tur, -kerak, None, **h)
    return kerak  # partiyasiz qolgan miqdor


def _partiyadan(cur, partiya_id, n, tur, **h):
    p = next((x for x in partiyalar(cur, tugagan_ham=True) if int(x["id"]) == int(partiya_id)), None)
    if not p:
        raise ValueError("Partiya topilmadi")
    if p["otgan"] and tur not in ("muddat", "brak"):
        raise ValueError(f"Muddati o'tgan partiya: {p['nomi']}, lot {p['lot'] or '—'}")
    if n > p["qoldiq"]:
        raise ValueError(f"Qoldiq yetmaydi: {p['nomi']}, lot {p['lot'] or '—'} — "
                         f"{p['qoldiq'].normalize():f} {p['birlik']}")
    return _harakat(cur, p["tovar_id"], p["id"], tur, -n, p["birlik_narx"], **h)


def chiqim(cur, tur, miqdor, tovar_id=None, partiya_id=None, sabab=None, kim=None, tahlil_id=None):
    """Qo'lda chiqim: aniq partiyadan yoki (partiya berilmasa) FEFO bo'yicha."""
    if tur not in CHIQIM_TURLARI:
        raise ValueError(f"Chiqim turi noto'g'ri: {tur}")
    n = miqdor_oqi(miqdor)
    if tur in ("brak", "muddat") and not partiya_id:
        raise ValueError("Qaysi partiya ekanini tanlang")
    _qulf(cur)
    if partiya_id:
        _partiyadan(cur, partiya_id, n, tur, sabab=sabab, kim=kim, tahlil_id=tahlil_id)
    elif tovar_id:
        _yech(cur, tovar_id, n, tur, sabab=sabab, kim=kim, tahlil_id=tahlil_id)
    else:
        raise ValueError("Tovar yoki partiyani tanlang")


def inventar(cur, partiya_id, haqiqiy, sabab=None, kim=None):
    """Sanab chiqilgan haqiqiy son. Farq tuzatish yozuvi bilan kiritiladi. Qaytaradi: farq."""
    n = miqdor_oqi(haqiqiy, "Haqiqiy son", nol_mumkin=True)
    _qulf(cur)
    p = next((x for x in partiyalar(cur, tugagan_ham=True) if int(x["id"]) == int(partiya_id)), None)
    if not p:
        raise ValueError("Partiya topilmadi")
    farq = n - p["qoldiq"]
    cur.execute("INSERT INTO omb_inventar (partiya_id, hisobiy, haqiqiy, sabab, kim, sana) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (p["id"], p["qoldiq"], n, _matn(sabab, 255), _matn(kim, 120), _hozir()))
    if farq:
        _harakat(cur, p["tovar_id"], p["id"], "inventar", farq, p["birlik_narx"],
                 sabab=sabab or "Inventarizatsiya", kim=kim)
    return farq


def qolgani(cur, tovar_id, qolgan, kim=None, sabab=None):
    """«Qancha qoldi» yoki «Tugadi» (0): tovar bo'yicha sanaldi, kamaygani sarf deb yoziladi.
    Rasxodniyda bu odatiy sarf (o'rtacha shundan chiqadi), reagentda — inventarizatsiya farqi.
    Qaytaradi: sarf (musbat) yoki ortiqcha chiqqani (manfiy)."""
    n = miqdor_oqi(qolgan, "Qolgan soni", nol_mumkin=True)
    _qulf(cur)
    t = _tovar(cur, tovar_id)
    hammasi = partiyalar(cur, t["id"], tugagan_ham=True)
    if not hammasi and t["turi"] == "rasxodniy" and n > 0:     # birinchi sanash — boshlang'ich qoldiq
        kirim(cur, t["id"], miqdor=n, kim=kim)
        return NOL
    if not hammasi:
        raise ValueError("Bu tovarda hali kirim yo'q. Avval kirim qiling")
    ps = [p for p in hammasi if p["qoldiq"] > 0 and (n == 0 or not p["otgan"])]
    farq = sum((p["qoldiq"] for p in ps), NOL) - n
    tur = "rasxod" if t["turi"] == "rasxodniy" else "inventar"
    sabab = sabab or ("Tugadi" if n == 0 else "Sanaldi")
    if farq < 0:
        p = max(ps or hammasi, key=lambda x: x["id"])
        _harakat(cur, t["id"], p["id"], "inventar", -farq, p["birlik_narx"], sabab=sabab, kim=kim)
    elif not farq:                          # son o'zgarmagan: sanalgan kuni baribir kerak, sarf shundan chiqadi
        _harakat(cur, t["id"], max(ps or hammasi, key=lambda x: x["id"])["id"], tur, NOL, sabab=sabab, kim=kim)
    qol = farq
    for p in ps:
        if qol <= 0:
            break
        k = min(qol, p["qoldiq"])
        _harakat(cur, t["id"], p["id"], tur, -k, p["birlik_narx"], sabab=sabab, kim=kim)
        qol -= k
    return farq


def sarf_asosi(t):
    """Rasxodniy nimaga ketadi: tanlangani, tanlanmagan bo'lsa nomidan. Topilmasa «kun»."""
    if t.get("sarf_asosi"):
        return t["sarf_asosi"]
    nom = str(t.get("nomi") or "").lower().replace("‘", "'").replace("’", "'").replace("`", "'").replace("ʻ", "'")
    return next((k for k, r in _ASOS_NOMDAN if re.search(r, nom)), "kun")


def _vaqt(v):
    """MySQL datetime yoki SQLite matni → datetime."""
    return v if v is None or isinstance(v, datetime.datetime) else datetime.datetime.fromisoformat(str(v)[:19])


def idishlar(gem, bio, ifa, coag, urine, test):
    """Bitta tashrifda (bir bemor, bir kun) nimalar ketadi. `bio` — har xil bioximiya soni, qolganlari bor-yo'qligi."""
    zardob = ifa or bio > MAYDA_BIO or (not gem and (bio or test))
    return {k for k, bor in (("edta", gem), ("zardob", zardob), ("sitrat", coag), ("siydik", urine),
                             ("qon", gem or bio or ifa or coag or test), ("bemor", True)) if bor}


class Oqim:
    """Oqim: berilgan vaqt oralig'ida nechta bemorga umumiy qon, zardob... kerak bo'lgan yoki nechta tahlil qilingan."""

    def __init__(self, vaqtlar, bugun, birinchi=None):
        """vaqtlar: {kalit: [vaqt, ...]}; birinchi — bazadagi eng birinchi buyurtma vaqti."""
        self.vaqtlar = {k: sorted(v) for k, v in vaqtlar.items()}
        self.birinchi = birinchi or min((x[0] for x in self.vaqtlar.values() if x), default=None)
        self.bugun = datetime.datetime.combine(bugun, datetime.time())

    def soni(self, asos, dan, gacha=None):
        v = self.vaqtlar.get(asos, [])
        return (len(v) if gacha is None else bisect.bisect_right(v, gacha)) - bisect.bisect_right(v, dan)

    def kunlik(self, asos):
        """Oxirgi 28 kunda (to'rt hafta: dushanba ham, yakshanba ham teng kiradi) kuniga o'rtacha."""
        dan = self.bugun - datetime.timedelta(days=28)
        v = [x for x in self.vaqtlar.get(asos, []) if dan <= x < self.bugun]
        kun = min(28, (self.bugun.date() - (self.birinchi or self.bugun).date()).days)
        return Decimal(len(v)) / kun if kun > 0 else NOL


def oqim_ol(cur, dan, bugun):
    guruh = {k: [] for k in ("GEM", "BIO", "IFA", "COAG", "URINE", "TEST")}
    for t in _q(cur, "SELECT * FROM tahlillar"):
        s = str(t.get("sample") or "").strip().upper()
        if s in guruh and not (s == "TEST" and _QONSIZ.search(str(t["nomi"] or ""))):
            guruh[s].append(int(t["id"]))
    ich = {k: ",".join(map(str, v)) or "0" for k, v in guruh.items()}
    bormi = ", ".join(f"MAX(CASE WHEN oi.tahlil_id IN ({ich[k]}) THEN 1 ELSE 0 END) AS {k.lower()}_bor"
                      for k in ich if k != "BIO")
    tashriflar = [(_vaqt(r["vaqt"]), idishlar(int(r["gem_bor"] or 0), int(r["bio_soni"] or 0), int(r["ifa_bor"] or 0),
                                             int(r["coag_bor"] or 0), int(r["urine_bor"] or 0), int(r["test_bor"] or 0)))
                 for r in _q(cur, f"""SELECT MIN(o.sana_vaqt) AS vaqt, {bormi},
                       COUNT(DISTINCT CASE WHEN oi.tahlil_id IN ({ich['BIO']}) THEN oi.tahlil_id END) AS bio_soni
                     FROM orders o JOIN order_items oi ON oi.order_id = o.id
                     WHERE o.status <> 'cancelled' AND o.sana_vaqt >= %s
                     GROUP BY o.bemor_id, DATE(o.sana_vaqt)""", (dan,))]
    return Oqim({k: [v for v, a in tashriflar if k in a] for k, _ in SARF_ASOSLARI}, bugun)


def tahlil_oqimi(cur, dan, bugun, idlar, nomdan):
    """Shu tahlillar qachon va nechta qilingan. nomdan: {nom kaliti: id} — tahlil_id si yozilmagan qatorlar uchun."""
    v = {int(i): [] for i in idlar}
    for r in _q(cur, f"""SELECT oi.tahlil_id AS t, oi.nomi AS nomi, oi.qty AS qty, o.sana_vaqt AS vaqt
                         FROM orders o JOIN order_items oi ON oi.order_id = o.id
                         WHERE o.status <> 'cancelled' AND o.sana_vaqt >= %s
                           AND (oi.tahlil_id IS NULL OR oi.tahlil_id IN ({','.join(map(str, v)) or 0}))""", (dan,)):
        i = r["t"] if r["t"] is not None else nomdan.get(_nom_kalit(r["nomi"]))
        if i is not None and int(i) in v:
            v[int(i)] += [_vaqt(r["vaqt"])] * max(1, int(r["qty"] or 1))
    return Oqim(v, bugun, _vaqt((_bitta(cur, "SELECT MIN(sana_vaqt) AS m FROM orders") or {}).get("m")))


def _prognoz(t, kunlar, bugun):
    """Reagent: oxirgi 30 kundagi haqiqiy sarfdan (kamida 7 kunlik) kunlik sarf va tugash sanasi."""
    ch = [(k, q) for k, q in kunlar if q]
    out = {"kunlik": None, "taxminiy": None, "tugash": None}
    dan = max(ch[0][0], bugun - datetime.timedelta(days=29)) if ch else bugun
    n = (bugun - dan).days + 1
    tez = sum((q for k, q in ch if k >= dan), NOL) / n if n >= 7 else NOL
    if tez > 0:
        out.update(kunlik=tez, taxminiy=t["qoldiq"], tugash=_tugash(t["qoldiq"], t["qoldiq"], tez, bugun))
    return out


def _prognoz_reagent(t, yozuvlar, bosh, bugun, oqim, boshlandi):
    """Reagent tugashi TAHLILLAR sonidan (egasi, 25.12.2026): kirimdan keyin bir hafta kutilmaydi va avtomatik
    chiqim yoqilmagan bo'lsa ham ishlaydi.

    Tahlilga ulangan: 1 tahlilga sarf × tahlillar soni; oxirgi sanashdan (yoki kirimdan) beri hali yechilmagani ham
    ayriladi. Ulanmagan bioximiya reagenti (necha ml ketishi noma'lum): qolgani bir marta sanalsa, sarf shu oraliqda
    qilingan tahlillarga bo'linadi va «1 tahlilga ≈ 0,3 ml» o'zi chiqadi."""
    kun = lambda inv: [(v.date(), q) for v, q in _kunma_kun([y for y in yozuvlar if not y[2]], inv)]
    out = dict(_prognoz(t, kun(False), bugun), tahlilga=None)
    if not bosh or not oqim or not t["tahlillar"]:
        return out
    dan, sanoq = _sanoqlar(_kunma_kun([y for y in yozuvlar if y[2]], True), bosh)
    oxirgi, gacha = sanoq[-1][0] if sanoq else dan, None
    if t["ulangan"]:
        ulush = t["tahlillar"]
        gacha = boshlandi                   # undan keyingi buyurtmalar qoldiqdan allaqachon yechilgan
    else:
        a = next(iter(t["tahlillar"]))
        n = oqim.soni(a, dan, oxirgi) if sanoq else 0
        sarf = sum((q for v, q, _ in yozuvlar if dan < v <= oxirgi), NOL)
        if n < ENG_KAM_TASHRIF or sarf <= 0:
            return out
        out["tahlilga"] = sarf / n
        ulush = {a: sarf / n}
    ketgan = NOL if gacha and gacha <= oxirgi else sum((m * oqim.soni(a, oxirgi, gacha) for a, m in ulush.items()), NOL)
    tez = max(sum((m * oqim.kunlik(a) for a, m in ulush.items()), NOL), out["kunlik"] or NOL)
    taxminiy = max(NOL, t["qoldiq"] - ketgan)
    out.update(taxminiy=taxminiy, kunlik=tez or None, tugash=_tugash(t["qoldiq"], taxminiy, tez, bugun) if tez > 0 else None)
    return out


def _tugash(qoldiq, taxminiy, tez, bugun):
    return bugun + datetime.timedelta(days=min(3650, int(taxminiy / tez))) if qoldiq > 0 else None


def _sanoqlar(kunlar, bosh):
    """(boshlanish vaqti, [(sanash vaqti, sarf), ...]): oxirgi 6 ta oraliq. Kirim kunidagi qayta sanash —
    xatoni tuzatish, u kungi farq sarf emas."""
    if kunlar and bosh and (kunlar[0][0].date() == bosh.date() or (kunlar[-1][0] - bosh).days > 365):
        bosh, kunlar = kunlar[0][0], kunlar[1:]
    return (kunlar[-7][0], kunlar[-6:]) if len(kunlar) > 6 else (bosh, kunlar)


def _prognoz_rasxodniy(t, kunlar, bosh, bugun, oqim=None):
    """Rasxodniy har kuni yozilmaydi, faqat sanaladi. Sanashlar orasidagi sarf o'sha oraliqda kelgan bemorlarga
    bo'linadi, oxirgi sanashdan beri ketgani ham kelgan bemorlar soni bilan ayriladi. Asos «kun» bo'lsa yoki
    bemorlar hali kam bo'lsa — kunlik o'rtacha, u ham bo'lmasa qo'lda yozilgan taxminiy kunlik sarf."""
    out = {"kunlik": None, "taxminiy": None, "tugash": None, "bemorga": None, "sarf_oshdi": None}
    if not bosh:
        return out
    qoldiq, asos = t["qoldiq"], t["asos"]
    dan, ch = _sanoqlar(kunlar, bosh)
    oxirgi, sarf = (ch[-1][0] if ch else dan), sum((q for _, q in ch), NOL)
    if oqim and asos != "kun" and sarf > 0 and oqim.soni(asos, dan, oxirgi) >= ENG_KAM_TASHRIF:
        b = out["bemorga"] = sarf / oqim.soni(asos, dan, oxirgi)
        taxminiy, tez = qoldiq - b * oqim.soni(asos, oxirgi), b * oqim.kunlik(asos)
        if len(ch) > 1:                     # oxirgi oraliqda 1 bemorga oldingidan ko'p ketdimi (isrof, yo'qotish)
            n1, n2 = oqim.soni(asos, dan, ch[-2][0]), oqim.soni(asos, ch[-2][0], oxirgi)
            if min(n1, n2) >= ENG_KAM_TASHRIF and sarf > ch[-1][1]:
                k = (ch[-1][1] / n2) / ((sarf - ch[-1][1]) / n1)
                out["sarf_oshdi"] = int((k - 1) * 100) if k >= SARF_OSHDI else None
    else:
        n = (oxirgi.date() - dan.date()).days
        tez = sarf / n if n > 0 and sarf > 0 else _d(t["kunlik_sarf"])
        taxminiy = qoldiq - tez * max(0, (bugun - oxirgi.date()).days)
    if tez <= 0 and out["bemorga"] is None:
        return out
    taxminiy = max(NOL, taxminiy)
    out.update(taxminiy=taxminiy, kunlik=tez if tez > 0 else None,
               tugash=_tugash(qoldiq, taxminiy, tez, bugun) if tez > 0 else None)
    return out


def _kunma_kun(yozuvlar, rasx):
    """[(vaqt, sarf, inventarmi)] → har kunga bitta (oxirgi vaqt, jami sarf). Reagentda inventarizatsiya farqi — sarf emas."""
    kun = {}
    for v, q, inv in yozuvlar:
        if rasx or not inv:
            eski = kun.get(v.date(), (v, NOL))
            kun[v.date()] = (max(eski[0], v), eski[1] + q)
    return [kun[k] for k in sorted(kun)]


def _prognoz_uchun(fn):
    """Buyurtmalarni o'qib bo'lmasa prognoz chiqmaydi, xolos: qoldiqlar ro'yxati baribir ochilishi kerak."""
    try:
        return fn()
    except Exception as e:
        print(f"[DEBUG] ombor prognozi: {e}")
        return None


def _reagent_oqimi(cur, royxat, kunlar, boshi, bugun):
    """Har reagentga `tahlillar` {id: 1 tahlilga sarf} va `ulangan` ni yozadi. Qaytaradi: (boshlanish, Oqim yoki None).
    Ulanmagan bo'lsa tanish ro'yxatdagi tahlili olinadi, sarfi None: u sanashdan topiladi."""
    ret = {}
    for r in _q(cur, "SELECT tovar_id, tahlil_id, miqdor FROM omb_retsept"):
        ret.setdefault(int(r["tovar_id"]), {})[int(r["tahlil_id"])] = _d(r["miqdor"])
    tanish = {_nom_kalit(e["nomi"]): e["tahlil"] for e in TANISH if e["tahlil"]}
    nomdan, dan, idlar = None, [], set()
    for t in royxat:
        t["tahlillar"], t["ulangan"] = ret.get(int(t["id"]), {}), int(t["id"]) in ret
    for t in royxat:
        i = int(t["id"])
        if t["turi"] == "rasxodniy" or i not in boshi:
            continue
        sanoq = _kunma_kun([y for y in kunlar.get(i, []) if y[2]], True)
        nom = tanish.get(_nom_kalit(t["nomi"]))
        if not t["ulangan"] and not (nom and sanoq):
            continue                        # tahlili noma'lum yoki hali sanalmagan: buyurtmalarni o'qish befoyda
        if nomdan is None:
            nomdan = {_nom_kalit(x["nomi"]): int(x["id"]) for x in _q(cur, "SELECT id, nomi FROM tahlillar ORDER BY id DESC")}
        if not t["ulangan"]:
            t["tahlillar"] = {nomdan[_nom_kalit(nom)]: None} if _nom_kalit(nom) in nomdan else {}
        if t["tahlillar"]:
            idlar |= set(t["tahlillar"])
            dan.append(sanoq[-1][0] if t["ulangan"] and sanoq else _sanoqlar(sanoq, boshi[i])[0])
    if not idlar:
        return None, None
    oy = datetime.datetime.combine(bugun, datetime.time()) - datetime.timedelta(days=28)
    return boshlanish(cur), tahlil_oqimi(cur, min(dan + [oy]), bugun, idlar, nomdan)


def tovarlar(cur, bugun=None, yaqin_kun=30):
    """Ombor ro'yxati: har tovar — yaroqli qoldiq, muddati o'tgani, partiyasiz sarf, narx, prognoz, belgilar."""
    bugun = bugun or datetime.date.today()
    guruh, narxlar, kunlar = {}, {}, {}
    for p in sorted(partiyalar(cur, bugun=bugun, tugagan_ham=True), key=lambda p: p["id"]):
        if p["birlik_narx"] is not None:
            narxlar[int(p["tovar_id"])] = _d(p["birlik_narx"])      # oxirgi ma'lum narx
    for p in partiyalar(cur, bugun=bugun):
        guruh.setdefault(int(p["tovar_id"]), []).append(p)
    for r in _q(cur, """SELECT tovar_id, DATE(sana) AS kun, MAX(sana) AS vaqt, SUM(-miqdor) AS q,
                               MAX(CASE WHEN tur='inventar' THEN 1 ELSE 0 END) AS inv
                        FROM omb_harakat WHERE tur NOT IN ('kirim','brak','muddat') AND sana >= %s
                        GROUP BY tovar_id, DATE(sana), CASE WHEN tur='inventar' THEN 1 ELSE 0 END ORDER BY kun""",
                (bugun - datetime.timedelta(days=365),)):
        kunlar.setdefault(int(r["tovar_id"]), []).append((_vaqt(r["vaqt"]), _d(r["q"]), int(r["inv"])))
    boshi = {int(r["tovar_id"]): _vaqt(r["b"]) for r in _q(
        cur, "SELECT tovar_id, MIN(sana) AS b FROM omb_harakat GROUP BY tovar_id")}
    partiyasiz = {int(r["tovar_id"]): -_d(r["q"]) for r in _q(
        cur, "SELECT tovar_id, SUM(miqdor) AS q FROM omb_harakat WHERE partiya_id IS NULL GROUP BY tovar_id")}
    out = []
    royxat = _q(cur, "SELECT * FROM omb_tovar WHERE aktiv=1 ORDER BY nomi")
    dan = []
    for t in royxat:
        t["asos"] = sarf_asosi(t) if t["turi"] == "rasxodniy" else None
        if t["asos"] not in (None, "kun") and kunlar.get(int(t["id"])) and int(t["id"]) in boshi:
            dan.append(_sanoqlar(_kunma_kun(kunlar[int(t["id"])], True), boshi[int(t["id"])])[0])
    # Bemorlar oqimi faqat sanalgan rasxodniy bo'lsa o'qiladi; 28 kun — kunlik o'rtacha uchun.
    oqim = _prognoz_uchun(lambda: oqim_ol(cur, min(dan + [datetime.datetime.combine(
        bugun, datetime.time()) - datetime.timedelta(days=28)]), bugun)) if dan else None
    for t in royxat:
        t["tahlillar"], t["ulangan"] = {}, False
    boshlandi, reagent_oqim = _prognoz_uchun(lambda: _reagent_oqimi(cur, royxat, kunlar, boshi, bugun)) or (None, None)
    for t in royxat:
        ps = guruh.get(int(t["id"]), [])
        yaroqli = [p for p in ps if not p["otgan"]]
        t["qoldiq"] = sum((p["qoldiq"] for p in yaroqli), NOL)
        t["otgan_qoldiq"] = sum((p["qoldiq"] for p in ps if p["otgan"]), NOL)
        t["partiyasiz"] = partiyasiz.get(int(t["id"]), NOL)
        t["qiymat"] = sum((p["qoldiq"] * _d(p["birlik_narx"]) for p in yaroqli), NOL)
        t["eng_yaqin"] = yaroqli[0]["yaroqli_gacha"] if yaroqli else None
        t["kirimsiz"] = int(t["id"]) not in boshi       # faqat ro'yxatda, hali kirim ham, sarf ham yo'q
        t["tugagan"] = t["qoldiq"] <= 0 and not t["kirimsiz"]
        t["kam"] = t["qoldiq"] > 0 and t["qoldiq"] <= _d(t["min_qoldiq"])
        n = sum((p["qoldiq"] for p in yaroqli if p["birlik_narx"] is not None), NOL)
        t["narx"] = t["qiymat"] / n if n > 0 else narxlar.get(int(t["id"]))
        rasx, bosh = t["turi"] == "rasxodniy", boshi.get(int(t["id"]))
        kun = _kunma_kun(kunlar.get(int(t["id"]), []), rasx)
        t["bemorga"] = t["sarf_oshdi"] = t["tahlilga"] = None
        t.update(_prognoz_rasxodniy(t, kun, bosh, bugun, oqim) if rasx else
                 _prognoz_reagent(t, kunlar.get(int(t["id"]), []), bosh, bugun, reagent_oqim, boshlandi))
        t["sanalgan"] = kun[-1][0].date() if rasx and kun else None
        bosh = t["boshi"] = t["sanalgan"] or (bosh and bosh.date())
        t["sanalmagan_kun"] = (bugun - bosh).days if rasx and bosh else None
        if t["taxminiy"] is not None:                   # hisobdagisi oxirgi sanashniki, hozirgisi kamroq
            t["kam"] = t["qoldiq"] > 0 and t["taxminiy"] <= _d(t["min_qoldiq"])
        t["muddat_yaqin"] = bool(t["eng_yaqin"] and (t["eng_yaqin"] - bugun).days <= yaqin_kun)
        out.append(t)
    return out


def harakatlar(cur, tovar_id=None, partiya_id=None, limit=500):
    """Harakatlar tarixi, eng yangisi birinchi."""
    shart, args = [], []
    for ustun, v in (("h.tovar_id", tovar_id), ("h.partiya_id", partiya_id)):
        if v:
            shart.append(f"{ustun}=%s")
            args.append(int(v))
    return _q(cur, f"""
        SELECT h.id, h.sana, h.tur, h.miqdor, h.birlik_narx, h.order_id, h.filial_id, h.sabab, h.kim,
               h.tovar_id, h.partiya_id, t.nomi, t.birlik, p.lot
        FROM omb_harakat h
        JOIN omb_tovar t ON t.id = h.tovar_id
        LEFT JOIN omb_partiya p ON p.id = h.partiya_id
        {"WHERE " + " AND ".join(shart) if shart else ""}
        ORDER BY h.id DESC LIMIT {int(limit)}""", tuple(args))


# ─────────────────────────── retseptura ───────────────────────────
def retsept_qoy(cur, tahlil_id, tovar_id, miqdor, kim=None):
    """Bitta tahlilga `miqdor` tovar ketadi; 0 — qatorni olib tashlash. Tarix saqlanadi."""
    n = miqdor_oqi(miqdor, "Sarf normasi", nol_mumkin=True)
    _qulf(cur)
    _tovar(cur, tovar_id)
    kalit = (int(tahlil_id), int(tovar_id))
    bor = _bitta(cur, "SELECT miqdor FROM omb_retsept WHERE tahlil_id=%s AND tovar_id=%s", kalit)
    eski = _d(bor["miqdor"]) if bor else None
    if eski == n or (eski is None and n == 0):
        return
    if n == 0:
        cur.execute("DELETE FROM omb_retsept WHERE tahlil_id=%s AND tovar_id=%s", kalit)
    elif bor:
        cur.execute("UPDATE omb_retsept SET miqdor=%s WHERE tahlil_id=%s AND tovar_id=%s", (n,) + kalit)
    else:
        cur.execute("INSERT INTO omb_retsept (tahlil_id, tovar_id, miqdor) VALUES (%s,%s,%s)", kalit + (n,))
    cur.execute("INSERT INTO omb_retsept_tarix (tahlil_id, tovar_id, eski, yangi, kim, sana) "
                "VALUES (%s,%s,%s,%s,%s,%s)", kalit + (eski, n or None, _matn(kim, 120), _hozir()))


def retseptlar(cur):
    """{tahlil_id: {tovar_id: miqdor}}"""
    out = {}
    for r in _q(cur, "SELECT tahlil_id, tovar_id, miqdor FROM omb_retsept ORDER BY tahlil_id, tovar_id"):
        out.setdefault(int(r["tahlil_id"]), {})[int(r["tovar_id"])] = _d(r["miqdor"])
    return out


def retsept_yangila(cur, eski, yangi, tahlil_id=None, tovar_id=None, kim=None):
    """Bitta tovarning tahlillari yoki bitta tahlilning tovarlari: {id: miqdor} ro'yxatini almashtiradi."""
    for i in sorted(set(eski) | set(yangi)):
        if eski.get(i) != yangi.get(i):
            retsept_qoy(cur, tahlil_id or i, tovar_id or i, yangi.get(i, 0), kim=kim)


def tahlil_sarfi(tahlillar, retseptlar, tovarlar):
    """Har tahlil: ketadigan tovarlar, nechta tahlilga yetishi, tannarxi (narxi noma'lum tovar bo'lsa None)."""
    tv = {int(t["id"]): t for t in tovarlar}
    out = []
    for a in tahlillar:
        r = [(tv[i], n) for i, n in retseptlar.get(a["id"], {}).items() if i in tv]
        yetadi = min(((int(max(NOL, t["qoldiq"]) / n), t["nomi"]) for t, n in r), default=(None, None))
        narx = [t["narx"] for t, _ in r]
        out.append(dict(a, sarf=r, yetadi=yetadi[0], cheklovchi=yetadi[1],
                        tannarx=sum((_d(t["narx"]) * n for t, n in r), NOL) if r and None not in narx else None))
    return out


# ─────────────────────────── buyurtma sarfi ───────────────────────────
# tahlil_id bo'sh bo'lgan qatorlar bor (sinxron nomni topolmaganda) — nomi bo'yicha aniqlanadi.
_KERAK_SQL = """
    SELECT x.order_id, x.tahlil_id, SUM(x.qty) AS soni
    FROM (SELECT oi.order_id AS order_id, oi.qty AS qty,
                 COALESCE(oi.tahlil_id, (SELECT MIN(t.id) FROM tahlillar t WHERE t.nomi = oi.nomi)) AS tahlil_id
          FROM order_items oi JOIN orders o ON o.id = oi.order_id
          WHERE o.status <> 'cancelled' AND o.sana_vaqt >= %s {shart}) x
    WHERE x.tahlil_id IS NOT NULL
    GROUP BY x.order_id, x.tahlil_id"""


def _kerak(cur, dan, order_id=None):
    shart, args = ("AND o.id = %s", (dan, order_id)) if order_id else ("", (dan,))
    return {(int(r["order_id"]), int(r["tahlil_id"])): int(r["soni"] or 0)
            for r in _q(cur, _KERAK_SQL.format(shart=shart), args)}


def _hisoblangan(cur, order_id=None, dan=None):
    shart, args = "", ()
    if order_id:
        shart, args = "WHERE order_id=%s", (order_id,)
    elif dan:
        shart, args = "WHERE sana >= %s", (dan,)
    return {(int(r["order_id"]), int(r["tahlil_id"])): int(r["soni"])
            for r in _q(cur, f"SELECT order_id, tahlil_id, soni FROM omb_buyurtma {shart}", args)}


def _qaytar(cur, order_id, tahlil_id, ulush, **h):
    """Shu buyurtma va tahlil uchun yechilganning `ulush` qismini AYNAN o'sha
    partiyalarga qaytaradi (oxirgi yechilgan partiyadan boshlab)."""
    tovar = {}
    for r in _q(cur, """SELECT tovar_id, partiya_id, birlik_narx, SUM(miqdor) AS q, MAX(id) AS oxirgi
                        FROM omb_harakat WHERE order_id=%s AND tahlil_id=%s
                        GROUP BY tovar_id, partiya_id, birlik_narx ORDER BY oxirgi DESC""",
                (order_id, tahlil_id)):
        if _d(r["q"]) < 0:
            tovar.setdefault(r["tovar_id"], []).append((r["partiya_id"], r["birlik_narx"], -_d(r["q"])))
    for tid, qatorlar in tovar.items():
        qol = _d(sum((q for _, _, q in qatorlar), NOL) * ulush)
        for pid, narx, q in qatorlar:
            if qol <= 0:
                break
            n = min(qol, q)
            _harakat(cur, tid, pid, "qaytarish", n, narx, order_id=order_id, tahlil_id=tahlil_id, **h)
            qol -= n


def _buyurtma(cur, order_id, dan, bugun=None):
    """Bitta buyurtmaning farqini yozadi. Qaytaradi: (o'zgargan tahlillar, partiyasiz yozuvlar)."""
    kerak, bor = _kerak(cur, dan, order_id), _hisoblangan(cur, order_id)
    # Buyurtma o'chirilgan bo'lsa bemor va filialni avvalgi chiqim yozuvidan olamiz.
    o = (_bitta(cur, "SELECT bemor_id, filial_id FROM orders WHERE id=%s", (order_id,))
         or _bitta(cur, "SELECT bemor_id, filial_id FROM omb_harakat WHERE order_id=%s LIMIT 1", (order_id,))
         or {})
    h = {"bemor_id": o.get("bemor_id"), "filial_id": o.get("filial_id")}
    n_ozgar = n_partiyasiz = 0
    for kalit in sorted(set(kerak) | set(bor)):
        yangi, eski, tahlil_id = kerak.get(kalit, 0), bor.get(kalit, 0), kalit[1]
        if yangi == eski:
            continue
        n_ozgar += 1
        if yangi > eski:
            for r in _q(cur, "SELECT tovar_id, miqdor FROM omb_retsept WHERE tahlil_id=%s ORDER BY tovar_id",
                        (tahlil_id,)):
                qoldi = _yech(cur, r["tovar_id"], _d(r["miqdor"]) * (yangi - eski), "bemor",
                              partiyasiz=True, bugun=bugun, order_id=order_id, tahlil_id=tahlil_id, **h)
                n_partiyasiz += qoldi > 0
        else:
            _qaytar(cur, order_id, tahlil_id, Decimal(eski - yangi) / Decimal(eski),
                    sabab="Buyurtma o'zgardi" if yangi else "Buyurtmadan olib tashlandi", **h)
        # soni=0 qator ham qoladi: tahlil qayta qo'shilsa yangidan yechiladi, tarix yo'qolmaydi.
        if kalit in bor:
            cur.execute("UPDATE omb_buyurtma SET soni=%s WHERE order_id=%s AND tahlil_id=%s", (yangi,) + kalit)
        else:
            cur.execute("INSERT INTO omb_buyurtma (order_id, tahlil_id, soni, sana) VALUES (%s,%s,%s,%s)",
                        kalit + (yangi, _hozir()))
    return n_ozgar, n_partiyasiz


def tenglashtir(conn, order_id=None, kun=45, bugun=None):
    """Buyurtmalar bilan ombor sarfini tenglashtiradi. Necha marta chaqirilsa ham natija bir xil.

    order_id=None — oxirgi `kun` kundagi hamma buyurtma (filialdan kelganlar ham).
    O'Z ULANISHI bilan chaqiring: har buyurtma alohida commit bo'ladi, bittasidagi
    xato qolganini to'xtatmaydi. Qaytaradi: {buyurtma, partiyasiz, xatolar}."""
    if getattr(conn, "in_transaction", False):
        raise RuntimeError("tenglashtir alohida ulanish talab qiladi (ochiq tranzaksiya bor)")
    tranzaksiya(conn)
    natija = {"buyurtma": 0, "partiyasiz": 0, "xatolar": []}
    cur = conn.cursor()
    try:
        bosh = boshlanish(cur)
        if not bosh:
            return natija
        if order_id:
            idlar = [int(order_id)]
        else:
            dan = max(bosh, _hozir() - datetime.timedelta(days=kun))
            kerak, bor = _kerak(cur, dan), _hisoblangan(cur, dan=dan)
            # `bor` da dan-chegaraga yaqin eski buyurtma ham bo'lishi mumkin — _buyurtma
            # uni to'liq (bosh dan) qayta tekshiradi, shuning uchun noto'g'ri qaytarilmaydi.
            idlar = sorted({k[0] for k in set(kerak) | set(bor) if kerak.get(k, 0) != bor.get(k, 0)})
        conn.rollback()  # o'qish tranzaksiyasini yopamiz: quyida qulf birinchi so'rov bo'lsin
        for oid in idlar:
            try:
                _qulf(cur)
                a, b = _buyurtma(cur, oid, bosh, bugun)
                conn.commit()
                natija["buyurtma"] += a > 0
                natija["partiyasiz"] += b
            except Exception as e:
                conn.rollback()
                natija["xatolar"].append((oid, str(e)))
    finally:
        cur.close()
    return natija


# ─────────────────────────── kalibrovka va QC jurnali ───────────────────────────
def jurnal_yoz(cur, tur, tahlil_id, sarf_soni, reagent_partiya_id=None, material_partiya_id=None,
               material_soni=None, analizator_id=None, daraja=None, natija=None, izoh=None,
               keyingi_sana=None, kim=None):
    """Kalibrovka yoki QC: jurnal yozuvi + reagent (sarf_soni) va kontrol/kalibrator chiqimi."""
    if tur not in ("kalibrovka", "qc"):
        raise ValueError(f"Jurnal turi noto'g'ri: {tur}")
    n = miqdor_oqi(sarf_soni, "Sarf soni")
    m = miqdor_oqi(material_soni, "Kontrol/kalibrator miqdori") if material_soni not in (None, "") else None
    if m and not material_partiya_id:
        raise ValueError("Kontrol yoki kalibrator partiyasini tanlang")
    _qulf(cur)
    cur.execute("""INSERT INTO omb_jurnal (tur, analizator_id, tahlil_id, daraja, reagent_partiya_id,
                       material_partiya_id, sarf_soni, natija, izoh, keyingi_sana, kim, sana)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (tur, analizator_id, int(tahlil_id), _matn(daraja, 32), reagent_partiya_id,
                 material_partiya_id, n, _matn(natija, 500), _matn(izoh, 255),
                 sana_oqi(keyingi_sana, "Keyingi sana"), _matn(kim, 120), _hozir()))
    jid = cur.lastrowid
    h = {"tahlil_id": int(tahlil_id), "jurnal_id": jid, "kim": kim}
    if reagent_partiya_id:
        _partiyadan(cur, reagent_partiya_id, n, tur, **h)
    if m:
        _partiyadan(cur, material_partiya_id, m, tur, **h)
    return jid

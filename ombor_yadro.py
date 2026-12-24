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

import datetime
from decimal import Decimal, InvalidOperation

TOVAR_TURLARI = ("reagent", "kontrol", "kalibrator", "test", "rasxodniy")
# Qo'lda yoziladigan chiqim turlari. «bemor» va «qaytarish» ni faqat tenglashtir yozadi.
CHIQIM_TURLARI = ("qc", "kalibrovka", "qayta", "brak", "muddat", "rasxod")
NOL = Decimal("0")
_ANIQLIK = Decimal("0.0001")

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
        elif k == "aktiv":
            v = 1 if v else 0
        else:
            raise ValueError(f"Noma'lum maydon: {k}")
        out[k] = v
    return out


def tovar_qosh(cur, nomi, turi, birlik="test", qadoqda=1, min_qoldiq=0,
               ishlab_chiqaruvchi=None, saqlash=None, ochilgach_kun=None,
               kunlik_sarf=None, kod=None):
    m = _tovar_maydon({"nomi": nomi, "turi": turi, "ishlab_chiqaruvchi": ishlab_chiqaruvchi,
                       "birlik": birlik, "qadoqda": qadoqda, "saqlash": saqlash,
                       "min_qoldiq": min_qoldiq, "ochilgach_kun": ochilgach_kun,
                       "kunlik_sarf": kunlik_sarf})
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


def _tovar(cur, tovar_id):
    t = _bitta(cur, "SELECT * FROM omb_tovar WHERE id=%s", (int(tovar_id),))
    if not t:
        raise ValueError("Tovar topilmadi")
    return t


def _kod_toza(kod):
    return "".join(str(kod or "").split())[:64]


def kod_bogla(cur, kod, tovar_id):
    """Zavod shtrix-kodini tovarga bog'laydi. Kod boshqa tovarniki bo'lsa — xato."""
    kod = _kod_toza(kod)
    if not kod:
        raise ValueError("Shtrix-kod bo'sh")
    _tovar(cur, tovar_id)
    bor = _bitta(cur, "SELECT k.tovar_id, t.nomi FROM omb_kod k JOIN omb_tovar t ON t.id=k.tovar_id "
                      "WHERE k.kod=%s", (kod,))
    if bor:
        if int(bor["tovar_id"]) == int(tovar_id):
            return
        raise ValueError(f"Bu shtrix-kod boshqa tovarniki: {bor['nomi']}")
    cur.execute("INSERT INTO omb_kod (kod, tovar_id) VALUES (%s,%s)", (kod, int(tovar_id)))


def kod_top(cur, kod):
    """Skaner qilingan kod → tovar lug'ati yoki None (birinchi marta kelgan tovar)."""
    return _bitta(cur, "SELECT t.* FROM omb_kod k JOIN omb_tovar t ON t.id=k.tovar_id WHERE k.kod=%s",
                  (_kod_toza(kod),))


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
                   p.ochilgan_sana, COALESCE(h.q, 0) AS qoldiq
            FROM omb_partiya p
            JOIN omb_tovar t ON t.id = p.tovar_id
            LEFT JOIN (SELECT partiya_id, SUM(miqdor) AS q FROM omb_harakat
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


def tovarlar(cur, bugun=None, yaqin_kun=30):
    """Ombor ro'yxati: har tovar — yaroqli qoldiq, muddati o'tgani, partiyasiz sarf, belgilar."""
    bugun = bugun or datetime.date.today()
    guruh = {}
    for p in partiyalar(cur, bugun=bugun):
        guruh.setdefault(int(p["tovar_id"]), []).append(p)
    partiyasiz = {int(r["tovar_id"]): -_d(r["q"]) for r in _q(
        cur, "SELECT tovar_id, SUM(miqdor) AS q FROM omb_harakat WHERE partiya_id IS NULL GROUP BY tovar_id")}
    out = []
    for t in _q(cur, "SELECT * FROM omb_tovar WHERE aktiv=1 ORDER BY nomi"):
        ps = guruh.get(int(t["id"]), [])
        yaroqli = [p for p in ps if not p["otgan"]]
        t["qoldiq"] = sum((p["qoldiq"] for p in yaroqli), NOL)
        t["otgan_qoldiq"] = sum((p["qoldiq"] for p in ps if p["otgan"]), NOL)
        t["partiyasiz"] = partiyasiz.get(int(t["id"]), NOL)
        t["qiymat"] = sum((p["qoldiq"] * _d(p["birlik_narx"]) for p in yaroqli), NOL)
        t["eng_yaqin"] = yaroqli[0]["yaroqli_gacha"] if yaroqli else None
        t["tugagan"] = t["qoldiq"] <= 0
        t["kam"] = not t["tugagan"] and t["qoldiq"] <= _d(t["min_qoldiq"])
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

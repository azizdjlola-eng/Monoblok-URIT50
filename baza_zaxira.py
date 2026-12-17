# -*- coding: utf-8 -*-
"""
Bazaning SHIFRLANGAN zaxirasi (.azbak) — eksport, import, haftalik avtomatik.

Nima uchun:
  • Kompyuter kuysa / almashtirilsa / yangilashda nimadir buzilsa — bemorlar
    bazasi yo'qolmasin.
  • Fayl ochiq papkada turadi (D:\\, Google Drive, OneDrive — admin tanlaydi),
    lekin SHIFRLANGAN: blanka, tahlillar katalogi, normalar va bemorlar
    begona qo'lga tushsa ham o'qib bo'lmaydi.

Kim ocha oladi (fayl ichidagi tasodifiy kalit IKKI qulf bilan yopilgan):
  1. «mashina» qulfi — zaxirani yaratgan kompyuterning litsenziya ID si
     (litsenziya.mashina_id). Boshqa kompyuter ocha olmaydi.
  2. «biz» qulfi — AzizMedLine ning X25519 kaliti. Ochiq qismi dasturda
     (litsenziya/zaxira_ochiq_kalit.py), MAXFIY qismi faqat uyda
     (litsenziya/_zaxira_maxfiy_kalit.pem). Yangi kompyuterga ko'chirish:
     `qayta_shifrla()` — biz faylni o'z kalitimiz bilan ochib, YANGI
     kompyuter ID siga qulflaymiz; ma'lumot bo'laklari o'zgarmaydi.

  ⚠️ Windows qayta o'rnatilsa MachineGuid → kompyuter ID o'zgaradi: o'sha
     kompyuter ham eski zaxirasini faqat bizning yordamimiz bilan ochadi.
  ⚠️ _zaxira_maxfiy_kalit.pem yo'qolsa — kuygan kompyuterlarning zaxirasini
     HECH KIM ocha olmaydi. U AzizMedLine_Litsenziya_ZAXIRA da turadi.

Fayl tuzilishi (.azbak):
    [0 .. 8192)  sarlavha: MAGIC + 4 bayt uzunlik + JSON + nol to'ldirish
                 (JSON ochiq: sana, kompyuter ID, jadvallar soni — kalitsiz
                  ham ro'yxatda ko'rsatish uchun; maxfiy narsa yo'q)
    [8192 .. )   bo'laklar: 4 bayt uzunlik + AES-256-GCM(gzip(SQL) bo'lagi)
                 AAD = MAGIC + fayl_id + tartib raqami + «oxirgimi» belgisi →
                 bo'laklarni almashtirib/kesib bo'lmaydi (kesilgan fayl
                 «buzilgan» deb aniqlanadi).
  Bo'lakli (oqimli) shifrlash — baza 1 GB bo'lsa ham xotira to'lmaydi.

Saqlash qoidasi (2026-12-17, egasi): shu kompyuterning faqat 2 ta KUNLIK zaxirasi
(bugungi va kechagi — kassa yopilganda yoki kun oxirida olingan) + 1 ta AVTO EHTIYOT
(shu ikki kun ichida boshqa sabab bilan olingani: muammo kuni ishga tushganda,
yangilashdan oldin, qo'lda) turadi, qolgani o'chadi — disk to'lmasin. Bittasi
buzilsa ham ikkinchisi soz. (2026-11-12 … 12-17: oxirgi 7 ta + 4 haftalik edi.)
Lekin yangi fayl to'liq tekshiruvdan (ochiladi, SHA-256 mos,
«-- Dump completed» bor) O'TMAGUNCHA eskisi o'chirilmaydi; jadvallar soni
keskin kamaygan («shubhali») zaxira esa eski yaxshi nusxani siqib chiqarmaydi.

KASSA YOPILGANDA (2026-12-17, egasi): ish kuni tugadi, kompyuter yoqiq — kun
zaxirasi shu paytda fonda olinadi (`kassa_yopildi`). Kassa boshqa kompyuterda
yopilsa — baza turgan kompyuterning Registratsiyasi har 10 daqiqada «bugun kassa
yopilganmi, kun zaxirasi bormi» ni tekshiradi. Kassa yopilmagan kun — sozlamadagi
soatdan keyin (standart 19:00). Dastur har kuni ochilib-yopilmagani uchun
ertalabki «1 kundan eski» qoidasi endi faqat ZAXIRA yo'l.

Kunlik avtomatik (2026-11-12 gacha haftalik edi): Registratsiya ochiq turganda
`avto_rejalashtir()` — faqat baza SHU kompyuterda bo'lsa (127.0.0.1), oxirgi
zaxira 1 kundan eski bo'lsa. Zaxira OGOH_KUN (3) kundan eski bo'lib, avtomatika
uni o'zi tuzata olmasa (o'chirilgan yoki xato bergan) — kuniga bir marta
ogohlantirish oynasi (`zaxira_ogohlantirish`) va Tizim nazoratida signal.
Avvalgi qoida: oxirgi zaxira 7 kundan eski bo'lsa,
fonda, past ustuvorlikda. Windows jadvali (schtasks) ishlatilmaydi — kompyuter
juma kuni o'chiq bo'lsa ham hafta o'tkazib yuborilmaydi.
"""

import os
import io
import sys
import json
import glob
import zlib
import time
import shutil
import socket
import filecmp
import hashlib
import logging
import datetime
import tempfile
import threading
import subprocess

MAGIC = b"AZBAK01\n"
SARLAVHA_JOY = 8192
BOLAK = 4 * 1024 * 1024
# Saqlash (2026-12-17, egasi): 2 kunlik + 1 avto ehtiyot; o'tish davrida kamida 2 ta.
KUNLIK_SABABLAR = ("kassa", "kun_oxiri", "kunlik")
KUNLIK_SAQLANADI = 2        # bugungi + kechagi (turli kunlar)
EHTIYOT_SAQLANADI = 1       # shu ikki kun ichidagi boshqa sababli eng yangisi
KAMIDA_SAQLANADI = 2        # shubhasiz zaxira hech qachon bundan kam qolmasin
KUN_ORALIGI = 1             # avto zaxira oralig'i (kun); 2026-11-12 gacha 7 edi
OGOH_KUN = 3                # shundan eski bo'lsa — ogohlantirish
KUN_OXIRI_STANDART = "19:00"   # kassa yopilmasa — shu soatdan keyin kun zaxirasi
XATO_KUTISH_SOAT = 1        # kun oxiri zaxirasi xato bersa — qayta urinishgacha
PREFIKS = "AzizMedLine_zaxira_"
KENGAYTMA = ".azbak"

# «mashina» qulfi uchun maxfiy qo'shimcha (pepper). Kompyuter ID si yolg'iz
# kalit bo'lmasin. O'ZGARTIRMANG — eski zaxiralar ochilmay qoladi.
_PEPPER = bytes.fromhex("84f44b2e38654a876aea94bec666976d48e79aec625787a7481373fcaf9e0719")

_CF = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_PAST_USTUVOR = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)

_jarayon_qulfi = threading.Lock()


class ZaxiraXato(Exception):
    pass


def _jurnal():
    return logging.getLogger("jurnal.zaxira")


# ═══════════════════════════ Sozlama / yo'llar ═══════════════════════════

def _umumiy_papka() -> str:
    pd = os.environ.get("ProgramData") or r"C:\ProgramData"
    return os.path.join(pd, "AzizMedLine")


def _sozlama_yoli() -> str:
    return os.path.join(_umumiy_papka(), "zaxira_sozlama.json")


def sozlama_oqi() -> dict:
    s = {"papka": "", "avto": True, "kun": KUN_ORALIGI,
         "kassada": True, "kun_oxiri": KUN_OXIRI_STANDART}
    try:
        with open(_sozlama_yoli(), "r", encoding="utf-8") as f:
            s.update(json.load(f))
    except Exception:
        pass
    # Eski o'rnatmalar faylida «kun»: 7 turibdi — u oynada tanlanmagan, standart
    # qiymat sozlama_saqla bilan birga yozilib qolgan. Qo'lda qo'yilmagan bo'lsa —
    # yangi standart (kunlik).
    if not s.get("kun_qolda"):
        s["kun"] = KUN_ORALIGI
    return s


def sozlama_saqla(**yangilar) -> dict:
    s = sozlama_oqi()
    s.update(yangilar)
    os.makedirs(_umumiy_papka(), exist_ok=True)
    vaqt = _sozlama_yoli() + ".tmp"
    with open(vaqt, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(vaqt, _sozlama_yoli())
    return s


def _tizim_diskimi(d: str) -> bool:
    sd = (os.environ.get("SystemDrive") or "C:").upper()
    return d.upper().startswith(sd)


def _qattiq_diskmi(ildiz: str) -> bool:
    try:
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(ildiz) == 3   # DRIVE_FIXED
    except Exception:
        return False


def standart_papka() -> str:
    """Tizimdan boshqa qattiq disk bo'lsa (D:, E:) — o'sha yerda: C: (Windows)
    buzilsa ham zaxira qoladi. Bo'lmasa ProgramData."""
    for harf in "DEFGH":
        ildiz = f"{harf}:\\"
        if os.path.exists(ildiz) and not _tizim_diskimi(ildiz) and _qattiq_diskmi(ildiz):
            return os.path.join(ildiz, "AzizMedLine_Zaxira")
    return os.path.join(_umumiy_papka(), "Zaxira")


def papka() -> str:
    return sozlama_oqi().get("papka") or standart_papka()


# ═════════════ Server nusxasi — Natija (ish o'rni) kompyuteri (2026-12-17, egasi) ═════════════
# Baza boshqa kompyuterda (server) bo'lsa ham, shu kompyuterda dastur (Natija /
# Registratsiya) ochiq tursa — server bazasining kun zaxirasini tarmoq orqali O'ZI
# oladi va O'Z diskiga yozadi (sozlama «masofaviy»). Tarmoq papkasiga yozish
# kerak emas: server o'chsa/buzilsa ham kechagi baza shu kompyuterda qoladi.
# Fayl ikki qulf bilan: shu kompyuter + SERVER kompyuteri (server ID si bazadagi
# lims_sozlamalar «zaxira_server» da — server o'zi yozib qo'yadi). Shuning uchun
# faylni serverga olib borib Baza ustasi bilan tiklash mumkin.

SERVER_KALIT = "zaxira_server"
_server_belgilandi = {"ok": False}


def _ulan(cfg: dict, timeout: int = 5):
    import mysql.connector
    return mysql.connector.connect(
        host=cfg.get("host", "127.0.0.1"), port=int(cfg.get("port") or 3306),
        user=cfg.get("user"), password=cfg.get("password", ""),
        database=cfg.get("database", "lab_tizim"), connection_timeout=timeout, use_pure=True)


def ish_papkasi(cfg: dict = None) -> str:
    """Zaxiralar papkasi: baza shu kompyuterda — asosiy papka; boshqa kompyuterda —
    asosiy papka ichida «Server_<IP>» (o'z bazasining zaxiralari bilan aralashmasin)."""
    cfg = _db_cfg(cfg)
    if _lokalmi(cfg):
        return papka()
    host = "".join(c if c.isalnum() or c in ".-_" else "_" for c in str(cfg.get("host", "")))
    return os.path.join(papka(), f"Server_{host or 'nomalum'}")


def server_belgila(cfg: dict = None) -> bool:
    """Baza SHU kompyuterda bo'lsa — uning ID sini bazaga yozadi: Natija kompyuterlari
    oladigan zaxira shu serverda ham ochilsin. Har dastur ochilishida bir marta."""
    cfg = _db_cfg(cfg)
    if not _lokalmi(cfg):
        return False
    try:
        conn = _ulan(cfg)
    except Exception:
        return False
    try:
        cur = conn.cursor()
        cur.execute("""CREATE TABLE IF NOT EXISTS lims_sozlamalar (
                        kalit VARCHAR(64) NOT NULL PRIMARY KEY,
                        qiymat LONGTEXT,
                        kompyuter VARCHAR(64),
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
                    ) DEFAULT CHARSET=utf8mb4""")
        qiymat = json.dumps({"mashina_id": _mashina_id(), "kompyuter": socket.gethostname()},
                            ensure_ascii=False)
        cur.execute("SELECT qiymat FROM lims_sozlamalar WHERE kalit=%s", (SERVER_KALIT,))
        r = cur.fetchone()
        if not r or r[0] != qiymat:
            cur.execute("INSERT INTO lims_sozlamalar (kalit, qiymat, kompyuter) VALUES (%s, %s, %s) "
                        "ON DUPLICATE KEY UPDATE qiymat=VALUES(qiymat), kompyuter=VALUES(kompyuter)",
                        (SERVER_KALIT, qiymat, socket.gethostname()[:64]))
            conn.commit()
        _server_belgilandi["ok"] = True
        return True
    except Exception as e:
        _jurnal().warning(f"Server belgisi yozilmadi: {e}")
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def server_malumot(cfg: dict = None):
    """Bazadagi server belgisi {"mashina_id", "kompyuter"} yoki None."""
    cfg = _db_cfg(cfg)
    try:
        conn = _ulan(cfg)
    except Exception:
        return None
    try:
        cur = conn.cursor()
        cur.execute("SELECT qiymat FROM lims_sozlamalar WHERE kalit=%s", (SERVER_KALIT,))
        r = cur.fetchone()
        d = json.loads(r[0]) if r and r[0] else None
        return d if isinstance(d, dict) and d.get("mashina_id") else None
    except Exception:
        return None
    finally:
        try:
            conn.close()
        except Exception:
            pass


def asbob(nom: str) -> str:
    """mysqldump.exe / mysql.exe yo'li (topilmasa "")."""
    exe = nom + ".exe"
    nomzodlar = []
    if getattr(sys, "frozen", False):
        d = os.path.dirname(sys.executable)
        nomzodlar += [os.path.join(d, "mysql", "bin", exe),
                      os.path.join(os.path.dirname(d), "mysql", "bin", exe)]
    here = os.path.dirname(os.path.abspath(__file__))
    nomzodlar += [os.path.join(here, "mysql", "bin", exe),
                  os.path.join(here, "build", "mysql_dist", "bin", exe)]
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    for v in ("8.0", "8.4", "9.0", "5.7"):
        nomzodlar.append(os.path.join(pf, "MySQL", f"MySQL Server {v}", "bin", exe))
    nomzodlar += [rf"C:\xampp\mysql\bin\{exe}"]
    for p in nomzodlar:
        if os.path.exists(p):
            return p
    try:
        r = subprocess.run(["where", exe], capture_output=True, text=True, creationflags=_CF)
        if r.returncode == 0:
            birinchi = r.stdout.strip().splitlines()[0].strip()
            if os.path.exists(birinchi):
                return birinchi
    except Exception:
        pass
    return ""


def _db_cfg(cfg=None) -> dict:
    if cfg:
        return cfg
    import baza_sozlama
    return baza_sozlama.oqi()


def _lokalmi(cfg) -> bool:
    return str(cfg.get("host", "")).strip().lower() in ("127.0.0.1", "localhost", "::1")


def _mysql_env(cfg) -> dict:
    env = os.environ.copy()
    env["MYSQL_PWD"] = str(cfg.get("password", ""))
    return env


def _ulanish_args(cfg) -> list:
    return [f"--host={cfg.get('host', '127.0.0.1')}",
            f"--port={int(cfg.get('port', 3306) or 3306)}",
            f"--user={cfg.get('user', 'root')}"]


def _mashina_id() -> str:
    from litsenziya.mashina_id import mashina_id
    return mashina_id().upper()


def _dastur_versiya() -> str:
    try:
        import xizmat_jurnali
        return xizmat_jurnali.versiya()
    except Exception:
        return "?"


# ═══════════════════════════════ Kriptografiya ═══════════════════════════════

def _hkdf(ikm: bytes, salt: bytes, info: bytes) -> bytes:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=salt, info=info).derive(ikm)


def _aes(kalit: bytes):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    return AESGCM(kalit)


def _qulf_mashina(dk: bytes, mid: str, fayl_id: bytes) -> dict:
    salt, nonce = os.urandom(16), os.urandom(12)
    kek = _hkdf(_PEPPER + mid.upper().encode(), salt, b"azbak-mashina-v1")
    ct = _aes(kek).encrypt(nonce, dk, b"mashina" + fayl_id)
    return {"salt": salt.hex(), "nonce": nonce.hex(), "ct": ct.hex()}


def _ochish_mashina(q: dict, mid: str, fayl_id: bytes) -> bytes:
    kek = _hkdf(_PEPPER + mid.upper().encode(), bytes.fromhex(q["salt"]), b"azbak-mashina-v1")
    return _aes(kek).decrypt(bytes.fromhex(q["nonce"]), bytes.fromhex(q["ct"]),
                             b"mashina" + fayl_id)


def _seyf_nusxasi():
    """klinika_seyf «biz» nusxasi (.azbak sarlavhasi uchun). Seyf yo'q — None."""
    try:
        import klinika_seyf
        return klinika_seyf.biz_nusxasi()
    except Exception:
        return None


def _sirlar_nusxasi():
    """klinika_sirlar «biz» nusxasi (.azbak sarlavhasi uchun). Yo'q — None."""
    try:
        import klinika_seyf
        return klinika_seyf.sirlar_biz_nusxasi()
    except Exception:
        return None


def _biz_ochiq_kalit() -> str:
    try:
        from litsenziya.zaxira_ochiq_kalit import OCHIQ_KALIT_HEX
        return OCHIQ_KALIT_HEX
    except Exception:
        return ""


def _qulf_biz(dk: bytes, ochiq_hex: str, fayl_id: bytes) -> dict:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import (
        X25519PrivateKey, X25519PublicKey)
    eph = X25519PrivateKey.generate()
    epk = eph.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw)
    umumiy = eph.exchange(X25519PublicKey.from_public_bytes(bytes.fromhex(ochiq_hex)))
    kek = _hkdf(umumiy, epk, b"azbak-biz-v1")
    nonce = os.urandom(12)
    ct = _aes(kek).encrypt(nonce, dk, b"biz" + fayl_id)
    return {"epk": epk.hex(), "nonce": nonce.hex(), "ct": ct.hex()}


def _ochish_biz(q: dict, maxfiy, fayl_id: bytes) -> bytes:
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PublicKey
    epk = bytes.fromhex(q["epk"])
    umumiy = maxfiy.exchange(X25519PublicKey.from_public_bytes(epk))
    kek = _hkdf(umumiy, epk, b"azbak-biz-v1")
    return _aes(kek).decrypt(bytes.fromhex(q["nonce"]), bytes.fromhex(q["ct"]),
                             b"biz" + fayl_id)


def _aad(fayl_id: bytes, i: int, oxirgi: bool, bolim: bytes = b"") -> bytes:
    """bolim: b"" — SQL (v1 bilan bir xil), b"S" — sozlamalar. Bo'limlar
    bo'laklarini bir-biriga almashtirib bo'lmaydi."""
    return MAGIC + fayl_id + bolim + i.to_bytes(4, "big") + (b"\x01" if oxirgi else b"\x00")


class _BolakYozuvchi:
    def __init__(self, f, dk: bytes, nonce_asos: bytes, fayl_id: bytes, bolim: bytes = b""):
        self.f, self.aes, self.nonce_asos, self.fayl_id = f, _aes(dk), nonce_asos, fayl_id
        self.bolim = bolim
        self.i = 0
        self.buf = bytearray()

    def yoz(self, data: bytes):
        self.buf += data
        while len(self.buf) >= BOLAK:
            self._bolak(bytes(self.buf[:BOLAK]), False)
            del self.buf[:BOLAK]

    def yop(self):
        self._bolak(bytes(self.buf), True)
        self.buf = bytearray()

    def _bolak(self, pt: bytes, oxirgi: bool):
        nonce = self.nonce_asos + self.i.to_bytes(4, "big")
        ct = self.aes.encrypt(nonce, pt, _aad(self.fayl_id, self.i, oxirgi, self.bolim))
        self.f.write(len(ct).to_bytes(4, "big"))
        self.f.write(ct)
        self.i += 1


def _bolaklar(yol: str, dk: bytes, sarlavha: dict, bolim: str = "sql"):
    """Shifrdan ochilgan (gzip) bo'laklar generatori. Buzilgan/kesilgan
    faylda ZaxiraXato.

    Bo'limlar: «sql» [SARLAVHA_JOY .. sql_oxiri), «sozlama» [sql_oxiri .. EOF).
    v1 fayllarda sql_oxiri yo'q — SQL fayl oxirigacha. Oxirgi bo'lak belgisi
    bo'lim chegarasidan aniqlanadi; chegara (sarlavhada) o'zgartirilsa AAD
    mos kelmaydi → «buzilgan»."""
    from cryptography.exceptions import InvalidTag
    fayl_id = bytes.fromhex(sarlavha["fayl_id"])
    hajm = os.path.getsize(yol)
    sql_oxiri = int(sarlavha.get("sql_oxiri") or hajm)
    if bolim == "sql":
        bosh, oxir, tag = SARLAVHA_JOY, sql_oxiri, b""
        nonce_asos = bytes.fromhex(sarlavha["nonce_asos"])
    else:
        sz = sarlavha.get("sozlama") or {}
        if not sz:
            return
        bosh, oxir, tag = sql_oxiri, hajm, b"S"
        nonce_asos = bytes.fromhex(sz["nonce_asos"])
    aes = _aes(dk)
    with open(yol, "rb") as f:
        f.seek(bosh)
        i = 0
        while True:
            u = f.read(4)
            if len(u) < 4 or f.tell() > oxir:
                raise ZaxiraXato("Fayl oxiri kesilgan (to'liq yozilmagan yoki buzilgan).")
            n = int.from_bytes(u, "big")
            ct = f.read(n)
            if len(ct) < n or f.tell() > oxir:
                raise ZaxiraXato("Fayl oxiri kesilgan (to'liq yozilmagan yoki buzilgan).")
            oxirgi = f.tell() == oxir
            try:
                pt = aes.decrypt(nonce_asos + i.to_bytes(4, "big"), ct,
                                 _aad(fayl_id, i, oxirgi, tag))
            except InvalidTag:
                raise ZaxiraXato(f"Fayl buzilgan ({bolim}: {i + 1}-bo'lak tekshiruvdan o'tmadi).")
            yield pt
            i += 1
            if oxirgi:
                return


def _sql_oqimi(yol: str, dk: bytes, sarlavha: dict, bolim: str = "sql"):
    """Ochiq (gzip ochilgan) bo'laklar generatori — SQL yoki sozlamalar."""
    d = zlib.decompressobj(31)
    for b in _bolaklar(yol, dk, sarlavha, bolim):
        chiq = d.decompress(b)
        if chiq:
            yield chiq
    qolgan = d.flush()
    if qolgan:
        yield qolgan
    if not d.eof:
        raise ZaxiraXato("Siqilgan ma'lumot to'liq emas (gzip oxiri yo'q).")


# ═══════════════════════════════ Sarlavha ═══════════════════════════════

def _sarlavha_bayt(s: dict) -> bytes:
    j = json.dumps(s, ensure_ascii=False, sort_keys=True).encode("utf-8")
    jami = len(MAGIC) + 4 + len(j)
    if jami > SARLAVHA_JOY:
        raise ZaxiraXato("Sarlavha juda katta.")
    return MAGIC + len(j).to_bytes(4, "big") + j + b"\0" * (SARLAVHA_JOY - jami)


def sarlavha_oqi(yol: str) -> dict:
    with open(yol, "rb") as f:
        bosh = f.read(SARLAVHA_JOY)
    if len(bosh) < SARLAVHA_JOY or not bosh.startswith(MAGIC):
        raise ZaxiraXato("Bu AzizMedLine zaxira fayli emas (.azbak).")
    n = int.from_bytes(bosh[len(MAGIC):len(MAGIC) + 4], "big")
    try:
        return json.loads(bosh[len(MAGIC) + 4:len(MAGIC) + 4 + n].decode("utf-8"))
    except Exception:
        raise ZaxiraXato("Zaxira sarlavhasi buzilgan.")


def _kalit_shu_kompyuter(sarlavha: dict, mid: str = None) -> bytes:
    """Ma'lumot kalitini SHU kompyuter ID si bilan ochadi."""
    from cryptography.exceptions import InvalidTag
    mid = (mid or _mashina_id()).upper()
    fayl_id = bytes.fromhex(sarlavha["fayl_id"])
    for q in sarlavha.get("qulf_qoshimcha") or []:
        if str(q.get("mid", "")).upper() == mid:
            try:
                return _ochish_mashina(q, mid, fayl_id)
            except InvalidTag:
                raise ZaxiraXato("Zaxira kaliti ochilmadi — fayl buzilgan.")
    try:
        return _ochish_mashina(sarlavha["qulf_mashina"], mid, fayl_id)
    except InvalidTag:
        if str(sarlavha.get("mashina_id", "")).upper() != mid:
            raise ZaxiraXato(
                "Bu zaxira BOSHQA kompyuterga tegishli.\n"
                f"Fayl kompyuteri: {sarlavha.get('mashina_id')}\n"
                f"Shu kompyuter:   {mid}\n\n"
                "Yangi kompyuterga ko'chirish uchun faylni AzizMedLine xizmatiga "
                "yuboring — u shu kompyuterga moslab qaytaradi.")
        raise ZaxiraXato("Zaxira kaliti ochilmadi — fayl buzilgan.")


# ═══════════════════════════════ Ro'yxat / holat ═══════════════════════════════

def royxat(p: str = None, mid: str = None) -> list:
    """Papkadagi .azbak fayllar (yangisi birinchi). Har biri: sarlavha +
    yol, nom, fayl_hajm, shu_kompyuter (yoki xato)."""
    p = p or papka()
    try:
        mid = (mid or _mashina_id()).upper()
    except Exception:
        mid = ""
    natija = []
    for yol in glob.glob(os.path.join(p, "*" + KENGAYTMA)):
        e = {"yol": yol, "nom": os.path.basename(yol)}
        try:
            e["fayl_hajm"] = os.path.getsize(yol)
            e.update(sarlavha_oqi(yol))
            e["shu_kompyuter"] = str(e.get("mashina_id", "")).upper() == mid
            # ochiladi: shu kompyuter yoki server nusxasida shu kompyuter qulfi bor.
            # Aylantirish faqat shu_kompyuter bo'yicha (boshqaning fayliga tegmaydi).
            e["ochiladi"] = e["shu_kompyuter"] or any(
                str(q.get("mid", "")).upper() == mid for q in e.get("qulf_qoshimcha") or [])
        except Exception as x:
            e["xato"] = str(x)
            e["yaratildi"] = datetime.datetime.fromtimestamp(
                os.path.getmtime(yol)).strftime("%Y-%m-%d %H:%M:%S")
            e["shu_kompyuter"] = False
            e["ochiladi"] = False
        natija.append(e)
    natija.sort(key=lambda e: e.get("yaratildi", ""), reverse=True)
    return natija


def _shu_kompyuter_zaxiralari(p: str, mid: str) -> list:
    return [e for e in royxat(p, mid) if e.get("shu_kompyuter") and "xato" not in e]


def oxirgi_zaxira(p: str = None, mid: str = None):
    """Shu kompyuterning oxirgi yaroqli (shubhasiz) zaxirasi yoki None."""
    for e in _shu_kompyuter_zaxiralari(p or papka(), mid or _mashina_id()):
        if not e.get("shubhali") and e.get("sabab") != "import_oldi":
            return e
    return None


def _kun_oldin(sana: str):
    try:
        t = datetime.datetime.strptime(sana[:19], "%Y-%m-%d %H:%M:%S")
        return (datetime.datetime.now() - t).total_seconds() / 86400
    except Exception:
        return None


def holat_qatori(cfg: dict = None) -> str:
    """holat.txt uchun bitta-ikki qator."""
    s = sozlama_oqi()
    p = ish_papkasi(cfg) if cfg is not None else papka()
    e = oxirgi_zaxira(p)
    qator = []
    if e is None:
        qator.append(f"❌ Zaxira: hali olinmagan (papka: {p})")
    else:
        kun = _kun_oldin(e.get("yaratildi", ""))
        chegara = int(s.get("kun", KUN_ORALIGI)) + 2
        belgi = "✅" if kun is not None and kun <= chegara else "❌"
        qancha = f"{kun:.0f} kun oldin" if kun is not None else "sana noma'lum"
        qator.append(f"{belgi} Zaxira: oxirgisi {e.get('yaratildi')} "
                     f"({qancha}), {e.get('jadvallar')} jadval, "
                     f"{e.get('fayl_hajm', 0) / 1024 / 1024:.1f} MB — {p}")
    if not s.get("avto", True):
        qator.append("   ⚠️ Kunlik avtomatik zaxira O'CHIRILGAN")
    else:
        if cfg is not None and not _lokalmi(cfg) and not s.get("masofaviy"):
            qator.append("   ⚠️ Server bazasining nusxasi bu kompyuterda OLINMAYDI")
        try:
            b = bugun_kun_zaxirasi(p)
        except Exception:
            b = None
        if b is not None:
            qator.append(f"   ✅ Bugungi kun zaxirasi: {str(b.get('yaratildi', ''))[11:16]} "
                         f"({'kassa yopilganda' if b.get('sabab') == 'kassa' else 'kun oxirida'})")
        else:
            soat = kun_oxiri_soati(s)
            qachon = ("kassa yopilganda" if s.get("kassada", True) else "")
            if soat:
                qachon += (" yoki " if qachon else "") + f"soat {soat[0]:02d}:{soat[1]:02d} dan keyin"
            qator.append(f"   ⏳ Bugungi kun zaxirasi hali yo'q — {qachon or 'sozlanmagan'}")
    try:
        qator += nusxa_holat_qatorlari(s)
    except Exception:
        pass
    if s.get("oxirgi_xato"):
        qator.append(f"   Oxirgi urinish xatosi ({s.get('oxirgi_urinish', '?')}): {s['oxirgi_xato']}")
    return "\n".join(qator)


# ═══════════════════════════════ Qulf (bitta jarayon) ═══════════════════════════════

class _FaylQulfi:
    """Bir kompyuterda ikki dastur (Registratsiya + Natija / ikki nusxa) bir
    vaqtda zaxira olmasin. 3 soatdan eski qulf — yiqilgan jarayon qoldig'i."""
    def __init__(self):
        self.yol = os.path.join(_umumiy_papka(), "zaxira.lock")
        self.fd = None

    def __enter__(self):
        os.makedirs(_umumiy_papka(), exist_ok=True)
        for _ in range(2):
            try:
                self.fd = os.open(self.yol, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self.fd, str(os.getpid()).encode())
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.yol) > 3 * 3600:
                        os.remove(self.yol)
                        continue
                except OSError:
                    pass
                raise ZaxiraXato("Boshqa zaxira jarayoni hozir ishlayapti — keyinroq urinib ko'ring.")
        raise ZaxiraXato("Zaxira qulfini olib bo'lmadi.")

    def __exit__(self, *a):
        try:
            os.close(self.fd)
        except Exception:
            pass
        try:
            os.remove(self.yol)
        except Exception:
            pass


# ═══════════════════ Sozlama fayllari (kompyuterdagi hamma narsa) ═══════════════════
# Kompyuter buzilganda yangisida bittalab sozlamaslik uchun: printer/BREND,
# Natija blankasi va analizatorlar, signallar, Vrach (config, logo, rasmlar),
# TV (rasm, video, chaqiruv TTS lari), sinxron/filial, marketing, SMS ...
#
# EXE rejimida ularning deyarli hammasi %ProgramData%\AzizMedLine da («PD/...»).
# Dastur papkalarida esa (Registratsiya\printer_config.ini kabi) faqat yuqori
# darajadagi kichik sozlama fayllari («APP/<Komponent>/<fayl>»). Tiklashda
# yangi kompyuterning O'Z papkalariga qo'yiladi (C:\ yoki D:\ — farqi yo'q).
#
# OLINMAYDI: kompyuterga xos yoki keraksiz narsalar — MySQL fayllari (baza
# SQL bo'limida), litsenziya (yangi kompyuter ID si), db_config (yangi MySQL
# paroli), jurnal/loglar, eski zaxiralar, sinxron navbati/kursori.
SOZLAMA_FAYL_CHEGARA = 500 * 1024 * 1024        # bundan katta bitta fayl o'tkaziladi
_CHIQAR_PAPKA = {"mysql_data", "jurnal", "logs", "backups_tv", "zaxira", "raw_logs",
                 "errors", "__pycache__", ".tmp", "sozlama_oldingi",
                 "out"}  # Registratsiya\out — eski yo'llanma/chek PDF'lari, tiklash shart emas
_CHIQAR_FAYL = {"litsenziya.azlic", ".vaqt_belgisi", "my.ini", "zaxira_sozlama.json",
                "zaxira.lock", "offline_queue.db", "last_sync.json",
                "natija_yurib_turibdi.txt", "mijoz_build.json", "versiya.txt",
                # Klinika seyfi — yangi kompyuterning O'Z MySQL paroli bilan
                # yaratiladi; eskisi tiklansa parol bilan seyf mos kelmay qoladi.
                # (Bizdagi nusxasi baribir sarlavhaning «seyf» qismida.)
                "klinika_seyf.json",
                # Qo'shimcha sirlar — DPAPI shu kompyuterga bog'langan; yangi
                # kompyuterda ochilmaydi. Bizdagi nusxasi sarlavhaning «sirlar» qismida.
                "klinika_sirlar.json"}
_CHIQAR_OXIRI = (".log", ".lock", ".tmp", ".pid", ".err", KENGAYTMA, ".azbak.tmp",
                 ".azbak_yangi")
_APP_KENGAYTMA = (".ini", ".json", ".txt", ".csv")


def _chiqarilsinmi(nom: str) -> bool:
    n = nom.lower()
    return n in _CHIQAR_FAYL or n.startswith("db_config") or n.endswith(_CHIQAR_OXIRI)


def _app_papka():
    """O'rnatma ildizi (…\\AzizMedLine). Dev rejimda None."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.dirname(sys.executable))
    return None


def sozlama_fayllari():
    """([(kalit, yol, hajm)], [o'tkazilganlar matni])."""
    fayllar, otkazildi = [], []

    def _qosh(kalit, yol):
        try:
            hajm = os.path.getsize(yol)
        except OSError:
            return
        if hajm > SOZLAMA_FAYL_CHEGARA:
            otkazildi.append(f"{kalit} ({hajm / 1024 / 1024:.0f} MB — juda katta)")
            return
        fayllar.append((kalit, yol, hajm))

    pd = _umumiy_papka()
    zp = os.path.normcase(os.path.abspath(papka()))
    for ildiz, papkalar, nomlar in os.walk(pd, onerror=lambda e: None):
        papkalar[:] = [d for d in papkalar
                       if d.lower() not in _CHIQAR_PAPKA
                       and os.path.normcase(os.path.abspath(os.path.join(ildiz, d))) != zp]
        for nom in nomlar:
            if not _chiqarilsinmi(nom):
                yol = os.path.join(ildiz, nom)
                _qosh("PD/" + os.path.relpath(yol, pd).replace("\\", "/"), yol)

    app = _app_papka()
    if app:
        try:
            komponentlar = sorted(os.listdir(app))
        except OSError:
            komponentlar = []
        for komp in komponentlar:
            kd = os.path.join(app, komp)
            if not os.path.isdir(kd) or komp.lower() in ("mysql", "_internal"):
                continue
            for nom in sorted(os.listdir(kd)):
                yol = os.path.join(kd, nom)
                if (os.path.isfile(yol) and nom.lower().endswith(_APP_KENGAYTMA)
                        and not _chiqarilsinmi(nom)):
                    _qosh(f"APP/{komp}/{nom}", yol)
    else:
        # Dev: Registratsiya ish papkasi = repo
        yol = os.path.join(os.path.dirname(os.path.abspath(__file__)), "printer_config.ini")
        if os.path.exists(yol):
            _qosh("APP/Registratsiya/printer_config.ini", yol)
    return fayllar, otkazildi


def _kalit_yoli(kalit: str):
    """Kalit → SHU kompyuterdagi yo'l (yaroqsiz/joyi yo'q bo'lsa None)."""
    qismlar = kalit.split("/")
    if (len(qismlar) < 2 or any(q in ("", ".", "..") or ":" in q or "\\" in q for q in qismlar)
            or _chiqarilsinmi(qismlar[-1])):
        return None
    if qismlar[0] == "PD":
        if any(q.lower() in _CHIQAR_PAPKA for q in qismlar[1:-1]):
            return None
        return os.path.join(_umumiy_papka(), *qismlar[1:])
    if qismlar[0] == "APP" and len(qismlar) == 3:
        app = _app_papka()
        if app:
            kd = os.path.join(app, qismlar[1])
            return os.path.join(kd, qismlar[2]) if os.path.isdir(kd) else None
        if qismlar[1] == "Registratsiya":
            return os.path.join(os.path.dirname(os.path.abspath(__file__)), qismlar[2])
    return None


def _sozlama_yoz(yozuvchi, fayllar, jarayon=None) -> dict:
    """Konteyner (gzip ichida): har fayl uchun b"F" + 4 bayt uzunlik + meta JSON
    + aniq `n` bayt; oxirida b"E". Oqim bilan — vaqtinchalik ochiq fayl yo'q."""
    siq = zlib.compressobj(3, zlib.DEFLATED, 31)
    sha = hashlib.sha256()
    xato, soni, jami = [], 0, 0

    def chiq(b):
        sha.update(b)
        c = siq.compress(b)
        if c:
            yozuvchi.yoz(c)

    for kalit, yol, _ in fayllar:
        try:
            f = open(yol, "rb")
        except OSError as e:
            xato.append(f"{kalit} (ochilmadi: {e.strerror or e})")
            continue
        with f:
            n = os.fstat(f.fileno()).st_size
            meta = json.dumps({"k": kalit, "n": n, "t": os.path.getmtime(yol)},
                              ensure_ascii=False).encode("utf-8")
            chiq(b"F" + len(meta).to_bytes(4, "big") + meta)
            qoldi = n
            while qoldi:
                b = f.read(min(qoldi, 1024 * 1024))
                if not b:          # o'qish paytida qisqargan — nol bilan to'ldiriladi
                    b = b"\0" * qoldi
                    xato.append(f"{kalit} (o'qish paytida o'zgardi)")
                chiq(b)
                qoldi -= len(b)
        soni += 1
        jami += n
        if jarayon and soni % 50 == 0:
            jarayon(f"Sozlamalar: {soni} fayl, {jami / 1024 / 1024:.0f} MB...")
    chiq(b"E")
    yozuvchi.yoz(siq.flush())
    return {"fayllar": soni, "hajm": jami, "sha256": sha.hexdigest(), "xato": xato}


class _OqimOquvchi:
    def __init__(self, gen):
        self.gen, self.buf = gen, bytearray()

    def oqi(self, n: int) -> bytes:
        while len(self.buf) < n:
            try:
                self.buf += next(self.gen)
            except StopIteration:
                raise ZaxiraXato("Sozlamalar bo'limi to'liq emas.")
        b = bytes(self.buf[:n])
        del self.buf[:n]
        return b


def sozlama_tikla(yol: str, sarlavha: dict = None, dk: bytes = None, jarayon=None) -> dict:
    """Zaxiradagi sozlama fayllarini SHU kompyuterning joylariga qaytaradi.
    Ustiga yoziladigan mavjud fayl avval %ProgramData%\\AzizMedLine\\
    sozlama_oldingi\\<vaqt>\\ ga ko'chiriladi (orqaga qaytarish mumkin).
    Qaytaradi: {"tiklandi", "otkazildi": [...], "oldingi": papka}"""
    s = sarlavha or sarlavha_oqi(yol)
    if not s.get("sozlama"):
        return {"tiklandi": 0, "otkazildi": [], "oldingi": ""}
    dk = dk or _kalit_shu_kompyuter(s)
    oldingi = os.path.join(_umumiy_papka(), "sozlama_oldingi",
                           datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
    oq = _OqimOquvchi(_sql_oqimi(yol, dk, s, "sozlama"))
    tiklandi, otkazildi, eskisi_bor = 0, [], False
    while True:
        tur = oq.oqi(1)
        if tur == b"E":
            break
        if tur != b"F":
            raise ZaxiraXato("Sozlamalar bo'limi buzilgan.")
        meta = json.loads(oq.oqi(int.from_bytes(oq.oqi(4), "big")).decode("utf-8"))
        kalit, n = meta["k"], int(meta["n"])
        maqsad = _kalit_yoli(kalit)
        tmp = maqsad + ".azbak_yangi" if maqsad else None
        out = None
        try:
            if maqsad:
                os.makedirs(os.path.dirname(maqsad), exist_ok=True)
                out = open(tmp, "wb")
        except OSError as e:
            otkazildi.append(f"{kalit} ({e.strerror or e})")
            out = None
        qoldi = n
        while qoldi:
            b = oq.oqi(min(qoldi, 1024 * 1024))
            if out:
                out.write(b)
            qoldi -= len(b)
        if not maqsad:
            otkazildi.append(f"{kalit} (bu kompyuterda joyi yo'q)")
            continue
        if not out:
            continue
        out.close()
        try:
            if os.path.exists(maqsad):
                if os.path.getsize(maqsad) == n and filecmp.cmp(maqsad, tmp, shallow=False):
                    os.remove(tmp)
                    continue
                zaxira_yol = os.path.join(oldingi, *kalit.split("/"))
                os.makedirs(os.path.dirname(zaxira_yol), exist_ok=True)
                shutil.copy2(maqsad, zaxira_yol)
                eskisi_bor = True
            os.replace(tmp, maqsad)
            try:
                os.utime(maqsad, (time.time(), float(meta.get("t") or time.time())))
            except OSError:
                pass
            tiklandi += 1
        except OSError as e:
            otkazildi.append(f"{kalit} ({e.strerror or e})")
            try:
                os.remove(tmp)
            except OSError:
                pass
        if jarayon and tiklandi % 50 == 0 and tiklandi:
            jarayon(f"Sozlamalar tiklanmoqda: {tiklandi} fayl...")
    _jurnal().warning(f"Sozlamalar tiklandi: {tiklandi} fayl, o'tkazildi {len(otkazildi)}")
    return {"tiklandi": tiklandi, "otkazildi": otkazildi, "oldingi": oldingi if eskisi_bor else ""}


# ═══════════════════════════════ Eksport ═══════════════════════════════

def _dump_args(dump_exe, cfg, ustun_stat_ochir=False) -> list:
    a = [dump_exe] + _ulanish_args(cfg) + [
        "--single-transaction", "--routines", "--triggers", "--add-drop-table",
        "--default-character-set=utf8mb4", "--set-charset", "--hex-blob",
        "--no-tablespaces", "--max-allowed-packet=512M"]
    if ustun_stat_ochir:
        a.append("--column-statistics=0")
    a.append(cfg.get("database", "lab_tizim"))
    return a


def _haqiqiy_xatolar(stderr: str) -> list:
    return [q for q in stderr.splitlines()
            if q.strip() and "warning" not in q.lower()]


def _dump_shifrla(cfg, tmp_yol, mid, dk, fayl_id, nonce_asos, jarayon,
                  ustun_stat_ochir=False) -> dict:
    """mysqldump → gzip → AES-GCM bo'laklar → tmp_yol (sarlavha joyi bo'sh).
    Statistikani qaytaradi."""
    dump_exe = asbob("mysqldump")
    if not dump_exe:
        raise ZaxiraXato("mysqldump.exe topilmadi (MySQL papkasi yo'q).")
    err_f = tempfile.TemporaryFile()
    p = subprocess.Popen(_dump_args(dump_exe, cfg, ustun_stat_ochir),
                         stdout=subprocess.PIPE, stderr=err_f, env=_mysql_env(cfg),
                         creationflags=_CF | _PAST_USTUVOR)
    sha = hashlib.sha256()
    sql_hajm = 0
    jadvallar = 0
    namuna = b"\nCREATE TABLE `"
    dum = b""
    oxiri = b""
    keyingi_xabar = 0
    siq = zlib.compressobj(6, zlib.DEFLATED, 31)
    try:
        with open(tmp_yol, "wb") as f:
            f.write(b"\0" * SARLAVHA_JOY)
            yoz = _BolakYozuvchi(f, dk, nonce_asos, fayl_id)
            while True:
                b = p.stdout.read(1024 * 1024)
                if not b:
                    break
                sha.update(b)
                sql_hajm += len(b)
                oyna = dum + b
                jadvallar += oyna.count(namuna)
                dum = oyna[-(len(namuna) - 1):]
                oxiri = (oxiri + b)[-400:]
                yoz.yoz(siq.compress(b))
                if jarayon and sql_hajm >= keyingi_xabar:
                    jarayon(f"Eksport: {sql_hajm / 1024 / 1024:.0f} MB, {jadvallar} jadval...")
                    keyingi_xabar = sql_hajm + 10 * 1024 * 1024
            yoz.yoz(siq.flush())
            yoz.yop()
        p.wait()
    except Exception:
        try:
            p.kill()
        except Exception:
            pass
        raise
    finally:
        try:
            p.stdout.close()
        except Exception:
            pass
    err_f.seek(0)
    stderr = err_f.read().decode("utf-8", errors="replace")
    err_f.close()
    return {"rc": p.returncode, "stderr": stderr, "sha": sha.hexdigest(),
            "sql_hajm": sql_hajm, "jadvallar": jadvallar,
            "toliq": b"-- Dump completed" in oxiri}


def eksport(p: str = None, sabab: str = "qo'lda", cfg: dict = None, jarayon=None) -> dict:
    """Bazani shifrlangan .azbak ga eksport qiladi, tekshiradi, eskilarini
    aylantiradi. Ishchi oqimdan chaqirish mumkin (tkinter ga tegmaydi;
    `jarayon(matn)` — chaqiruvchi o'zi UI ga uzatadi).

    Qaytaradi: {"ok", "xabar", "fayl", "jadvallar", "hajm", "shubhali", "ochirildi"}"""
    if not _jarayon_qulfi.acquire(blocking=False):
        return {"ok": False, "xabar": "Zaxira jarayoni allaqachon ishlayapti."}
    try:
        with _FaylQulfi():
            r = _eksport(p, sabab, cfg, jarayon)
            # Qo'shimcha joylarga — faqat asosiy papkaga olingan zaxira (sinov/qo'lda
            # boshqa papkaga olingani tarqatilmaydi). Xatosi zaxirani buzmaydi.
            if (r.get("ok") and (p is None or _norm(p) == _norm(papka())) and nusxa_joylari()
                    and _lokalmi(_db_cfg(cfg))):
                if jarayon:
                    jarayon("Qo'shimcha joylarga nusxalanmoqda...")
                try:
                    n = nusxalarni_yangila(majburiy=True)
                    r["nusxa"] = n
                    for joy, h in n.items():
                        r["xabar"] += (f"\n✅ Nusxa: {joy}" if h.get("ok")
                                       else f"\n❌ Nusxa yozilmadi: {joy} — {h.get('xato', '')[:150]}"
                                       "\n   (kompyuter yoqilganda keyinroq avtomatik yoziladi)")
                except Exception as x:
                    _jurnal().warning(f"Qo'shimcha nusxa xatosi: {x}")
            return r
    except ZaxiraXato as e:
        _jurnal().error(f"Zaxira eksport xatosi: {e}")
        _urinish_yoz(str(e))
        return {"ok": False, "xabar": str(e)}
    except Exception as e:
        _jurnal().exception("Zaxira eksport — kutilmagan xato")
        _urinish_yoz(f"{type(e).__name__}: {e}")
        return {"ok": False, "xabar": f"Kutilmagan xato: {e}"}
    finally:
        _jarayon_qulfi.release()


def _urinish_yoz(xato: str):
    try:
        sozlama_saqla(oxirgi_urinish=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                      oxirgi_xato=xato)
    except Exception:
        pass


def _eksport(p, sabab, cfg, jarayon) -> dict:
    cfg = _db_cfg(cfg)
    p = p or ish_papkasi(cfg)
    os.makedirs(p, exist_ok=True)
    mid = _mashina_id()
    ochiq = _biz_ochiq_kalit()
    lokal = _lokalmi(cfg)
    server = None if lokal else server_malumot(cfg)
    if not ochiq:
        _jurnal().warning("Zaxira: biz kaliti (zaxira_ochiq_kalit.py) yo'q — fayl faqat shu kompyuterda ochiladi")

    hozir = datetime.datetime.now()
    nom = f"{PREFIKS}{hozir:%Y-%m-%d_%H-%M-%S}"
    if sabab == "import_oldi":
        nom += "_import_oldi"
    elif sabab == "yangilash":
        nom += "_yangilash_oldi"
    elif sabab in ("kassa", "kun_oxiri"):
        nom += "_" + sabab
    yakuniy = os.path.join(p, nom + KENGAYTMA)
    tmp = yakuniy + ".tmp"

    fayl_id, dk, nonce_asos = os.urandom(16), os.urandom(32), os.urandom(8)
    if jarayon:
        jarayon("Eksport boshlandi...")
    t0 = time.time()
    try:
        st = _dump_shifrla(cfg, tmp, mid, dk, fayl_id, nonce_asos, jarayon)
        if st["rc"] != 0 and "column_statistics" in st["stderr"].lower():
            st = _dump_shifrla(cfg, tmp, mid, dk, fayl_id, nonce_asos, jarayon, True)
        xatolar = _haqiqiy_xatolar(st["stderr"])
        if st["rc"] != 0:
            raise ZaxiraXato("mysqldump xatosi:\n" + "\n".join(xatolar[-5:] or [f"kod {st['rc']}"]))
        if not st["toliq"]:
            raise ZaxiraXato("Eksport oxirigacha yetmadi («Dump completed» yo'q).")
        if st["jadvallar"] == 0:
            raise ZaxiraXato("Bazada birorta ham jadval yo'q — zaxira olinmadi.")

        oldingi = oxirgi_zaxira(p, mid)
        shubhali = False
        if oldingi and sabab != "import_oldi":
            if (st["jadvallar"] < int(oldingi.get("jadvallar") or 0) * 0.8
                    or st["sql_hajm"] < int(oldingi.get("sql_hajm") or 0) * 0.5):
                shubhali = True

        # Sozlamalar bo'limi — SQL bo'laklaridan keyin, o'z nonce/AAD i bilan
        sql_oxiri = os.path.getsize(tmp)
        if jarayon:
            jarayon("Sozlamalar (printer, blanka, analizator, TV, Vrach...) yig'ilmoqda...")
        s_fayllar, s_otkazildi = sozlama_fayllari()
        nonce_s = os.urandom(8)
        with open(tmp, "ab") as f:
            yoz = _BolakYozuvchi(f, dk, nonce_s, fayl_id, b"S")
            ss = _sozlama_yoz(yoz, s_fayllar, jarayon)
            yoz.yop()
        sozlama_meta = {"nonce_asos": nonce_s.hex(), "fayllar": ss["fayllar"],
                        "hajm": ss["hajm"], "sha256": ss["sha256"],
                        "otkazildi": (s_otkazildi + ss["xato"])[:40]}

        sarlavha = {
            "v": 2,
            "sql_oxiri": sql_oxiri,
            "sozlama": sozlama_meta,
            "fayl_id": fayl_id.hex(),
            "nonce_asos": nonce_asos.hex(),
            "yaratildi": hozir.strftime("%Y-%m-%d %H:%M:%S"),
            "kompyuter": socket.gethostname(),
            "mashina_id": mid,
            "baza": cfg.get("database", "lab_tizim"),
            "dastur_versiya": _dastur_versiya(),
            "sabab": sabab,
            "jadvallar": st["jadvallar"],
            "sql_hajm": st["sql_hajm"],
            "sql_sha256": st["sha"],
            "shubhali": shubhali,
            "qulf_mashina": _qulf_mashina(dk, mid, fayl_id),
            "qulf_biz": _qulf_biz(dk, ochiq, fayl_id) if ochiq else None,
            # Server nusxasi: baza boshqa kompyuterda — fayl serverda ham ochilsin
            "masofaviy": not lokal,
            "server": (dict(server or {}, host=str(cfg.get("host", ""))) if not lokal else None),
            "qulf_qoshimcha": ([dict(_qulf_mashina(dk, server["mashina_id"], fayl_id),
                                     mid=str(server["mashina_id"]).upper())]
                               if server and str(server["mashina_id"]).upper() != mid else []),
            # Klinika parollarining bizdagi nusxasi (faqat uydagi kalit ochadi).
            # Kompyuter kuysa — zaxira fayli bilan birga parol ham qaytadi.
            "seyf": _seyf_nusxasi(),
            # Qo'shimcha sirlar (sinxron kaliti, sozlama master paroli).
            "sirlar": _sirlar_nusxasi(),
        }
        with open(tmp, "r+b") as f:
            f.write(_sarlavha_bayt(sarlavha))
            f.flush()
            os.fsync(f.fileno())

        if jarayon:
            jarayon("Tekshirilmoqda (fayl ochiladimi, to'liqmi)...")
        tekshir(tmp, mid)
        os.replace(tmp, yakuniy)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except Exception:
                pass

    ochirildi = aylantir(p, mid)
    hajm = os.path.getsize(yakuniy)
    if lokal:
        server_belgila(cfg)
    sozlama_saqla(oxirgi_urinish=hozir.strftime("%Y-%m-%d %H:%M:%S"), oxirgi_xato="")
    xabar = (f"Zaxira tayyor: {os.path.basename(yakuniy)}\n"
             f"{st['jadvallar']} jadval, {hajm / 1024 / 1024:.1f} MB "
             f"(baza {st['sql_hajm'] / 1024 / 1024:.0f} MB), {time.time() - t0:.0f} soniya\n"
             f"Sozlamalar: {ss['fayllar']} fayl ({ss['hajm'] / 1024 / 1024:.1f} MB)")
    if sozlama_meta["otkazildi"]:
        xabar += f", o'tkazildi: {len(sozlama_meta['otkazildi'])}"
    if not lokal:
        xabar += (f"\nServer bazasi ({cfg.get('host')}) nusxasi — "
                  + (f"serverda ham ochiladi ({server.get('kompyuter', '')})" if server else
                     "⚠ server ID si bazada yo'q: fayl faqat shu kompyuterda ochiladi "
                     "(serverda Registratsiyani bir marta oching)"))
    if shubhali:
        xabar += ("\n\n⚠️ SHUBHALI: jadvallar soni yoki hajm oldingi zaxiradan keskin kam. "
                  "Eski zaxiralar O'CHIRILMADI.")
    _jurnal().log(logging.WARNING if shubhali else logging.INFO,
                  f"Zaxira ({sabab}): {os.path.basename(yakuniy)}, {st['jadvallar']} jadval, "
                  f"{hajm / 1024 / 1024:.1f} MB" + (" — SHUBHALI" if shubhali else ""))
    return {"ok": True, "xabar": xabar, "fayl": yakuniy, "jadvallar": st["jadvallar"],
            "hajm": hajm, "shubhali": shubhali, "ochirildi": ochirildi}


# ═════════════════ Qo'shimcha nusxa joylari (2026-12-17, egasi) ═════════════════
# Asosiy papkadan tashqari 1–3 ta joy: Google Drive / OneDrive papkasi yoki
# tarmoqdagi boshqa kompyuter (\\KOMPYUTER\papka). Kompyuter butunlay buzilsa
# ham zaxira boshqa joyda qoladi. Har zaxiradan keyin shu kompyuterning SAQLANADIGAN
# zaxiralari har joyga ko'chiriladi (bayt-bayt SHA-256 bilan solishtiriladi) va
# o'sha joyda ham bir xil qoida bilan aylantiriladi. Joy ulanmasa (kompyuter
# o'chiq) — asosiy zaxira xato hisoblanmaydi, 10 daqiqalik tekshiruv keyin yetkazadi.

NUSXA_JOYI_KOP = 3
NUSXA_QAYTA_DAQ = 30        # ulanmagan joyga qayta urinish oralig'i


def _norm(p: str) -> str:
    return os.path.normcase(os.path.normpath(str(p or "").strip())) if p else ""


def nusxa_joylari(s: dict = None) -> list:
    """Sozlamadagi qo'shimcha joylar (asosiy papka va takrorlar chiqarilgan)."""
    s = s if s is not None else sozlama_oqi()
    asosiy = _norm(s.get("papka") or standart_papka())
    natija, korilgan = [], {asosiy}
    for j in s.get("nusxa_joylari") or []:
        j = str(j or "").strip()
        if j and _norm(j) not in korilgan:
            korilgan.add(_norm(j))
            natija.append(os.path.normpath(j))
    return natija[:NUSXA_JOYI_KOP]


def _sha_fayl(yol: str) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for b in iter(lambda: f.read(4 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def _bir_joyga(joy: str, fayllar: list, mid: str) -> dict:
    """fayllar (shu kompyuterning saqlanadigan zaxiralari) → joy. {ok, yangi, xato}."""
    os.makedirs(joy, exist_ok=True)
    yangi = 0
    for e in fayllar:
        maqsad = os.path.join(joy, e["nom"])
        if os.path.exists(maqsad) and os.path.getsize(maqsad) == os.path.getsize(e["yol"]):
            continue
        tmp = maqsad + ".tmp"
        try:
            shutil.copyfile(e["yol"], tmp)
            if _sha_fayl(tmp) != _sha_fayl(e["yol"]):
                raise ZaxiraXato("nusxa asl fayl bilan mos emas (tarmoq/disk xatosi)")
            os.replace(tmp, maqsad)
            yangi += 1
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
    aylantir(joy, mid)
    return {"ok": True, "yangi": yangi, "xato": ""}


def nusxalarni_yangila(p: str = None, mid: str = None, joylar: list = None,
                       majburiy: bool = False) -> dict:
    """Shu kompyuter zaxiralarini qo'shimcha joylarga yetkazadi. {joy: natija}.
    Natija sozlamaga yoziladi (`nusxa_holati`) — Zaxira oynasi va holat qatori uchun."""
    s = sozlama_oqi()
    p = p or papka()
    mid = mid or _mashina_id()
    joylar = joylar if joylar is not None else nusxa_joylari(s)
    if not joylar:
        return {}
    mahalliy = [e for e in _shu_kompyuter_zaxiralari(p, mid) if e.get("sabab") != "import_oldi"]
    fayllar = saqlanadiganlar(mahalliy)
    holat = dict(s.get("nusxa_holati") or {})
    hozir = datetime.datetime.now()
    natija = {}
    for joy in joylar:
        oldin = holat.get(joy) or {}
        if not majburiy and not oldin.get("ok") and oldin.get("vaqt"):
            kun = _kun_oldin(oldin["vaqt"])
            if kun is not None and kun * 1440 < NUSXA_QAYTA_DAQ:
                natija[joy] = dict(oldin, otkazildi=True)
                continue
        try:
            r = _bir_joyga(joy, fayllar, mid)
        except Exception as x:
            r = {"ok": False, "yangi": 0, "xato": f"{type(x).__name__}: {x}"[:300]}
            _jurnal().warning(f"Zaxira nusxasi {joy} ga yozilmadi: {r['xato']}")
        r["vaqt"] = hozir.strftime("%Y-%m-%d %H:%M:%S")
        if r["ok"]:
            r["oxirgi"] = fayllar[0]["nom"] if fayllar else ""
            r["oxirgi_ok"] = r["vaqt"]
        else:
            r["oxirgi"] = oldin.get("oxirgi", "")
            r["oxirgi_ok"] = oldin.get("oxirgi_ok", "")
        holat[joy] = r
        natija[joy] = r
    try:
        sozlama_saqla(nusxa_holati={j: holat[j] for j in joylar if j in holat})
    except Exception:
        pass
    return natija


def nusxa_kerakmi(p: str = None, mid: str = None) -> bool:
    """Biror qo'shimcha joyda shu kompyuterning ENG YANGI zaxirasi yo'qmi
    (o'sha paytda kompyuter o'chiq bo'lgan) — 10 daqiqalik tekshiruv uchun.
    Yaqinda ulanmagan joy (NUSXA_QAYTA_DAQ) tekshirilmaydi (tarmoq kutishi uzun)."""
    s = sozlama_oqi()
    joylar = nusxa_joylari(s)
    if not joylar:
        return False
    mahalliy = [x for x in _shu_kompyuter_zaxiralari(p or papka(), mid or _mashina_id())
                if x.get("sabab") != "import_oldi"]
    if not mahalliy:
        return False
    e = mahalliy[0]
    holat = s.get("nusxa_holati") or {}
    for joy in joylar:
        h = holat.get(joy) or {}
        if h.get("ok") and h.get("oxirgi") == e["nom"]:
            continue
        if not h.get("ok") and h.get("vaqt"):
            kun = _kun_oldin(h["vaqt"])
            if kun is not None and kun * 1440 < NUSXA_QAYTA_DAQ:
                continue
        return True
    return False


def nusxa_holat_qatorlari(s: dict = None) -> list:
    s = s if s is not None else sozlama_oqi()
    holat = s.get("nusxa_holati") or {}
    qator = []
    for joy in nusxa_joylari(s):
        h = holat.get(joy) or {}
        if not h:
            qator.append(f"   ⏳ Nusxa: {joy} — hali yozilmagan")
        elif h.get("ok"):
            qator.append(f"   ✅ Nusxa: {joy} — {str(h.get('vaqt', ''))[5:16]}")
        else:
            oxirgi = f", oxirgi muvaffaqiyat {str(h.get('oxirgi_ok'))[5:16]}" if h.get("oxirgi_ok") else ""
            qator.append(f"   ❌ Nusxa: {joy} — yozilmadi ({str(h.get('vaqt', ''))[5:16]}{oxirgi}): "
                         f"{str(h.get('xato', ''))[:120]}")
    return qator


def saqlanadiganlar(oddiy: list) -> list:
    """Qaysi zaxiralar QOLADI (yangisi birinchi tartibdagi ro'yxatdan).
      1) eng yangisi har doim (endigina olingan — shubhali bo'lsa ham ko'rinsin);
      2) KUNLIK: oxirgi KUNLIK_SAQLANADI ta TURLI kunning eng yangi kunlik
         (kassa / kun_oxiri / kunlik) shubhasiz zaxirasi — bugun va kecha;
      3) EHTIYOT: shu kunlar oralig'ida olingan boshqa sababli (muammo kuni,
         yangilashdan oldin, qo'lda) eng yangi EHTIYOT_SAQLANADI tasi;
      4) shubhasizlar KAMIDA_SAQLANADI tadan kam bo'lmasin (eski 7+4 dan
         o'tishda hammasi birdan o'chib ketmasin)."""
    qoladi = []

    def qosh(e):
        if all(e is not x for x in qoladi):
            qoladi.append(e)

    if oddiy:
        qosh(oddiy[0])
    kunlar = []
    for e in oddiy:
        if e.get("shubhali") or e.get("sabab") not in KUNLIK_SABABLAR:
            continue
        kun = str(e.get("yaratildi", ""))[:10]
        if kun in kunlar:
            continue
        if len(kunlar) >= KUNLIK_SAQLANADI:
            break
        kunlar.append(kun)
        qosh(e)
    chegara = min(kunlar) if len(kunlar) >= KUNLIK_SAQLANADI else ""
    n = 0
    for e in oddiy:
        if n >= EHTIYOT_SAQLANADI:
            break
        if (e.get("shubhali") or e.get("sabab") in KUNLIK_SABABLAR
                or any(e is x for x in qoladi)):
            continue
        if str(e.get("yaratildi", ""))[:10] < chegara:
            break                       # ikki kunlikdan eski — ehtiyot kerak emas
        qosh(e)
        n += 1
    for e in oddiy:
        if sum(1 for x in qoladi if not x.get("shubhali")) >= KAMIDA_SAQLANADI:
            break
        if not e.get("shubhali"):
            qosh(e)
    return qoladi


def aylantir(p: str, mid: str) -> list:
    """Shu kompyuterning zaxiralaridan `saqlanadiganlar` dan boshqasini o'chiradi.
    • Boshqa kompyuterning fayllariga tegilmaydi (umumiy bulut papkasi).
    • Oxirgi shubhasiz zaxira har doim qoladi (shubhali yangi nusxa uni
      siqib chiqarmaydi).
    • «import_oldi» nusxalari alohida: eng yangisi 1 ta qoladi."""
    ochirildi = []
    hammasi = _shu_kompyuter_zaxiralari(p, mid)
    oddiy = [e for e in hammasi if e.get("sabab") != "import_oldi"]
    import_oldi = [e for e in hammasi if e.get("sabab") == "import_oldi"]

    qoladi = saqlanadiganlar(oddiy)
    if not any(not e.get("shubhali") for e in qoladi):
        yaxshi = next((e for e in oddiy if not e.get("shubhali")), None)
        if yaxshi:
            qoladi.append(yaxshi)
    qoladi_yollar = {e["yol"] for e in qoladi} | {e["yol"] for e in import_oldi[:1]}
    for e in hammasi:
        if e["yol"] not in qoladi_yollar:
            try:
                os.remove(e["yol"])
                ochirildi.append(e["nom"])
            except Exception as x:
                _jurnal().warning(f"Eski zaxira o'chirilmadi {e['nom']}: {x}")
    return ochirildi


# ═══════════════════════════════ Tekshiruv / import ═══════════════════════════════

def tekshir(yol: str, mid: str = None) -> dict:
    """Faylni TO'LIQ ochib tekshiradi: kalit, har bo'lak, gzip, SHA-256.
    Muvaffaqiyatda sarlavhani qaytaradi, aks holda ZaxiraXato."""
    s = sarlavha_oqi(yol)
    dk = _kalit_shu_kompyuter(s, mid)
    sha = hashlib.sha256()
    n = 0
    for b in _sql_oqimi(yol, dk, s):
        sha.update(b)
        n += len(b)
    if sha.hexdigest() != s.get("sql_sha256") or n != int(s.get("sql_hajm", -1)):
        raise ZaxiraXato("Fayl ichidagi ma'lumot nazorat summasiga mos emas — buzilgan.")
    if s.get("sozlama"):
        sha = hashlib.sha256()
        for b in _sql_oqimi(yol, dk, s, "sozlama"):
            sha.update(b)
        if sha.hexdigest() != s["sozlama"].get("sha256"):
            raise ZaxiraXato("Sozlamalar bo'limi nazorat summasiga mos emas — buzilgan.")
    return s


def _mysql_sorov(mysql_exe, cfg, sql, baza=True) -> subprocess.CompletedProcess:
    a = [mysql_exe] + _ulanish_args(cfg) + ["--skip-column-names", "--batch",
                                            "--connect-timeout=8", f"--execute={sql}"]
    if baza:
        a.append(cfg.get("database", "lab_tizim"))
    return subprocess.run(a, capture_output=True, env=_mysql_env(cfg), creationflags=_CF)


def _trigger_yarata_oladimi(mysql_exe, cfg) -> bool:
    """baza_sinxron.trigger_yarata_oladimi bilan bir xil qoida (ERROR 1419):
    binary log yoqiq va SUPER yo'q bo'lsa — triggerlarsiz import."""
    r = _mysql_sorov(mysql_exe, cfg, "SELECT @@log_bin, @@log_bin_trust_function_creators", False)
    h = r.stdout.decode("utf-8", "replace").split()
    if len(h) >= 2 and (h[0] == "0" or h[1] == "1"):
        return True
    g = _mysql_sorov(mysql_exe, cfg, "SHOW GRANTS", False).stdout.decode("utf-8", "replace").upper()
    return "SUPER" in g or "ALL PRIVILEGES ON *.*" in g


def _jadvallar_soni(mysql_exe, cfg) -> int:
    db = str(cfg.get("database", "lab_tizim")).replace("'", "")
    r = _mysql_sorov(mysql_exe, cfg,
                     "SELECT COUNT(*) FROM information_schema.tables "
                     f"WHERE table_schema='{db}' AND table_type='BASE TABLE'", False)
    try:
        return int(r.stdout.decode().strip() or 0)
    except ValueError:
        return -1


def _band_ulanishlarni_uz(mysql_exe, cfg) -> int:
    """Shu bazadagi BO'SH turgan (Sleep) ulanishlarni uzadi.

    Sabab: mysql.connector da autocommit o'chiq — dastur (Registratsiya,
    Natija, boshqa kompyuterlar) oxirgi SELECT'dan keyin OCHIQ tranzaksiyada
    turadi va jadvallarning metadata qulfini ushlab qoladi. Import
    `DROP TABLE` qilganda shu qulfni ABADIY kutardi. Bir xil foydalanuvchi
    o'z ulanishlarini maxsus huquqsiz KILL qila oladi. Dasturlar keyin
    qayta ulanadi (import oxirida baribir «qayta ishga tushiring» deyiladi)."""
    db = str(cfg.get("database", "lab_tizim")).replace("'", "")
    r = _mysql_sorov(mysql_exe, cfg,
                     "SELECT id FROM information_schema.processlist "
                     f"WHERE db='{db}' AND command='Sleep' AND id<>CONNECTION_ID()", False)
    uzildi = 0
    for q in r.stdout.decode("utf-8", "replace").split():
        if q.isdigit() and _mysql_sorov(mysql_exe, cfg, f"KILL {q}", False).returncode == 0:
            uzildi += 1
    if uzildi:
        _jurnal().warning(f"Import oldidan {uzildi} ta bo'sh ulanish uzildi")
    return uzildi


def import_qil(yol: str, cfg: dict = None, jarayon=None, oldin_zaxira: bool = True,
               sozlamalar: bool = True) -> dict:
    """Zaxirani bazaga tiklaydi.
      1) fayl shu kompyuterniki va TO'LIQ butunmi — to'liq tekshiruv;
      2) hozirgi baza (va sozlamalar) avval zaxiralanadi («import_oldi», 1 ta);
      3) SQL oqim bilan mysql ga beriladi — ochiq SQL diskka yozilmaydi;
      4) sozlamalar=True bo'lsa — sozlama fayllari ham joyiga qaytadi.
    Qaytaradi: {"ok", "xabar", ["oldin_zaxira_xato"], ["sozlama"]}"""
    if not _jarayon_qulfi.acquire(blocking=False):
        return {"ok": False, "xabar": "Zaxira jarayoni allaqachon ishlayapti."}
    try:
        with _FaylQulfi():
            return _import(yol, _db_cfg(cfg), jarayon, oldin_zaxira, sozlamalar)
    except ZaxiraXato as e:
        _jurnal().error(f"Zaxira import xatosi ({os.path.basename(yol)}): {e}")
        return {"ok": False, "xabar": str(e)}
    except Exception as e:
        _jurnal().exception("Zaxira import — kutilmagan xato")
        return {"ok": False, "xabar": f"Kutilmagan xato: {e}"}
    finally:
        _jarayon_qulfi.release()


def _import(yol, cfg, jarayon, oldin_zaxira, sozlamalar=True) -> dict:
    mysql_exe = asbob("mysql")
    if not mysql_exe:
        raise ZaxiraXato("mysql.exe topilmadi (MySQL papkasi yo'q).")
    if jarayon:
        jarayon("Fayl tekshirilmoqda...")
    s = tekshir(yol)
    dk = _kalit_shu_kompyuter(s)

    r = _mysql_sorov(mysql_exe, cfg, "SELECT 1", False)
    if r.returncode != 0:
        raise ZaxiraXato("MySQL ga ulanib bo'lmadi:\n"
                         + r.stderr.decode("utf-8", "replace").strip()[-400:])

    if oldin_zaxira and _jadvallar_soni(mysql_exe, cfg) > 0:
        if jarayon:
            jarayon("Hozirgi baza avval zaxiralanmoqda...")
        try:
            _eksport(None, "import_oldi", cfg, jarayon)
        except Exception as e:
            _jurnal().error(f"Importdan oldingi zaxira olinmadi: {e}")
            return {"ok": False, "oldin_zaxira_xato": str(e),
                    "xabar": "Hozirgi bazani zaxiralab bo'lmadi:\n" + str(e)}

    db = cfg.get("database", "lab_tizim")
    _mysql_sorov(mysql_exe, cfg, f"CREATE DATABASE IF NOT EXISTS `{db}` "
                 "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci", False)
    triggersiz = not _trigger_yarata_oladimi(mysql_exe, cfg)

    _band_ulanishlarni_uz(mysql_exe, cfg)
    if jarayon:
        jarayon("Import qilinmoqda...")
    err_f = tempfile.TemporaryFile()
    p = subprocess.Popen([mysql_exe] + _ulanish_args(cfg) + [
        "--default-character-set=utf8mb4", "--max-allowed-packet=512M",
        # Uzib bo'lmagan (ishlab turgan) ulanish qulf ushlasa — abadiy emas,
        # 2 daqiqa kutib xato beradi.
        "--init-command=SET SESSION lock_wait_timeout=120", db],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=err_f,
        env=_mysql_env(cfg), creationflags=_CF)
    tashlandi = 0
    yuborildi = 0
    keyingi_xabar = 0
    trigger_ichida = False
    import re
    definer_re = re.compile(rb"/\*!50017 DEFINER=`[^`]*`@`[^`]*`\*/ ?")
    try:
        qoldiq = b""
        for b in _sql_oqimi(yol, dk, s):
            qatorlar = (qoldiq + b).split(b"\n")
            qoldiq = qatorlar.pop()
            chiqish = io.BytesIO()
            for q in qatorlar:
                q += b"\n"
                if trigger_ichida:
                    if q.rstrip().endswith(b"*/;;"):
                        trigger_ichida = False
                    continue
                if b"DEFINER=" in q and q.startswith(b"/*!50003 CREATE*/"):
                    if triggersiz and b"TRIGGER" in q:
                        tashlandi += 1
                        trigger_ichida = not q.rstrip().endswith(b"*/;;")
                        continue
                    q = definer_re.sub(b"", q)
                chiqish.write(q)
            p.stdin.write(chiqish.getvalue())
            yuborildi += len(b)
            if jarayon and yuborildi >= keyingi_xabar:
                jarayon(f"Import: {yuborildi / 1024 / 1024:.0f} / "
                        f"{int(s.get('sql_hajm', 0)) / 1024 / 1024:.0f} MB...")
                keyingi_xabar = yuborildi + 10 * 1024 * 1024
        if qoldiq:
            p.stdin.write(qoldiq)
        p.stdin.close()
        p.wait()
    except (BrokenPipeError, OSError):
        p.wait()
    except Exception:
        p.kill()
        raise
    err_f.seek(0)
    stderr = err_f.read().decode("utf-8", errors="replace")
    err_f.close()
    xatolar = _haqiqiy_xatolar(stderr)
    if p.returncode != 0:
        maslahat = ""
        if "lock wait timeout" in stderr.lower():
            maslahat = ("\n\nBaza band: boshqa kompyuterlardagi Registratsiya/Natija "
                        "dasturlarini yopib, qayta urinib ko'ring.")
        raise ZaxiraXato("Import xatosi (baza QISMAN yangilangan bo'lishi mumkin — "
                         "«import_oldi» zaxirasidan qaytarish mumkin):\n"
                         + "\n".join(xatolar[-5:] or [f"kod {p.returncode}"]) + maslahat)

    soni = _jadvallar_soni(mysql_exe, cfg)
    xabar = (f"Import tugadi: {os.path.basename(yol)}\n"
             f"Zaxira sanasi: {s.get('yaratildi')}\n"
             f"Bazada jadvallar: {soni} (zaxirada {s.get('jadvallar')})")
    if tashlandi:
        xabar += f"\n{tashlandi} ta trigger o'tkazildi (SUPER huquqi yo'q) — dastur ularsiz ishlaydi."

    st = None
    if (sozlamalar and s.get("sozlama")
            and str(s.get("mashina_id", "")).upper() == _mashina_id()):
        # Baza tiklandi — sozlama xatosi butun tiklashni «muvaffaqiyatsiz» qilmasin
        if jarayon:
            jarayon("Sozlamalar tiklanmoqda...")
        try:
            st = sozlama_tikla(yol, s, dk, jarayon)
            xabar += f"\nSozlamalar: {st['tiklandi']} fayl tiklandi"
            if st["otkazildi"]:
                xabar += f", {len(st['otkazildi'])} ta o'tkazildi"
            if st["oldingi"]:
                xabar += f"\nAlmashtirilgan eski sozlamalar: {st['oldingi']}"
        except Exception as e:
            _jurnal().exception("Sozlamalarni tiklashda xato")
            xabar += f"\n⚠️ Sozlamalar tiklanmadi: {e}"
    xabar += "\n\nBarcha dasturlarni (Registratsiya, Natija, TV, Vrach) qayta ishga tushiring."
    _jurnal().warning(f"Zaxiradan TIKLANDI: {os.path.basename(yol)} "
                      f"(zaxira {s.get('yaratildi')}, {soni} jadval)")
    return {"ok": True, "xabar": xabar, "jadvallar": soni, "sozlama": st}


# ═══════════════════════════════ Haftalik avtomatik ═══════════════════════════════

def avto_kerakmi(cfg: dict = None):
    """(kerakmi, sabab)."""
    s = sozlama_oqi()
    if not s.get("avto", True):
        return False, "avtomatik zaxira o'chirilgan"
    cfg = _db_cfg(cfg)
    if not _lokalmi(cfg) and not s.get("masofaviy"):
        return False, "baza boshqa kompyuterda — zaxirani o'sha kompyuter oladi"
    oxirgi_urinish = s.get("oxirgi_urinish")
    if s.get("oxirgi_xato") and oxirgi_urinish:
        kun = _kun_oldin(oxirgi_urinish)
        if kun is not None and kun < 0.25:
            return False, "oxirgi urinish 6 soatdan kam oldin xato bilan tugagan"
    e = oxirgi_zaxira(ish_papkasi(cfg))
    if e is None:
        return True, "hali zaxira yo'q"
    kun = _kun_oldin(e.get("yaratildi", ""))
    if kun is None or kun >= float(s.get("kun", KUN_ORALIGI)):
        return True, f"oxirgi zaxira {kun:.0f} kun oldin" if kun is not None else "sana noma'lum"
    return False, f"oxirgi zaxira {kun:.1f} kun oldin"


def kun_oxiri_soati(s: dict = None):
    """Sozlamadagi «kassa yopilmasa, soat» → (soat, daqiqa) yoki None (o'chiq)."""
    s = s if s is not None else sozlama_oqi()
    v = str(s.get("kun_oxiri", KUN_OXIRI_STANDART) or "").strip()
    if not v:
        return None
    try:
        h, m = v.split(":")
        h, m = int(h), int(m)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except ValueError:
        pass
    h, m = KUN_OXIRI_STANDART.split(":")
    return int(h), int(m)


def bugun_kun_zaxirasi(p: str = None, mid: str = None, bugun: str = None):
    """Bugun kassa yopilganda / kun oxirida olingan soz zaxira (yoki None)."""
    bugun = bugun or datetime.date.today().isoformat()
    for e in _shu_kompyuter_zaxiralari(p or papka(), mid or _mashina_id()):
        if (e.get("sabab") in ("kassa", "kun_oxiri") and not e.get("shubhali")
                and str(e.get("yaratildi", ""))[:10] == bugun):
            return e
    return None


def kassa_bugun_yopildimi(cfg: dict = None) -> bool:
    """Shu filialning bugungi kassasi yopilganmi (kassa boshqa kompyuterda
    yopilgan bo'lsa ham — baza shu yerda)."""
    cfg = _db_cfg(cfg)
    try:
        import mysql.connector
        conn = mysql.connector.connect(
            host=cfg.get("host", "127.0.0.1"), port=int(cfg.get("port") or 3306),
            user=cfg.get("user"), password=cfg.get("password", ""),
            database=cfg.get("database", "lab_tizim"), connection_timeout=5, use_pure=True)
    except Exception:
        return False
    try:
        try:
            import local_settings
            fid = int(local_settings.get_local_filial_id() or 1)
        except Exception:
            fid = None              # Natija dasturida local_settings yo'q — filialsiz
        cur = conn.cursor()
        try:
            if fid is None:
                cur.execute("SELECT 1 FROM kassa_yopish WHERE sana=CURDATE() "
                            "AND (holat IS NULL OR holat='closed') LIMIT 1")
            else:
                cur.execute("SELECT 1 FROM kassa_yopish WHERE sana=CURDATE() AND filial_id=%s "
                            "AND (holat IS NULL OR holat='closed') LIMIT 1", (fid,))
        except Exception:
            cur.execute("SELECT 1 FROM kassa_yopish WHERE sana=CURDATE() LIMIT 1")
        return cur.fetchone() is not None
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def kun_oxiri_kerakmi(cfg: dict = None, hozir: datetime.datetime = None,
                      kassa_yopildi: bool = None):
    """KUN ZAXIRASI kerakmi: (kerak, sabab_kodi, izoh).
    sabab_kodi: «kassa» (kassa yopilgan) yoki «kun_oxiri» (soat o'tdi)."""
    s = sozlama_oqi()
    if not s.get("avto", True):
        return False, "", "avtomatik zaxira o'chirilgan"
    cfg = _db_cfg(cfg)
    if not _lokalmi(cfg) and not s.get("masofaviy"):
        return False, "", "baza boshqa kompyuterda — zaxirani o'sha kompyuter oladi"
    hozir = hozir or datetime.datetime.now()
    if s.get("oxirgi_xato") and s.get("oxirgi_urinish"):
        kun = _kun_oldin(s["oxirgi_urinish"])
        if kun is not None and kun * 24 < XATO_KUTISH_SOAT:
            return False, "", f"oxirgi urinish {XATO_KUTISH_SOAT} soatdan kam oldin xato bergan"
    if bugun_kun_zaxirasi(ish_papkasi(cfg), bugun=hozir.date().isoformat()) is not None:
        return False, "", "bugungi kun zaxirasi bor"
    if s.get("kassada", True):
        if kassa_yopildi is None:
            kassa_yopildi = kassa_bugun_yopildimi(cfg)
        if kassa_yopildi:
            return True, "kassa", "bugungi kassa yopildi"
    soat = kun_oxiri_soati(s)
    if soat and (hozir.hour, hozir.minute) >= soat:
        return True, "kun_oxiri", f"soat {soat[0]:02d}:{soat[1]:02d} o'tdi"
    return False, "", "hali kun oxiri emas"


def avto_bir_marta(cfg: dict = None):
    """Kerak bo'lsa zaxira oladi (ishchi oqimda chaqiriladi):
    avval KUN ZAXIRASI (kassa yopilgan / soat o'tgan), so'ng ertalabki
    «1 kundan eski» zaxira yo'li (kompyuter kechasi o'chiq qolgan kunlar).
    cfg — Natija dasturi o'z ulanishini beradi (server nusxasi)."""
    try:
        c = _db_cfg(cfg)
        lokal = _lokalmi(c)
        if lokal and not _server_belgilandi["ok"]:
            server_belgila(c)
        kerak, kod, izoh = kun_oxiri_kerakmi(cfg)
        if kerak:
            _jurnal().info(f"Kun zaxirasi boshlandi ({izoh})" + ("" if lokal else " — server nusxasi"))
            return eksport(sabab=kod, cfg=cfg)
        kerak, sabab = avto_kerakmi(cfg)
    except Exception as e:
        _jurnal().warning(f"Avto-zaxira tekshiruvi xatosi: {e}")
        return None
    if not kerak:
        if lokal:
            nusxa_yetkaz()
        return None
    _jurnal().info(f"Kunlik avto-zaxira boshlandi ({sabab})")
    return eksport(sabab="kunlik", cfg=cfg)


def nusxa_yetkaz(majburiy: bool = False) -> dict:
    """Ulanmay qolgan qo'shimcha joylarga keyinroq yetkazish (ishchi oqimda).
    majburiy=True — «Hozir nusxalash» tugmasi: kutish oralig'iga qaramaydi."""
    try:
        if not majburiy and not nusxa_kerakmi():
            return {}
    except Exception as e:
        _jurnal().warning(f"Nusxa tekshiruvi xatosi: {e}")
        return {}
    if not _jarayon_qulfi.acquire(blocking=False):
        return {}
    try:
        with _FaylQulfi():
            return nusxalarni_yangila(majburiy=majburiy)
    except Exception as e:
        _jurnal().warning(f"Nusxa yetkazilmadi: {e}")
        return {}
    finally:
        _jarayon_qulfi.release()


def kassa_yopildi(cfg: dict = None) -> threading.Thread:
    """Kassa yopilgach (Registratsiya, asosiy oqimdan) — kun zaxirasi FONDA.
    Oqim daemon EMAS: kassir darhol dasturni yopsa ham zaxira oxirigacha yoziladi."""
    def _ish():
        try:
            kerak, kod, izoh = kun_oxiri_kerakmi(cfg, kassa_yopildi=True)
            if not kerak:
                _jurnal().info(f"Kassa yopildi — kun zaxirasi olinmadi: {izoh}")
                return
            _jurnal().info("Kassa yopildi — kun zaxirasi boshlandi")
            r = eksport(sabab=kod, cfg=cfg)
            _jurnal().info(f"Kassa zaxirasi: {r.get('xabar', '')[:200]}")
        except Exception:
            _jurnal().exception("Kassa yopilgandagi zaxira xatosi")
    t = threading.Thread(target=_ish, name="kassa_zaxira", daemon=False)
    t.start()
    return t


def zaxira_yoshi(cfg: dict = None) -> dict:
    """Ogohlantirish va Tizim nazorati uchun umumiy hisob:
    {"lokal", "kun" (oxirgi yaxshi zaxira yoshi yoki None), "yoq_kun" (zaxira
    hech yo'q bo'lsa — kuzatuv boshlanganidan beri), "avto", "xato", "papka"}."""
    s = sozlama_oqi()
    natija = {"lokal": _lokalmi(_db_cfg(cfg)), "kun": None, "yoq_kun": None,
              "avto": bool(s.get("avto", True)), "xato": s.get("oxirgi_xato") or "",
              "papka": papka()}
    e = oxirgi_zaxira()
    if e is not None:
        natija["kun"] = _kun_oldin(e.get("yaratildi", ""))
        return natija
    boshi = s.get("kuzatuv_boshi")
    if not boshi:
        try:
            boshi = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            sozlama_saqla(kuzatuv_boshi=boshi)
        except Exception:
            pass
    natija["yoq_kun"] = _kun_oldin(boshi or "") or 0.0
    return natija


def zaxira_ogohlantirish(cfg: dict = None) -> str:
    """Bo'sh satr — hammasi joyida yoki avtomatika hozir o'zi oladi. Aks holda
    odam o'qiydigan ogohlantirish: zaxira OGOH_KUN kundan eski va avtomatika
    uni tuzata olmayapti (o'chirilgan yoki oxirgi urinish xato bergan)."""
    y = zaxira_yoshi(cfg)
    if not y["lokal"]:
        return ""                       # baza boshqa kompyuterda — o'sha kompyuter zaxiralaydi
    kun = y["kun"] if y["kun"] is not None else y["yoq_kun"]
    if kun is None or kun < OGOH_KUN:
        return ""
    if y["avto"] and not y["xato"]:
        return ""                       # avtomatika shu tekshiruvda o'zi zaxira oladi
    if y["kun"] is None:
        bosh = f"Bazaning zaxirasi HALI BIRORTA HAM olinmagan ({kun:.0f} kundan beri)."
    else:
        bosh = f"Bazaning oxirgi zaxirasi {kun:.0f} kun oldin olingan."
    sabab = ("Avtomatik zaxira O'CHIRILGAN." if not y["avto"]
             else f"Avtomatik zaxira xato bermoqda: {y['xato'][:160]}")
    return (f"{bosh}\n{sabab}\n\nKompyuter buzilsa yoki baza o'chib ketsa, bemorlar va natijalar "
            f"yo'qoladi.\nPapka: {y['papka']}\n\nHozir zaxira olinsinmi?\n"
            f"(Sozlash: yuqoridagi aloqa belgisi → «💾 Zaxira»)")


def avto_rejalashtir(root, kechikish_ms: int = 120_000, takror_ms: int = 10 * 60_000,
                     cfg: dict = None, ogohlantirish: bool = True):
    """Registratsiya oynasi ochiq turganda: startdan 2 daqiqa keyin, so'ng har
    10 daqiqada «kerakmi?» deb tekshiradi (arzon: fayl sarlavhalari + bitta
    kichik so'rov; kassa boshqa kompyuterda yopilsa ham kun zaxirasi olinadi). Zaxira FON OQIMIDA — tkinter ga
    ishchi oqimdan tegilmaydi. Zaxira 3 kundan eski bo'lsa va avtomatika
    tuzata olmasa — kuniga bir marta so'raydi (asosiy oqimda)."""
    holat = {"ogoh_kun": "", "natija": None}

    def _natija_kut():
        r = holat["natija"]
        if r is None:
            try:
                root.after(3000, _natija_kut)
            except Exception:
                pass
            return
        holat["natija"] = None
        try:
            from tkinter import messagebox
            (messagebox.showinfo if r.get("ok") else messagebox.showerror)(
                "Baza zaxirasi", r.get("xabar", ""), parent=root)
        except Exception:
            pass

    def _qolda_ol():
        holat["natija"] = None
        threading.Thread(target=lambda: holat.__setitem__("natija", eksport(sabab="qo'lda")),
                         name="zaxira_ogoh", daemon=True).start()
        root.after(3000, _natija_kut)

    def _ogohlantir():
        bugun = datetime.date.today().isoformat()
        if holat["ogoh_kun"] == bugun:
            return
        try:
            matn = zaxira_ogohlantirish()
        except Exception as e:
            _jurnal().warning(f"Zaxira ogohlantirishi tekshirilmadi: {e}")
            return
        if not matn:
            return
        holat["ogoh_kun"] = bugun
        _jurnal().warning("Zaxira ogohlantirishi: " + matn.splitlines()[0])
        try:
            from tkinter import messagebox
            if messagebox.askyesno("⚠ Baza zaxirasi eskirgan", matn, icon="warning", parent=root):
                _qolda_ol()
        except Exception:
            pass

    def _tekshir():
        if ogohlantirish:
            try:
                _ogohlantir()
            except Exception:
                pass
        # cfg funksiya bo'lishi mumkin (Natija: ulanish sozlamasi o'zgarsa yangisi olinsin)
        try:
            c = cfg() if callable(cfg) else cfg
        except Exception:
            c = None
        threading.Thread(target=avto_bir_marta, args=(c,), name="avto_zaxira", daemon=True).start()
        try:
            root.after(takror_ms, _tekshir)
        except Exception:
            pass
    try:
        root.after(kechikish_ms, _tekshir)
    except Exception:
        pass


# ═══════════════════════════════ Biz tomon (uy) ═══════════════════════════════

def _maxfiy_kalit_yoli() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "litsenziya", "_zaxira_maxfiy_kalit.pem")


def biz_kalit_yarat(majburiy: bool = False) -> str:
    """X25519 juftligini yaratadi: maxfiy → litsenziya/_zaxira_maxfiy_kalit.pem,
    ochiq → litsenziya/zaxira_ochiq_kalit.py. Ochiq HEX ni qaytaradi.
    ⚠️ Qayta yaratish — eski zaxiralarni BIZ ham ocha olmay qolamiz."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
    pem_yol = _maxfiy_kalit_yoli()
    if os.path.exists(pem_yol) and not majburiy:
        raise ZaxiraXato("Zaxira maxfiy kaliti allaqachon bor. Qayta yaratish eski "
                         "zaxiralarni ochib bo'lmas qiladi!")
    k = X25519PrivateKey.generate()
    with open(pem_yol, "wb") as f:
        f.write(k.private_bytes(serialization.Encoding.PEM,
                                serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()))
    ochiq = k.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()
    with open(os.path.join(os.path.dirname(pem_yol), "zaxira_ochiq_kalit.py"),
              "w", encoding="utf-8") as f:
        f.write('# -*- coding: utf-8 -*-\n'
                '"""Baza zaxirasi (.azbak) uchun AzizMedLine ning X25519 OCHIQ kaliti.\n\n'
                "`baza_zaxira.biz_kalit_yarat()` AVTOMATIK yozadi — QO'LDA o'zgartirmang.\n"
                "Maxfiy qismi (_zaxira_maxfiy_kalit.pem) faqat uyda; mijozga BERILMAYDI.\n"
                '"""\n\n'
                f'OCHIQ_KALIT_HEX = "{ochiq}"\n')
    return ochiq


def biz_kalit_yukla(pem_yol: str = None):
    from cryptography.hazmat.primitives import serialization
    pem_yol = pem_yol or _maxfiy_kalit_yoli()
    if not os.path.exists(pem_yol):
        raise ZaxiraXato(f"Zaxira maxfiy kaliti topilmadi:\n{pem_yol}")
    with open(pem_yol, "rb") as f:
        return serialization.load_pem_private_key(f.read(), password=None)


def qayta_shifrla(yol: str, yangi_mid: str, pem_yol: str = None, chiqish: str = None) -> str:
    """Yangi kompyuterga ko'chirish (faqat UYDA — maxfiy kalit bilan).
    Faylni bizning kalit bilan ochadi va YANGI kompyuter ID siga qulflaydi.
    Shifrlangan ma'lumot bo'laklari o'zgarmaydi — faqat sarlavha.
    Natija fayl yo'lini qaytaradi (yangi ID bilan to'liq tekshirilgan)."""
    yangi_mid = (yangi_mid or "").strip().upper()
    if len(yangi_mid) != 24 or any(c not in "0123456789ABCDEF" for c in yangi_mid):
        raise ZaxiraXato("Yangi kompyuter ID si 24 belgili HEX bo'lishi kerak.")
    s = sarlavha_oqi(yol)
    if not s.get("qulf_biz"):
        raise ZaxiraXato("Bu faylda AzizMedLine qulfi yo'q (kalitsiz eski versiyada yaratilgan).")
    from cryptography.exceptions import InvalidTag
    fayl_id = bytes.fromhex(s["fayl_id"])
    try:
        dk = _ochish_biz(s["qulf_biz"], biz_kalit_yukla(pem_yol), fayl_id)
    except InvalidTag:
        raise ZaxiraXato("AzizMedLine kaliti bu faylni ochmadi (boshqa kalit yoki buzilgan fayl).")

    yangi = dict(s)
    yangi["mashina_id"] = yangi_mid
    yangi["qulf_mashina"] = _qulf_mashina(dk, yangi_mid, fayl_id)
    ochiq = _biz_ochiq_kalit()
    if ochiq:
        yangi["qulf_biz"] = _qulf_biz(dk, ochiq, fayl_id)
    yangi["kochirildi"] = {"eski_mashina_id": s.get("mashina_id"),
                           "eski_kompyuter": s.get("kompyuter"),
                           "vaqt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

    if not chiqish:
        sana = str(s.get("yaratildi", "")).replace(":", "-").replace(" ", "_")
        chiqish = os.path.join(os.path.dirname(os.path.abspath(yol)),
                               f"{PREFIKS}{sana}_kochirilgan_{yangi_mid[:6]}{KENGAYTMA}")
    tmp = chiqish + ".tmp"
    try:
        with open(yol, "rb") as fi, open(tmp, "wb") as fo:
            fo.write(_sarlavha_bayt(yangi))
            fi.seek(SARLAVHA_JOY)
            while True:
                b = fi.read(1024 * 1024)
                if not b:
                    break
                fo.write(b)
        tekshir(tmp, yangi_mid)
        os.replace(tmp, chiqish)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    return chiqish


# ═══════════════════════════════ CLI ═══════════════════════════════

def cli(argv=None) -> int:
    import argparse
    for oqim in (sys.stdout, sys.stderr):
        try:
            oqim.reconfigure(errors="replace")      # cp1251 konsolda emoji yiqitmasin
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="baza_zaxira", description="AzizMedLine shifrlangan zaxira")
    sub = ap.add_subparsers(dest="buyruq", required=True)
    e = sub.add_parser("eksport")
    e.add_argument("--papka")
    e.add_argument("--sabab", default="qo'lda")
    i = sub.add_parser("import")
    i.add_argument("fayl")
    i.add_argument("--oldin-zaxirasiz", action="store_true")
    i.add_argument("--sozlamasiz", action="store_true", help="faqat baza, sozlama fayllarisiz")
    sub.add_parser("sozlamalar", help="zaxiraga kiradigan sozlama fayllari ro'yxati")
    t = sub.add_parser("tekshir")
    t.add_argument("fayl")
    m = sub.add_parser("malumot")
    m.add_argument("fayl")
    q = sub.add_parser("qayta-shifrla")
    q.add_argument("fayl")
    q.add_argument("yangi_id")
    q.add_argument("--kalit")
    sub.add_parser("royxat")
    sub.add_parser("kalit-yarat")
    a = ap.parse_args(argv)

    try:
        if a.buyruq == "eksport":
            r = eksport(a.papka, a.sabab, jarayon=print)
            print(r["xabar"])
            return 0 if r["ok"] else 1
        if a.buyruq == "import":
            r = import_qil(a.fayl, jarayon=print, oldin_zaxira=not a.oldin_zaxirasiz,
                           sozlamalar=not a.sozlamasiz)
            print(r["xabar"])
            return 0 if r["ok"] else 1
        if a.buyruq == "tekshir":
            s = tekshir(a.fayl)
            print(f"✅ Butun: {s['yaratildi']}, {s['jadvallar']} jadval")
            return 0
        if a.buyruq == "malumot":
            s = sarlavha_oqi(a.fayl)
            for k in ("yaratildi", "kompyuter", "mashina_id", "baza", "dastur_versiya",
                      "sabab", "jadvallar", "sql_hajm", "shubhali", "kochirildi"):
                print(f"{k:15s}: {s.get(k)}")
            sz = s.get("sozlama") or {}
            print(f"{'sozlama':15s}: {sz.get('fayllar', 0)} fayl, {sz.get('hajm', 0)} bayt, "
                  f"o'tkazildi {len(sz.get('otkazildi') or [])}")
            return 0
        if a.buyruq == "sozlamalar":
            fayllar, otk = sozlama_fayllari()
            for kalit, _, hajm in fayllar:
                print(f"{hajm:>12,}  {kalit}")
            for x in otk:
                print("O'TKAZILADI:", x)
            print(f"Jami: {len(fayllar)} fayl, {sum(h for _, _, h in fayllar) / 1024 / 1024:.1f} MB")
            return 0
        if a.buyruq == "qayta-shifrla":
            print("✅ Tayyor:", qayta_shifrla(a.fayl, a.yangi_id, a.kalit))
            return 0
        if a.buyruq == "royxat":
            for z in royxat():
                print(f"{z.get('yaratildi')}  {z['nom']}  "
                      f"{'shu' if z.get('shu_kompyuter') else 'BOSHQA'}  {z.get('xato', '')}")
            return 0
        if a.buyruq == "kalit-yarat":
            print("Ochiq kalit:", biz_kalit_yarat())
            return 0
    except ZaxiraXato as x:
        print("❌", x)
        return 1
    return 2


if __name__ == "__main__":
    sys.exit(cli())

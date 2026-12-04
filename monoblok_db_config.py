"""
Markaziy konfiguratsiya moduli.

Bu modul barcha dasturlar (monoblok_dastur, bc20s_listener, bk280_listener,
COM4 siydik skripti, hematology/biochemistry/urine oynalar) tomonidan
import qilinadi. Shu sababli u butun tizimning YAGONA sozlama manbasidir.

Sozlamalar `analizator_config.json` faylida saqlanadi (exe/skript yonida).
Agar fayl mavjud bo'lmasa — standart qiymatlar bilan avtomatik yaratiladi.

Shu tariqa dastur exe qilib mijozga berilganda, ulanish sozlamalari
(IP, port, COM port, baza manzili va h.k.) kodga tegmasdan, dastur
ichidagi "Tizim Sozlamalari" oynasidan o'zgartiriladi.

ESLATMA: Eski kod `from monoblok_db_config import DB_CONFIG` ko'rinishida
ishlatadi — bu backward-compatibility uchun saqlangan.
"""

import os
import sys
import json


# ---------------------------------------------------------------------------
# Config fayl joyi (exe yonida yoki skript papkasida)
# ---------------------------------------------------------------------------
def _base_dir() -> str:
    """Config fayli saqlanadigan papka (exe yoki skript yonida)."""
    if getattr(sys, "frozen", False):
        # PyInstaller bilan exe qilinganda — exe yonida
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _config_dir() -> str:
    """analizator_config.json YOZILADIGAN papka.

    EXE: %ProgramData%\\AzizMedLine\\Natija. Ilgari EXE yonida (Program Files)
    edi — u yerga oddiy foydalanuvchi yoza olmaydi, «Sozlamalarni saqlab
    bo'lmadi» chiqardi (2026-10-11). Eski joydagi fayl birinchi o'qishda
    ko'chiriladi (load_config). Koddan ishlaganda — o'zgarishsiz, skript yonida.
    """
    if getattr(sys, "frozen", False):
        p = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                         "AzizMedLine", "Natija")
        try:
            os.makedirs(p, exist_ok=True)
            return p
        except Exception:
            return _base_dir()
    return _base_dir()


CONFIG_PATH = os.path.join(_config_dir(), "analizator_config.json")
_ESKI_CONFIG_PATH = os.path.join(_base_dir(), "analizator_config.json")


# ---------------------------------------------------------------------------
# BAZAGA ULANISH: tez va qotmaydigan (2026-08-15)
# ---------------------------------------------------------------------------
# `connection_timeout` — baza manzili noto'g'ri yoki kompyuter o'chiq bo'lsa,
# ulanish TCP ning o'z muddatini (30-60 sek) kutardi. Tk bitta oqimda
# ishlagani uchun bu paytda BUTUN OYNA QOTIB qolardi ("dastur qotib ishlayapti"
# shikoyatining ildizi — eski manzil 192.168.13.42 ga urinardi). Endi 5 sekundda
# aniq xato beradi.
#
# `ssl_disabled` — mysql-connector pure-Python rejimida HAR ulanishga TLS qo'l
# berishini qo'shadi. Shu bazada o'lchandi: 0.234 sek → 0.004 sek (58 barobar).
# Monoblok har so'rovga yangi ulanish ochadi, shuning uchun farq sezilarli.
# Baza LOKAL tarmoqda (klinika ichida), tashqariga chiqmaydi.
DB_ULANISH_KUTISH = 5      # sekund


# ---------------------------------------------------------------------------
# STANDART SOZLAMALAR (JSON yo'q bo'lsa shu ishlatiladi)
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    # MySQL baza ulanishi
    "database": {
        "host": "192.168.0.40",
        "user": "lims",
        "password": "azizmed2026",
        "database": "lab_tizim",
        "port": 3306,
    },

    # Siydik analizatori — universal (URIT-50, Dirui H, Mindray UA, HL7/ASTM ...).
    # Model va protokol ro'yxati: siydik_protokol.PROFILES. Mijozda boshqa analizator
    # bo'lsa faqat shu bo'lim o'zgaradi (Tizim Sozlamalari → Siydik).
    "siydik": {
        "enabled": True,
        "name": "URIT-50 (Siydik)",
        "model": "urit50",             # siydik_protokol.PROFILES kaliti
        "protocol": "auto",            # auto | text | hl7 | astm
        "connection_type": "serial",   # serial | tcp_server | tcp_client
        "com_port": "COM4",
        "baudrate": 9600,
        "bytesize": 8,                 # 5,6,7,8
        "parity": "N",                 # N=None, E=Even, O=Odd
        "stopbits": 1,                 # 1, 2
        "timeout": 1,                  # soniya
        "encoding": "utf-8",
        "ip": "0.0.0.0",               # tcp_server: tinglash IP; tcp_client: analizator IP
        "port": 5200,                  # TCP port (HL7/ASTM analizatorlar uchun)
        "reconnect_interval": 5,       # tcp_client: qayta ulanish (sek)
        "idle_timeout": 3,             # ETX kelmasa — shuncha soniya jimlikdan keyin blok yopiladi
    },

    # Gemotologiya analizatori — universal (Mindray, Genrui, Edan, Dymind, Zybio, URIT,
    # Dirui, Biobase, Erba, Cyan, Human, Sysmex, Diatron ...). Profillar: gemo_protokol.PROFILES.
    # Standart: Mindray BC-20S — analizator TCP SERVER (port 5100), dastur mijoz sifatida ulanadi.
    "gemotologiya": {
        "enabled": True,
        "name": "BC-20S (Gemotologiya)",
        "model": "mindray_bc20s",          # gemo_protokol.PROFILES kaliti
        "protocol": "auto",                # auto | hl7 | astm
        "connection_type": "tcp_client",   # tcp_client | tcp_server | serial
        "ip": "192.168.0.2",               # tcp_client: analizator IP; tcp_server: tinglash IP (0.0.0.0)
        "port": 5100,
        "reconnect_interval": 5,           # uzilganda qayta ulanish (sek)
        "encoding": "utf-8",
        "worklist": True,                  # ORM^O01 / ASTM Q so'roviga bemor ismini qaytarish
        "com_port": "COM1",                # serial uchun
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "timeout": 1,
    },

    # Bioximiya analizatori — universal (Biobase BK, Mindray BS, Zybio, Dirui, URIT, Rayto,
    # Erba, Human, BioSystems, Roche ...). Profillar: bio_protokol.PROFILES.
    # Standart: Biobase BK-280 — analizator dasturga ulanadi (natija 8087, shtrix-kod so'rovi 8088).
    "bioximiya": {
        "enabled": True,
        "name": "BK-280 (Bioximiya)",
        "model": "biobase_bk",             # bio_protokol.PROFILES kaliti
        "protocol": "auto",                # auto | hl7 | astm
        "connection_type": "tcp_server",   # tcp_server | tcp_client | serial
        "ip": "0.0.0.0",                   # 0.0.0.0 = barcha tarmoq interfeyslari
        "port": 8087,                      # natijalar porti
        "lis_port": 8088,                  # shtrix-kod so'rovi porti (0 = natija porti bilan bir xil)
        "ack_style": "byte",               # byte (0x06, BK-280) | hl7 (ACK^R01) | both
        "encoding": "utf-8",
        "com_port": "COM1",                # serial uchun
        "baudrate": 9600,
        "bytesize": 8,
        "parity": "N",
        "stopbits": 1,
        "timeout": 1,
    },

    # Pechat (chop etish) sozlamalari
    "printer": {
        # Natija blankasi AVTO-pechati uchun printer nomi.
        # "" (bo'sh) = Windows'ning standart (asosiy) printeri ishlatiladi.
        # Aniq nom yozilsa (masalan "\\LABSERVER\EPSON L8050 kassa") —
        # natija blankalari doim shu printerdan chiqadi.
        "blanka_printer": "",
    },

    # Koagulogramma: PT (sek) <-> Kviku (%) <-> MNO/INR qo'lda kiritishda
    # avtomatik hisob — analizatordagi "Setup PT" bilan BIR XIL qiymatlar
    # (har yangi reagent seriyasi / kalibrovkada shu yerda yangilanadi).
    #   INR   = (PT / mnpt) ** isi
    #   Kviku = kalibrlash nuqtalaridan 1/PT ~ Kviku% chiziqli regressiya
    #           (koag_kviku_model, monoblok_dastur.py)
    # Standart: BioSystems COAX, LOT exp 11/2026 (13.10.2026 ekranidan).
    # Tizim Sozlamalari > «🩸 Koagulogramma».
    "koagulogramma": {
        "avto_hisob": True,
        "isi": 1.14,        # ISI (International Sensitivity Index)
        "mnpt": 13.0,       # "Normal" — o'rtacha normal PT, sek
        "kalibrlash": [     # [Kviku %, sek]
            [100.0, 13.0],
            [50.0, 18.5],
            [33.0, 24.1],
            [25.0, 29.5],
        ],
    },

    # Analizator fayllari (URIT RAW, BC-20s TXT) papkasi. "" = standart
    # (koddan: skript papkasi; EXE: %ProgramData%\AzizMedLine\Natija).
    # Qoida — natija_papka.py. Tizim Sozlamalari > «📁 Papkalar».
    "papkalar": {
        "natija_fayllari": "",
    },
}


# ---------------------------------------------------------------------------
# Yordamchi funksiyalar
# ---------------------------------------------------------------------------
def _deep_merge(default: dict, loaded: dict) -> dict:
    """default ustiga loaded qiymatlarni qo'yadi (ichma-ich dict larni ham)."""
    result = {}
    for key, dval in default.items():
        if isinstance(dval, dict):
            lval = loaded.get(key, {})
            result[key] = _deep_merge(dval, lval if isinstance(lval, dict) else {})
        else:
            result[key] = loaded.get(key, dval)
    # default da yo'q, lekin loaded da bor kalitlarni ham saqlaymiz
    for key, lval in loaded.items():
        if key not in result:
            result[key] = lval
    return result


def _umumiy_db():
    """
    LIMS ning UMUMIY baza sozlamasi (%ProgramData%\\AzizMedLine\\db_config.txt).
    Uni "Baza Sozlamasi" oynasi yozadi va Registratsiya, Vrach kabineti, TV
    server ham SHU fayldan o'qiydi.

    Faqat BIRINCHI ishga tushishda (analizator_config.json hali yo'q paytda)
    ishlatiladi — yangi kompyuterda texnik xodim bazani bir joyda sozlasa,
    Natija oynasi ham o'sha bazaga ulanadi. Mavjud o'rnatmalarda esa
    analizator_config.json o'zgarishsiz qoladi (bu yerdagi sozlama ustun).
    """
    try:
        import baza_sozlama as _bs
        c = _bs.oqi()
        if isinstance(c, dict) and c.get("host"):
            return {"host": c["host"], "user": c.get("user", "root"),
                    "password": c.get("password", ""),
                    "database": c.get("database", "lab_tizim"),
                    "port": int(c.get("port", 3306) or 3306)}
    except Exception as e:
        print(f"[ma'lumot] umumiy db_config o'qilmadi: {e}")
    return None


def load_config() -> dict:
    """analizator_config.json ni o'qiydi. Yo'q bo'lsa — yaratadi."""
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # chuqur nusxa
    manba = CONFIG_PATH
    if (not os.path.exists(CONFIG_PATH) and _ESKI_CONFIG_PATH != CONFIG_PATH
            and os.path.exists(_ESKI_CONFIG_PATH)):
        # EXE: eski joydagi (EXE yonidagi) sozlamani o'qiymiz va yangi joyga
        # ko'chiramiz — mavjud filial/mijoz sozlamasi yo'qolmasin.
        manba = _ESKI_CONFIG_PATH
    if os.path.exists(manba):
        try:
            with open(manba, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                cfg = _deep_merge(DEFAULT_CONFIG, loaded)
                # 13.10.2026: koagulogramma A/B (taxminiy) -> analizator
                # kalibrlash jadvali. Eski A/B sozlamasi = standart COAX ga.
                _kg = cfg.get("koagulogramma")
                if isinstance(_kg, dict) and "kviku_a" in _kg and "kalibrlash" not in loaded.get("koagulogramma", {}):
                    _yangi = json.loads(json.dumps(DEFAULT_CONFIG["koagulogramma"]))
                    _yangi["avto_hisob"] = bool(_kg.get("avto_hisob", True))
                    cfg["koagulogramma"] = _yangi
                    save_config(cfg)
                if manba != CONFIG_PATH:
                    save_config(cfg)   # eski joydan yangi joyga ko'chirish
        except Exception as e:
            print(f"[OGOHLANTIRISH] analizator_config.json yuklashda xato: {e}")
    else:
        # Birinchi marta — umumiy LIMS sozlamasidan baza ulanishini olamiz
        # (bo'lmasa standart qiymatlar), so'ng faylni yaratamiz.
        umumiy = _umumiy_db()
        if umumiy:
            cfg["database"] = umumiy
            print(f"[baza] Umumiy sozlamadan olindi: {umumiy['host']}:{umumiy['port']}")
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> bool:
    """Sozlamalarni analizator_config.json ga yozadi."""
    try:
        os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        # Joriy jarayondagi DB_CONFIG ni ham yangilaymiz (in-place — barcha
        # `from ... import DB_CONFIG` qilganlar shu obyektga bog'langan).
        # DB_CONFIG modul oxirida aniqlanadi; ilk import paytida hali yo'q.
        db = cfg.get("database", {})
        if isinstance(db, dict) and db and "DB_CONFIG" in globals():
            DB_CONFIG.clear()
            DB_CONFIG.update({
                "host": db.get("host", DEFAULT_CONFIG["database"]["host"]),
                "user": db.get("user", DEFAULT_CONFIG["database"]["user"]),
                "password": db.get("password", DEFAULT_CONFIG["database"]["password"]),
                "database": db.get("database", DEFAULT_CONFIG["database"]["database"]),
                "port": int(db.get("port", DEFAULT_CONFIG["database"]["port"])),
                # C-extension (_mysql_connector.pyd) "Failed raising error" beradi —
                # barcha mysql.connector consumer'lari pure-Python ishlatsin.
                "use_pure": True,
                "ssl_disabled": True,
                "connection_timeout": DB_ULANISH_KUTISH,
            })
        return True
    except Exception as e:
        print(f"[XATO] analizator_config.json saqlashda xato: {e}")
        return False


def get_analyzer(name: str) -> dict:
    """Bitta analizator sozlamasini qaytaradi (siydik / gemotologiya / bioximiya)."""
    return load_config().get(name, json.loads(json.dumps(DEFAULT_CONFIG.get(name, {}))))


_LOKAL_HOSTLAR = ("127.0.0.1", "localhost", "::1", "")


def _bir_server(h1: str, h2: str) -> bool:
    """Ikki host bitta MySQL serverimi (127.0.0.1 = localhost = shu kompyuter IP)."""
    h1, h2 = (h1 or "").strip().lower(), (h2 or "").strip().lower()
    if h1 == h2:
        return True
    lokal = set(_LOKAL_HOSTLAR)
    try:
        import socket
        lokal.add(socket.gethostname().lower())
        lokal.update(ip for ip in socket.gethostbyname_ex(socket.gethostname())[2])
    except Exception:
        pass
    return h1 in lokal and h2 in lokal


def _ulanish_xato_kodi(db: dict):
    """None — ulandi; aks holda MySQL errno (yoki -1)."""
    try:
        import mysql.connector
        c = mysql.connector.connect(host=db.get("host"), user=db.get("user"), password=db.get("password", ""),
                                    database=db.get("database"), port=int(db.get("port") or 3306),
                                    use_pure=True, ssl_disabled=True, connection_timeout=3)
        c.close()
        return None
    except Exception as e:
        return getattr(e, "errno", None) or -1


def _umumiyga_moslash(cfg: dict) -> None:
    """
    Natija paroli eskirgan bo'lsa — umumiy db_config.txt dagi (Registratsiya
    ishlatadigan) ulanishga o'tadi.

    analizator_config.json dagi baza faqat BIRINCHI ishga tushishda umumiy
    sozlamadan nusxalanadi. Natija Baza ustasidan OLDIN ochilgan bo'lsa, eski
    standart parol qoladi; Baza ustasi keyin tasodifiy parol qo'yadi va Natija
    «1045 Access denied» bilan bazaga ulanmay qoladi (Muslima Med monobloki,
    2026-11-29). Foydalanuvchi tasodifiy parolni bilmaydi — o'zi tuzata olmaydi.

    Faqat: ikkalasi BITTA serverga qaraydi, Natija ulanishi aynan 1045 (parol)
    beradi va umumiy sozlama haqiqatan ulanadi. Natija ataylab boshqa serverga
    sozlangan bo'lsa yoki server shunchaki o'chiq bo'lsa — hech narsa o'zgarmaydi.
    """
    try:
        db = cfg.get("database") or {}
        umumiy = _umumiy_db()
        if not umumiy or not _bir_server(db.get("host"), umumiy["host"]):
            return
        kalitlar = ("user", "password", "database", "port")
        if all(str(db.get(k)) == str(umumiy.get(k)) for k in kalitlar):
            return
        if _ulanish_xato_kodi(db) != 1045:
            return
        if _ulanish_xato_kodi(umumiy) is not None:
            return
        yangi = dict(db)
        yangi.update({k: umumiy[k] for k in kalitlar})
        cfg["database"] = yangi
        save_config(cfg)
        print(f"[baza] Natija paroli eskirgan edi (1045) — umumiy db_config.txt ga o'tildi "
              f"({umumiy['user']}@{db.get('host')})")
        try:
            import xizmat_jurnali
            xizmat_jurnali.hodisa_yoz("natija_baza", "Natija bazasi", "avto tuzatish",
                                      sabab="Natija paroli eskirgan (1045) — umumiy db_config.txt olindi",
                                      kim="avto", natija="bajarildi")
        except Exception:
            pass
    except Exception as e:
        print(f"[ma'lumot] umumiy sozlamaga moslab bo'lmadi: {e}")


# ---------------------------------------------------------------------------
# Modul yuklanganda — config o'qiladi
# ---------------------------------------------------------------------------
CONFIG = load_config()
_umumiyga_moslash(CONFIG)

# Backward-compatible: eski kodlar `from monoblok_db_config import DB_CONFIG`
# ko'rinishida ishlatadi. Bu dict — yagona obyekt sifatida saqlanadi.
_db = CONFIG.get("database", DEFAULT_CONFIG["database"])
DB_CONFIG = {
    "host": _db.get("host", "192.168.0.40"),
    "user": _db.get("user", "lims"),
    "password": _db.get("password", "azizmed2026"),
    "database": _db.get("database", "lab_tizim"),
    "port": int(_db.get("port", 3306)),
    # C-extension (_mysql_connector.pyd) "Failed raising error" beradi — barcha
    # mysql.connector consumer'lari (analizator listenerlar ham) pure-Python ishlatsin.
    # pymysql modullari (bk280, asus_lis_server) o'z config'ini aniq kalitlar bilan
    # quradi, shuning uchun bu kalitni olmaydi — ular buzilmaydi.
    "use_pure": True,
    # Yuqoridagi DB_ULANISH_KUTISH izohiga qarang: qotib qolmaslik + tezlik.
    "ssl_disabled": True,
    "connection_timeout": DB_ULANISH_KUTISH,
}

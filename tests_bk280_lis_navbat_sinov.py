# -*- coding: utf-8 -*-
"""Sinov: BK-280 LIS - takroriy so'rovga 1-urinishda javob (qabul navbati modeli), 2026-12-22.

Alomat: monoblok/ulanish yangi ochilganda LIS tez o'tadi, natijalar kelgandan keyin (yoki LIS
oynasi qayta ochilgach) analizator javobni bir necha urinishdan keyin oladi.

Ildiz (CRYSTAL Conductor.exe, Listrans IL): har sendHex yangi BeginReceive ochadi (yuborgan oyna
nusxasiga bog'langan), eskisi yopilmaydi; kelgan bo'lak ENG ESKI qabul qilgichga tushadi;
bokira qabul qilgich 1 baytdan o'ladi, boshqasi navbat oxiriga qayta osiladi; QCK^Q02/ACK^R01/DSC
bo'lsa 1 s kutib o'sha nusxa ishlovchisi chaqiriladi. Natijalardan keyin DSR natija oynasiga
tushib yo'qolardi.

Bu sinovdagi soxta analizator aynan shu qoidalar bilan ishlaydi (Listrans kabi) va haqiqiy
bk280_listener ga 127.0.0.1 da ulanadi. Jonli portga, bazaga, holat fayllariga tegmaydi.
(Haqiqiy Conductor.exe bilan stend: docs/bk280_listrans_stend/ - natijasi o'sha yerda.)

Ishga tushirish:  python tests_bk280_lis_navbat_sinov.py
"""
import os
import socket
import sys
import tempfile
import threading
import time
from collections import deque

_TMP = tempfile.mkdtemp(prefix="bk280_navbat_")
os.environ["BIO_DATA_DIR"] = os.path.join(_TMP, "data")
os.environ["BIO_LOG_DIR"] = os.path.join(_TMP, "log")
os.environ["BIO_XIZMAT_SUFFIX"] = "_sinov_navbat"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bio_protokol as bp       # noqa: E402
import bk280_listener as bl     # noqa: E402

xato = 0


def tekshir(nom, haqiqiy, kutilgan):
    global xato
    ok = haqiqiy == kutilgan
    if not ok:
        xato += 1
    print(("OK  " if ok else "XATO") + f"  {nom}: {haqiqiy!r}" + ("" if ok else f" (kutilgan {kutilgan!r})"))


USHLASH = 0.3          # analizatorning Thread.Join(1000) i - sinovni tezlatish uchun qisqa
TUNE = {"listrans_ushlash": USHLASH, "dsr_resend_after": 1.5, "dsr_resend_max": 3}
_asl_tune = bp._tune
bp._tune = lambda k, d: TUNE[k] if k in TUNE else _asl_tune(k, d)
bp.lookup_order = lambda sid: {
    "patient": {"bemor_id": 1, "fish": "Bemor " + sid[-4:], "yosh": 30, "jins": "Erkak",
                "tugilgan_sana": None, "telefon": "", "order_id": 1, "sample_id": sid, "sana_vaqt": None},
    "tests": [{"test_id": 39, "nomi": "ALT", "guruh": ""}]}
bp.retest_queue_get = lambda sid: None
bl.get_order_by_sample_id = lambda sid: None
bl._log = lambda msg: None


# ── 1. Model (soxta soat bilan) ─────────────────────────────────────────────
class Soat:
    t = 100.0

    def __call__(self):
        return self.t


s = Soat()
nb = bp.ListransNavbat(ushlash=1.0, soat=s)
a = nb.on_rx()                       # natija -> bokira qabul qilgich
nb.on_tx(b"\x06")                    # 1 baytli ACK -> o'ladi
tekshir("bokira + 1 bayt = o'ladi", nb.holat(), {"jami": 0, "bokira": 0})
q1 = nb.on_rx()                      # QRY
nb.on_tx(b"\x0bMSH|...QCK^Q02...DSR^Q03...DSC|0|\x1c\r")
tekshir("DSR ni olgan qabul qilgich ushlab turiladi (1 s)", nb.oldinda(q1), None)
s.t += 1.1
tekshir("1 s dan keyin qayta osilgan", nb.oldinda(q1), 0)
r1 = nb.on_rx()
nb.on_tx(b"\x06")                    # natija ACK'i eski (q1) ga tushadi -> q1 oxiriga
tekshir("natija ACK'i eski qabul qilgichni aylantiradi", (nb.oldinda(r1), nb.oldinda(q1)), (0, 1))
q2 = nb.on_rx()
tekshir("yangi QRY oldida 2 ta qabul qilgich", nb.oldinda(q2), 2)
nb2 = bp.ListransNavbat(soat=s)
nb2.on_tx(b"\x06")                   # qabul qilgich yo'q - bufer
x = nb2.on_rx()
tekshir("buferdagi bayt yangi bokira qabul qilgichni o'ldiradi", nb2.oldinda(x), None)


# Jonli o'chirish tugmasi: listrans_navbat = false -> target yo'q (eski usul), qayta ochmasdan
class _Tr:
    def __init__(self):
        self.navbat = bp.ListransNavbat(soat=s)

    def send(self, data):
        pass


_tr = _Tr()
_tr.navbat.on_rx()
tekshir("navbat yoqiq: target bor", bl._navbat_target(_tr.send), _tr.navbat.last_rx_id)
TUNE["listrans_navbat"] = False
tekshir("listrans_navbat=false: target yo'q (eski usul)", bl._navbat_target(_tr.send), None)
TUNE.pop("listrans_navbat")


# ── 2. Soxta analizator (CRYSTAL Listrans qoidalari) ────────────────────────
KALIT = ("QCK^Q02", "ACK^R01", "DSC")


class SoxtaAnalizator:
    def __init__(self, port):
        self.sock = socket.create_connection(("127.0.0.1", port))
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.navbat = deque()            # kutayotgan qabul qilgichlar: [oyna, sb_uzunlik]
        self.lock = threading.Lock()
        self.ishlayapti = True
        threading.Thread(target=self._oqi, daemon=True).start()

    def yubor(self, oyna, matn):
        with self.lock:                  # sendHex: Send + yangi BeginReceive (shu oynaniki)
            self.navbat.append([oyna, 0])
            self.sock.sendall(matn.encode("ascii"))

    def _oqi(self):
        while self.ishlayapti:
            try:
                b = self.sock.recv(1024)
            except OSError:
                return
            if not b:
                return
            with self.lock:
                if not self.navbat:
                    continue
                r = self.navbat.popleft()
            r[1] += len(b)
            matn = b.decode("ascii", "replace")
            if any(k in matn for k in KALIT):
                def keyin(r=r, matn=matn):
                    time.sleep(USHLASH)
                    r[0].qabul(matn)
                    with self.lock:
                        self.navbat.append(r)
                threading.Thread(target=keyin, daemon=True).start()
            elif r[1] > 1:
                with self.lock:
                    self.navbat.append(r)

    def yop(self):
        self.ishlayapti = False
        try:
            self.sock.close()
        except OSError:
            pass


class Oyna:
    def __init__(self, nom):
        self.nom, self.dsr, self.hodisa = nom, [], threading.Event()

    def qabul(self, matn):
        if "DSR^Q03" in matn:
            sid = matn.split("QRD|", 1)[1].split("|")[7] if "QRD|" in matn else "?"
            self.dsr.append(sid)
            self.hodisa.set()


VT, FS = "\x0b", "\x1c\r"


def qry(sid):
    return (f"{VT}MSH|^~\\&|BIOBASE|BK-280|||20261222120000||QRY^Q02|1|P|2.3.1||||||ASCII|||\r"
            f"QRD|20261222120000|R|D|1|||RD|{sid}|OTH|||T|\rQRF|BK-280|20261222000000|20261222120000|||RCT|COR|ALL||\r{FS}")


def ack_q03():
    return f"{VT}MSH|^~\\&|BIOBASE|BK-280|||20261222120000||ACK^Q03|1|P|2.3.1||||||ASCII|||\rMSA|AA|1|Message accepted|||0|\r{FS}"


def oru(n):
    return (f"{VT}MSH|^~\\&|BIOBASE|BK-200|||20261222120000||ORU^R01|{n}|P|2.3.1||||0||ASCII|||\r"
            f"PID|{n}||||Bemor {n}|||M\rOBR|{n}|2612229{n:05d}|{n}|BIOBASE^BK-200|N\r"
            f"OBX|0|NM|236|ALT|32.2|U/L|0~41|N|||||32.2|20261222120000||1000||\r{FS}")


def bosqich(navbat_yoqilgan: bool, yangi_oyna: bool, port: int):
    """Toza ulanish: 2 ta LIS, 8 natija, 5 ta LIS (yangi_oyna - LIS oynasi qayta ochilgan)."""
    TUNE["listrans_navbat"] = navbat_yoqilgan
    cfg = {"model": "biobase_bk", "protocol": "hl7", "connection_type": "tcp_server",
           "ip": "127.0.0.1", "port": port, "lis_port": 0, "ack_style": "byte", "encoding": "ascii"}
    bl.start_bk280_listener(cfg=cfg)
    time.sleep(1.5)
    an = SoxtaAnalizator(port)
    lis, natija = Oyna("LIS"), Oyna("natija")
    birinchi, sid_n = [], [0]

    def sora(oyna):
        sid_n[0] += 1
        sid = f"2612221{sid_n[0]:05d}"
        oyna.hodisa.clear()
        an.yubor(oyna, qry(sid))
        t = time.time()
        while time.time() - t < 6.0 and sid not in oyna.dsr:
            oyna.hodisa.wait(0.05)
            oyna.hodisa.clear()
        ok = sid in oyna.dsr
        birinchi.append(ok and time.time() - t < USHLASH + 1.0)   # qayta yuborishdan (1.5 s) oldin
        if ok:
            time.sleep(0.05)
            an.yubor(oyna, ack_q03())
            time.sleep(0.05)

    for _ in range(2):
        sora(lis)
    for n in range(1, 9):
        an.yubor(natija, oru(n))
        time.sleep(0.08)
    time.sleep(0.3)
    if yangi_oyna:
        lis = Oyna("LIS-2")
    for _ in range(5):
        sora(lis)
    an.yop()
    bl.stop_bk280_listener()
    time.sleep(1.2)
    return birinchi, len(natija.dsr)


# ── 3. Model O'CHIQ: muammo takrorlanadi (ildizning isboti) ──────────────────
b, yoqolgan = bosqich(False, False, 18391)
tekshir("model o'chiq: toza ulanishda 1-2-so'rov 1-urinishda", b[:2], [True, True])
tekshir("model o'chiq: natijalardan keyin kamida bittasi 1-urinishda O'TMAYDI", all(b[2:]), False)
tekshir("model o'chiq: DSR natija oynasiga tushgan", yoqolgan > 0, True)

# ── 4. Model YOQIQ: har so'rov 1-urinishda ───────────────────────────────────
b, yoqolgan = bosqich(True, False, 18392)
tekshir("model yoqiq: 7 ta so'rovning hammasi 1-urinishda", b, [True] * 7)
tekshir("model yoqiq: natija oynasiga DSR tushmagan", yoqolgan, 0)

b, yoqolgan = bosqich(True, True, 18393)
tekshir("model yoqiq, LIS oynasi qayta ochilgan: hammasi 1-urinishda", b, [True] * 7)
tekshir("model yoqiq, qayta ochilgan oyna: natija oynasiga DSR tushmagan", yoqolgan, 0)

print()
print("XATOLAR:", xato)
sys.stdout.flush()
os._exit(1 if xato else 0)

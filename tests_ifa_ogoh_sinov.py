"""Natija: yangi IFA ogohlantirishini (oyna, ovoz, miltillash) o'chirish belgisi — 2026-12-25.

Bazaga va haqiqiy sozlamaga tegmaydi (ProgramData vaqtinchalik).
Ishga tushirish:  py -3 tests_ifa_ogoh_sinov.py [--rasm fayl.png]
"""
import json, os, sys, tempfile, time
from datetime import datetime
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)
os.environ["ProgramData"] = tempfile.mkdtemp()
import tkinter as tk
import winsound
import monoblok_dastur as M

M._pkt.yoqilganmi = lambda k: True
M._pkt.tekshir = lambda *a: True
M.db_conn = lambda *a, **k: None
ovoz = []
winsound.MessageBeep = lambda *a: ovoz.append(1)
cls = next(v for v in vars(M).values() if isinstance(v, type) and hasattr(v, "open_immuno_window"))
cls._immuno_refresh = lambda self: None
cls._imm_auto_tick = lambda self: None
miltil = []                           # oyna fokus olsa miltillash o'zi to'xtaydi — boshlanganini yozamiz
_asl_blink = cls._immuno_blink_step
cls._immuno_blink_step = lambda self, n: (miltil.append(1) if n == 0 else None, _asl_blink(self, n))
natija = []


def t(nom, shart, izoh=""):
    natija.append(bool(shart))
    print(("[OK]  " if shart else "[XATO] ") + nom + ("" if shart else f"   {izoh}"))


root = tk.Tk()
root.geometry("400x200+50+50")


def yangi_app():
    a = cls.__new__(cls)
    a.root = root
    a.immuno_btn = tk.Button(root)
    a._immuno_seen, a._immuno_seen_day = set(), datetime.now().date()
    return a


def kel(a, oid, nom="Vitamin D"):
    """Yangi buyurtma kelgandek: haqiqiy _immuno_poll_apply."""
    a._qator = getattr(a, "_qator", []) + [{"order_id": oid, "filial_id": 1, "filial_nomi": "",
                                            "tests": [(nom, False, M.IMMUNO_SAMPLE)]}]
    a._immuno_poll_apply({"rows": a._qator})
    root.update()


a = yangi_app()
t("standart: yoqiq", a._immuno_ogoh_yoqiqmi())
kel(a, 1)
t("yoqiq: oyna ochildi, ovoz chiqdi, tugma miltillaydi",
  a._immuno_win.winfo_exists() and ovoz == [1] and miltil == [1])
t("belgi qo'yilgan", a._imm_ogoh.get() is True)
t("tugmada 🔕 yo'q", "🔕" not in a.immuno_btn.cget("text"), a.immuno_btn.cget("text"))

a._immuno_blink = True
a._imm_ogoh.set(False)
a._immuno_ogoh_bosildi()
root.update()
t("o'chirildi: tugmada 🔕, son qoldi", a.immuno_btn.cget("text").endswith("🔕") and " 1 " in a.immuno_btn.cget("text"),
  a.immuno_btn.cget("text"))
t("miltillash to'xtadi, tepadagi yozuv yopildi", not a._immuno_blink and not a._imm_banner_fr.winfo_ismapped())
t("faylga yozildi", json.load(open(a._immuno_ogoh_fayli(), encoding="utf-8")) == {"yoqiq": False})
if "--rasm" in sys.argv:
    from PIL import ImageGrab
    w = a._immuno_win
    w.attributes("-topmost", True)
    w.geometry("1200x700+20+20")       # kichik ekran (1280)
    a._imm_summary.set("25.12.2026   148 bemor   312 tahlil   27 chiqmagan   filialdan: 14   (yangilandi 07:05)")
    for _ in range(30):
        root.update(); time.sleep(.03)
    x, y = w.winfo_rootx(), w.winfo_rooty()
    ImageGrab.grab((x, y, x + w.winfo_width(), y + 220)).save(sys.argv[-1])
a._immuno_win.destroy()

b = yangi_app()                       # dastur qayta ochildi
kel(b, 2)
t("qayta ochilganda ham o'chiq: oyna ochilmadi, ovoz yo'q",
  getattr(b, "_immuno_win", None) is None and ovoz == [1] and miltil == [1])
t("yangi tahlil baribir «yangi» deb belgilandi (sariq qator)", len(b._immuno_new) == 1)
t("tugma sonni yangiladi", "⏳1" in b.immuno_btn.cget("text"), b.immuno_btn.cget("text"))
b.open_immuno_window()
root.update()
t("qo'lda ochilaveradi, belgi olib tashlangan", b._immuno_win.winfo_exists() and b._imm_ogoh.get() is False)
b._imm_ogoh.set(True)
b._immuno_ogoh_bosildi()
b._immuno_win.destroy()
kel(b, 3, "TTG")
t("qayta yoqildi: yana ochiladi", b._immuno_win.winfo_exists() and ovoz == [1, 1] and "🔕" not in b.immuno_btn.cget("text"))
open(b._immuno_ogoh_fayli(), "w").write("buzuq")
t("fayl buzilsa — yoqiq", yangi_app()._immuno_ogoh_yoqiqmi())
b._immuno_blink = False
root.destroy()
print(f"JAMI: {sum(natija)}/{len(natija)}")
sys.exit(0 if natija and all(natija) else 1)

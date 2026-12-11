# -*- coding: utf-8 -*-
"""Analizator oynalarida ID/ism qidiruvi va saralash (2026-12-11).
Baza va haqiqiy analizator fayllariga TEGMAYDI.   python tests_royxat_qidiruv_sinov.py"""
import os
import sys
import tempfile
import time

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
VAQT = tempfile.mkdtemp()
os.environ["ProgramData"] = VAQT
import tkinter as tk  # noqa: E402
import biochemistry_window as B  # noqa: E402
import hematology_window as H  # noqa: E402
import royxat_qidiruv as Q  # noqa: E402
import urine_window as U  # noqa: E402

jami = xato = 0


def tek(nom, shart, izoh=""):
    global jami, xato
    jami += 1
    xato += 0 if shart else 1
    print(("[OK]   " if shart else "[XATO] ") + nom + (f"   → {izoh}" if izoh and not shart else ""))


# ── 1. Moslik qoidasi ────────────────────────────────────────────────────────
Z = "Ziyayev Gofur"
tek("ID bo'lagi", Q.mos("8188", Z, ("250101128188",)))
tek("ID bo'sh joy bilan", Q.mos(" 250101 128188 ", Z, ("250101128188",)))
tek("begona ID chiqmaydi", not Q.mos("8189", Z, ("250101128188",)))
tek("bosh harf", Q.mos("z", Z) and Q.mos("g", Z))
tek("bosh harf so'z o'rtasidan chiqmaydi", not Q.mos("y", Z))
tek("apostrof farqsiz", Q.mos("g'ofur", Z) and Q.mos("gofur", "Ziyayev G'ofur"))
tek("kirillcha yozsa ham", Q.mos("Зияев", "Ziyaev Gofur"))
tek("ism-familiya almashsa ham", Q.mos("gofur ziyayev", Z))
tek("Ziyoyev G'ofir — aniq emas, lekin o'xshash", not Q.mos("Ziyoyev G'ofir", Z) and Q.oxshash("Ziyoyev G'ofir", Z))
tek("yarim yozilgani ham o'xshash", Q.oxshash("ziyoy", Z))
tek("begona ism o'xshamaydi", not Q.oxshash("Ziyoyev G'ofir", "Jorayev Sinov"))
tek("ID xato yozilsa o'xshash ism chiqmaydi", not Q.oxshash("250101128189", Z))

# ── 2. Bioximiya oynasi ──────────────────────────────────────────────────────
root = tk.Tk()
root.withdraw()
B.DB_AVAILABLE = False
B.critical_alert = None
B.load_db_names = lambda *a, **k: None
U.get_patient_name_from_db = lambda sid: ODAM.get(sid, "")
ODAM = {"250101128188": "Ziyayev Gofur", "250101128246": "Ilmurodov Sinov",
        "250101226990": "Boronova Sinov", "250101128199": "Abdullayev Sinov"}
bugun = time.strftime("%Y%m%d")
bio = os.path.join(VAQT, "bio")
os.makedirs(bio)
B.BK280_RAW_PATHS = [bio]


def bio_fayl(sid, soat):
    with open(os.path.join(bio, f"bk280_raw_{bugun}_{soat}00.txt"), "w", encoding="utf-8") as f:
        f.write(f"MSH|^~\\&|BIOBASE|BK-200|||{bugun}{soat}20||ORU^R01|1|P|2.3.1||||0||ASCII|||\r"
                f"PID|1||||{ODAM[sid]}|||M|||||||||||||||||||||||\r"
                f"OBR|1|{sid}|1|BIOBASE^BK-200|N|{bugun}{soat}20|{bugun}{soat}20||||||||serum|1000|\r"
                f"OBX|0|NM|313|MOCHEVINA|5.58|mmol/L|1.7~8.3|N|||||5.58|{bugun}{soat}20||1000||\r")


for sid, soat in zip(ODAM, ("0909", "1230", "1024", "1153")):
    bio_fayl(sid, soat)
w = B.open_window(root)
w.withdraw()


def barcha(w, tur):
    for c in w.winfo_children():
        if isinstance(c, tur):
            yield c
        yield from barcha(c, tur)


def tree_top(w):
    return next(t for t in barcha(w, tk.ttk.Treeview) if hasattr(t, "_royxat_qidiruv"))


def idlar(t, ustun="Sample ID"):
    return [t.set(i, ustun) for i in t.get_children()]


def yoz(q, matn):
    q.var.set(matn)
    oxir = time.time() + 0.5
    while time.time() < oxir:
        root.update()
        time.sleep(0.02)


t = tree_top(w)
q = t._royxat_qidiruv
asl = idlar(t)
tek("bio: 4 bemor", len(asl) == 4, asl)
yoz(q, "188")
tek("bio: ID bilan topildi", idlar(t) == ["250101128188"], idlar(t))
yoz(q, "Ziyoyev G'ofir")
tek("bio: xato yozilgan ism bilan topildi", idlar(t) == ["250101128188"], idlar(t))
tek("bio: «o'xshash» deb aytadi", "o'xshash" in str(q.holat.cget("text")))
q._birinchisini_tanla()
root.update()
tek("bio: Enter tanlaydi", [t.set(i, "Sample ID") for i in t.selection()] == ["250101128188"])
yoz(q, "ilmurodov")
tek("bio: yashirilgan bemor tanlangan qolmaydi", not t.selection())
yoz(q, "yoqodam")
tek("bio: topilmasa aytadi", not idlar(t) and "Topilmadi" in str(q.holat.cget("text")))
tek("bio: signal uchun hamma bemor ko'rinadi", len(Q.hamma_qatorlar(t)) == 4)
yoz(q, "")
tek("bio: tozalansa asl tartib", idlar(t) == asl, idlar(t))
q.saralash("F.I.SH")
tek("bio: familiya A→Z", [x[:1] for x in idlar(t, "F.I.SH")] == list("ABIZ"), idlar(t, "F.I.SH"))
q.saralash("F.I.SH")
tek("bio: familiya Z→A", [x[:1] for x in idlar(t, "F.I.SH")] == list("ZIBA"))
q.saralash("F.I.SH")
tek("bio: uchinchi bosish — asl tartib", idlar(t) == asl)
q.saralash("Sample ID")
tek("bio: ID bo'yicha", idlar(t) == sorted(asl))

# Qidiruv yozilgan paytda «Yangilash» va yangi natija
yoz(q, "gofur")
yangila = next(b for b in barcha(w, tk.ttk.Button) if "Yangilash" in str(b.cget("text")))
ODAM["250101128300"] = "Gofurov Anvar"
bio_fayl("250101128300", "1300")
yangila.invoke()
root.update()
tek("bio: yangilansa qidiruv saqlanadi", idlar(t) == ["250101128188", "250101128300"], idlar(t))
yoz(q, "")
tek("bio: yangilangach takror qator yo'q", sorted(idlar(t)) == sorted(ODAM), idlar(t))
w.destroy()
root.update()

# ── 3. Siydik oynasi (qator kaliti = fayl nomi, takrorlansa TclError berardi) ─
siy = os.path.join(VAQT, "siy")
os.makedirs(siy)
U.URIT_RAW_PATH = siy
for n, (sid, soat) in enumerate(zip(ODAM, ("090714", "101500", "112000", "120100"))):
    with open(os.path.join(siy, f"urit_raw_{bugun}_{soat}.txt"), "w", encoding="utf-8") as f:
        f.write(f"NO.0000{n + 31}\nID:{sid}\nLEU  -\nKET  -\nNIT  -\nURO  Normal\nBIL  -\nPRO  -\n"
                f"GLU  -\nSG   1.020\nBLD  -\nPH   6.0\n")
w = U.open_window(root)
w.withdraw()
t = tree_top(w)
q = t._royxat_qidiruv
tek("siydik: 4 namuna", len(idlar(t)) == 4, idlar(t))
yoz(q, "990")
tek("siydik: ID bilan", idlar(t) == ["250101226990"], idlar(t))
yoz(q, "z")
tek("siydik: bosh harf bilan", idlar(t) == ["250101128188"], idlar(t))
yangila = next(b for b in barcha(w, tk.ttk.Button) if "Yangilash" in str(b.cget("text")))
try:
    yangila.invoke()
    tek("siydik: qidiruv paytida yangilash yiqilmaydi", idlar(t) == ["250101128188"], idlar(t))
except tk.TclError as e:
    tek("siydik: qidiruv paytida yangilash yiqilmaydi", False, str(e))
yoz(q, "")
q.saralash("F.I.SH")
tek("siydik: familiya bo'yicha", [x[:1] for x in idlar(t, "F.I.SH")] == list("ABIZ"), idlar(t, "F.I.SH"))
w.destroy()
root.update()

# ── 4. Gematologiya (qidiruvi avvaldan bor — yangi qoida bilan) ───────────────
tr = tk.ttk.Treeview(root, columns=("a", "b", "c", "d", "e", "f", "g"))
pd = {s: {"name": n, "sample_id": s, "time": "11.12.2026 09:00", "age": "30", "gender": "Erkak"}
      for s, n in ODAM.items()}


def gem(matn):
    H.populate_patient_tree(tr, pd, {"text": matn, "gender": "Hammasi"}, None)
    return [tr.item(i, "values")[1] for i in tr.get_children()]


tek("gemat: ID", gem("8188") == ["250101128188"])
tek("gemat: bosh harf", gem("z") == ["250101128188"])
tek("gemat: o'xshash ism", gem("Ziyoyev") == ["250101128188"], gem("Ziyoyev"))
tek("gemat: bo'sh qidiruv — hammasi", len(gem("")) == len(ODAM))
tek("gemat: topilmasa bo'sh", gem("yoqodam") == [])

root.destroy()
print(f"\nJami {jami}, xato {xato}")
sys.exit(1 if xato else 0)

# -*- coding: utf-8 -*-
"""
Hardware fingerprint — har bir kompyuter uchun barqaror, noyob ID.

Asos: Windows MachineGuid + Protsessor ID + Anakart seriyasi.
  - Barqaror: qayta yuklanganda o'zgarmaydi.
  - Noyob: boshqa kompyuterga (disk/Windows ko'chirilsa ham protsessor boshqa) o'tsa o'zgaradi.
  - Windows qayta o'rnatilsa MachineGuid o'zgaradi → yangi litsenziya kerak (atayin shunday).

Natija: 24 belgili HEX (masalan: 8BF2F0A35AECA930BBFB5F88).
"""

import os
import sys
import uuid
import hashlib
import subprocess

try:
    import winreg
except ImportError:
    winreg = None

# "Chaqaloq" qiymatlar — ishonchsiz, hisobga olinmaydi
_AXLAT = {
    "", "none", "null", "default string", "to be filled by o.e.m.",
    "system serial number", "0", "00000000", "unknown", "not specified",
    "system manufacturer", "n/a", "filled by oem",
}


def _ps(buyruq: str) -> str:
    """PowerShell orqali bitta qiymat olish (xato bo'lsa bo'sh)."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", buyruq],
            capture_output=True, text=True, timeout=10,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return (out.stdout or "").strip()
    except Exception:
        return ""


def _toza(qiymat: str) -> str:
    q = (qiymat or "").strip()
    return "" if q.lower() in _AXLAT else q


def _machine_guid() -> str:
    """Windows o'rnatish GUID — eng barqaror identifikator."""
    if winreg is not None:
        try:
            k = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
            )
            val, _ = winreg.QueryValueEx(k, "MachineGuid")
            winreg.CloseKey(k)
            return _toza(val)
        except Exception:
            pass
    return _toza(_ps(r"(Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Cryptography').MachineGuid"))


# ── TEZLIK (2026-12-03, o'lchandi) ──────────────────────────────────────────
# PowerShell + Get-CimInstance HAR dastur ochilishida ~1,35 s olardi (Natija,
# Registratsiya...). Xuddi shu WMI qiymatlarini `wmic` 0,14 s da beradi.
# LEKIN ID bir belgi ham o'zgarmasligi SHART (aks holda mijoz litsenziyasi
# «boshqa kompyuter» bo'lib qoladi). Shuning uchun:
#   • har kompyuterda BIRINCHI marta ikkala usul ham so'raladi; qiymatlar
#     harfma-harf teng bo'lsa — ularning xeshi «tasdiq» faylga yoziladi;
#   • keyingi safar wmic qiymatlari xeshi tasdiqqa teng bo'lsagina wmic
#     ishlatiladi, aks holda (temir almashgan, wmic yo'q — Windows 11 24H2,
#     ko'p protsessor, g'alati belgi...) — eski PowerShell yo'li.
# Himoya kuchsizlanmaydi: qiymatlar har safar SHU kompyuterdan jonli
# o'qiladi; tasdiq fayli faqat «qaysi usul bilan o'qish»ni hal qiladi
# (boshqa kompyuterga ko'chirilsa xesh mos kelmaydi → PowerShell).
_PS_CPU = "(Get-CimInstance Win32_Processor).ProcessorId"
_PS_BB = "(Get-CimInstance Win32_BaseBoard).SerialNumber"


def _wmic(sinf: str, xossa: str):
    """wmic orqali BITTA qiymat; ishonchsiz bo'lsa None (→ PowerShell)."""
    try:
        out = subprocess.run(
            ["wmic", sinf, "get", xossa, "/value"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception:
        return None
    boshi = xossa.lower() + "="
    qiymatlar = [q.strip()[len(boshi):].strip()
                 for q in (out.stdout or "").splitlines()
                 if q.strip().lower().startswith(boshi)]
    if len(qiymatlar) != 1:           # yo'q yoki bir nechta (ko'p protsessor)
        return None
    q = qiymatlar[0]
    if not q or not all(32 <= ord(c) < 127 for c in q):
        return None
    return q


def _tasdiq_yoli() -> str:
    pd = os.environ.get("ProgramData") or r"C:\ProgramData"
    return os.path.join(pd, "AzizMedLine", "mid_tez.txt")


def _tasdiq_xesh(cpu: str, bb: str) -> str:
    return hashlib.sha256(("AZIZMED-WMIC::" + cpu + "||" + bb).encode("utf-8")).hexdigest()


def _tasdiqlanganmi(cpu: str, bb: str) -> bool:
    try:
        with open(_tasdiq_yoli(), "r", encoding="utf-8") as f:
            return f.read().strip() == _tasdiq_xesh(cpu, bb)
    except Exception:
        return False


def _tasdiq_yoz(cpu: str, bb: str):
    try:
        yol = _tasdiq_yoli()
        os.makedirs(os.path.dirname(yol), exist_ok=True)
        vaqtincha = f"{yol}.{os.getpid()}.tmp"
        with open(vaqtincha, "w", encoding="utf-8") as f:
            f.write(_tasdiq_xesh(cpu, bb))
        os.replace(vaqtincha, yol)
    except Exception:
        pass


_KESH_QISM = None


def _temir_qismlari():
    """(ProcessorId, BaseBoard seriyasi) — PowerShell bilan AYNAN bir xil satrlar."""
    global _KESH_QISM
    if _KESH_QISM is not None:
        return _KESH_QISM
    cpu, bb = _wmic("cpu", "ProcessorId"), _wmic("baseboard", "SerialNumber")
    if cpu is not None and bb is not None and _tasdiqlanganmi(cpu, bb):
        _KESH_QISM = (cpu, bb)
        return _KESH_QISM
    natija = (_ps(_PS_CPU), _ps(_PS_BB))
    if cpu is not None and bb is not None and (cpu, bb) == natija:
        _tasdiq_yoz(cpu, bb)          # keyingi safardan tez yo'l
    _KESH_QISM = natija
    return _KESH_QISM


def _processor_id() -> str:
    return _toza(_temir_qismlari()[0])


def _baseboard_serial() -> str:
    return _toza(_temir_qismlari()[1])


def tafsilot() -> dict:
    """Yig'ilgan hardware qismlari (debug/ko'rsatish uchun)."""
    return {
        "machine_guid": _machine_guid(),
        "processor_id": _processor_id(),
        "baseboard": _baseboard_serial(),
    }


_KESH_ID = None


def mashina_id() -> str:
    """
    24 belgili HEX hardware fingerprint (sessiyada bir marta hisoblanadi — memoized).

    MachineGuid + ProcessorId + Baseboard birlashtiriladi.
    Hech bo'lmaganda bittasi bo'lsa barqaror ID chiqadi; hech narsa topilmasa
    (juda kam holat) MAC-manzilga tushadi.
    """
    global _KESH_ID
    if _KESH_ID:
        return _KESH_ID
    qismlar = [p for p in (_machine_guid(), _processor_id(), _baseboard_serial()) if p]
    if not qismlar:
        # Oxirgi chora — MAC manzil (kamroq barqaror, lekin hech bo'lmaganda biror narsa)
        qismlar = [f"MAC:{uuid.getnode():012X}"]
    xom = "||".join(sorted(qismlar))
    digest = hashlib.sha256(("AZIZMED-HW::" + xom).encode("utf-8")).hexdigest()
    _KESH_ID = digest[:24].upper()
    return _KESH_ID


_KESH_TEMIR = None
# Ishlab chiqaruvchi qoldirgan «soxta» seriyalar: ko'p kompyuterda BIR XIL — temir ID
# uchun yaroqsiz (aks holda boshqa mijozga demo noto'g'ri rad etilardi)
_SOXTA_SERIYA = {"123456789", "1234567890", "12345678", "base board serial number",
                 "default string", "none", "invalid", "oem", "o.e.m."}


def temir_id() -> str:
    """Faqat temir (protsessor + ona plata seriyasi), MachineGuid siz — Windows qayta
    o'rnatilsa ham O'ZGARMAYDI. Bir kompyuterga bir marta demo berish uchun (VPS).

    Protsessor ID bir xil modelda BIR XIL, shuning uchun ona plata seriyasi ishonchli
    bo'lmasa "" qaytadi: VPS bunda faqat mashina_id ga tayanadi. Demo noto'g'ri berilishi
    (Windows qayta o'rnatilgan oflayn holat) begona mijozga rad etishdan yaxshiroq."""
    global _KESH_TEMIR
    if _KESH_TEMIR is not None:
        return _KESH_TEMIR
    seriya = _baseboard_serial()
    if not seriya or seriya.lower() in _SOXTA_SERIYA or len(set(seriya)) < 3:
        _KESH_TEMIR = ""
        return _KESH_TEMIR
    xom = "TEMIR::" + _processor_id() + "||" + seriya
    _KESH_TEMIR = hashlib.sha256(xom.encode("utf-8")).hexdigest()[:24].upper()
    return _KESH_TEMIR


if __name__ == "__main__":
    print("Machine ID :", mashina_id())
    print("Tafsilot   :")
    for k, v in tafsilot().items():
        print(f"   {k:14s}= {v or '(topilmadi)'}")

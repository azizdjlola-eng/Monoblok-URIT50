# BK-280 LIS stendi: haqiqiy CRYSTAL `Listrans` bilan (22.12.2026)

Analizator dasturining o'z sinfi (`CRYSTAL.Listrans`, Conductor.exe) lokal `bk280_listener` ga
ulanadi. Shu bilan LIS javobi qaysi oynaga (LIS / natija) tushishi o'lchanadi.

Tayyorlash (Conductor.exe 32-bit, .NET 4):
1. Bo'sh papkaga `Conductor.exe`, `Conductor.exe.config` (nomi `Bench.exe.config` qilib) va `bin\` ni
   `...\Program Files\BIOBASE BK-280\` dan nusxalang. Bu fayllar repoga QO'SHILMAYDI.
2. `Bench.cs`, `BenchMain.cs` ni o'sha papkaga qo'yib:
   `C:\Windows\Microsoft.NET\Framework\v4.0.30319\csc.exe -platform:x86 -out:Bench.exe -r:Conductor.exe Bench.cs BenchMain.cs`
3. Server: `python lis_test_server.py <repo papkasi> 18188 "{}"` (baza o'rniga soxta buyurtma,
   jonli portga tegmaydi). `"{\"listrans_navbat\": false}"` - eski xulq.
4. `Bench.exe 18188 <natijalar> <so'rovlar> <turlar> [new]` (`new` - har turda LIS oynasi qayta ochiladi).

Natija (22.12.2026, 8 natija / 5 so'rov / 3 tur):

| | 1-urinishda | kech (qayta yuborish) | umuman yo'q | DSR natija oynasiga |
|---|---|---|---|---|
| eski kod | 10/15 | 5 | 0 | 12 |
| eski kod, LIS oynasi qayta ochilgan | 4/12 | 1 | 7 | 17 |
| model bilan | 15/15 | 0 | 0 | 0 |
| model bilan, oyna qayta ochilgan | 12/12 | 0 | 0 | 0 |
| model bilan, 10 tur x 6 so'rov, 120 natija | 60/60 | 0 | 0 | 0 |

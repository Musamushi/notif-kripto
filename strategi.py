"""Strategi tambahan untuk pantau.py. Semua ambang berasal dari uji data harian 2011-2026 (diuji ulang 2 Jan 2027): BTC 4 siklus,
dan 50 koin terbesar di tiap dasar pasar TERMASUK yang kemudian mati, bukan hanya koin yang dipantau.

- TANGGA BELI: BTC ditutup di bawah harga beli rata-rata semua pemegangnya (MVRV < 1, data CoinMetrics) = tahap 1, lalu satu
  tahap lagi tiap 30 hari selama masih di bawah. Rata-rata harga koin pada tanggal-tanggal itu disebut MODAL.
- TANGGA JUAL: 30% + 30% di dua harga, lalu 10% + 10% + 10% + semua sisanya pada 9/12/15/18 bulan sesudah halving BTC.
  Altcoin: 2x dan 3x modal. BTC: 1,80x dan 2,22x harga beli rata-rata pemegang.
- Koin di luar 100 besar CoinMarketCap (misalnya NXPC, peringkat 510) tidak diberi tangga: ujinya hanya mencakup 50 koin terbesar.
- PASAR ANJLOK: BTC turun >= 40% dari harga tertinggi 12 bulan (pulih bila kembali di atas -35%).
- Kasus khusus koin: turun >= 25% lebih dalam dari BTC dalam 7 hari + volume >= 2x (XRP-SEC 2020, SOL-FTX 2022).
- Sell the news: kalender acara, H-7 bila harga sudah naik >= 30% dalam 60 hari.
- Kesehatan jaringan bulanan: penggunaan (TVL DefiLlama dalam jumlah koin) turun >= 30% dalam 12 bulan.
- Ringkasan mingguan: Senin pagi WIB.

Sengaja DIBUANG karena gagal di uji ulang, jangan dipasang lagi tanpa bukti baru:
- perkiraan puncak BTC dari rumus dasar->puncak: meleset +101% (2021) dan +59% (2025), jadi tidak pernah memberi sinyal jual;
- JUAL KUAT / zona mahal: dari 8 kejadian yang benar-benar terpisah hanya 4 yang turun dalam 90 hari;
- BELI UTAMA di -88% dari puncak: hasil akhirnya kalah dari beli bertahap (median 2,2x & 1,5x modal lawan 3,1x & 2,0x di siklus
  2018 & 2022) dan di dasar Des 2026 tidak terpicu sama sekali untuk ETH, XRP, LTC, XLM, SOL;
- euforia volume: 47% turun, sama dengan lempar koin.

pantau.py memanggil pasang() sekali, siapkan() sebelum laporan Low/Peak, lalu jalankan() sesudahnya.
"""
import calendar
import html
import json
import re
from datetime import date, datetime, timedelta

P = None  # modul pantau; diisi pasang()

# ---------------------------------------------------------------- Pengaturan
HALVING = [date(2020, 5, 11), date(2024, 4, 20), date(2028, 4, 15)]   # yang terakhir perkiraan: betulkan bila sudah pasti
AKHIR_JUAL = 21                  # bulan sesudah halving: masa jual selesai, tangga baru dimulai dari nol
JEDA_TAHAP = 30                  # hari antar tahap beli
TANGGA_ALT = (2.0, 3.0)          # x modal
TANGGA_BTC = (1.80, 2.22)        # x harga beli rata-rata pemegang = 65% & 80% dari MVRV tertinggi siklus lalu (2,78)
CICILAN = (9, 12, 15, 18)        # bulan sesudah halving: 10%, 10%, 10%, semua sisa
PERINGKAT_MAKS = 100             # dicatat sekali per musim, jadi koin yang turun peringkat sesudah dibeli tetap dapat sinyal jual

# Hasil uji, dipakai di pesan. Altcoin: 98 koin besar di 2 siklus terakhir (dasar 2018 dan 2022).
TURUN_ALT, TURUN_BTC = -0.52, -0.19   # titik terendah dibanding modal: median (altcoin 25-75%: -67% s/d -39%; BTC -34% s/d -19%)
SESUDAH_ALT = (                  # sesudah jual tahap 1 dan 2
    {"naik": 3.0, "peluang": 50, "balik": 1.0, "tahan": -0.59},
    {"naik": 5.0, "peluang": 60, "balik": 1.5, "tahan": -0.71})
SESUDAH_BTC = (
    {"naik": (0.41, 1.60), "turun": (-0.35, -0.78), "kasus": "3 dari 3 siklus"},
    {"naik": (0.12, 0.69), "turun": (-0.62, -0.82), "kasus": "2 dari 3 siklus"})
PELUANG_TERCAPAI = ("Altcoin besar yang sampai ke Jual 30%: 92% (siklus 2018), 67% (siklus 2022)",
                    "Altcoin besar yang sampai ke Jual 30% lagi: 92% (siklus 2018), 51% (siklus 2022)")
KALAH_DARI_BTC = "Hanya 6-20% altcoin besar yang akhirnya naik lebih tinggi dari BTC (3 siklus lalu)"
BUKAN_SARAN = "Hasil uji data lama, bukan jaminan dan bukan saran keuangan."
CATATAN_TABEL = ("Modal = rata-rata harga pada tanggal tahap beli, bukan harga beli Anda. "
                 "Uji data lama, bukan jaminan, bukan saran keuangan.")

ANJLOK_MULAI, ANJLOK_PULIH = -0.40, -0.35
KASUS_SELISIH, KASUS_VOLUME = 0.25, 2.0
SELL_NEWS_NAIK = 0.30
JEDA_ULANG_HARI = 30
JARINGAN_TURUN = -0.30
HIJAU, MERAH, ABU = "#16a34a", "#dc2626", "#475569"
# Nama jaringan di DefiLlama. XRP sengaja ditulis manual: simbol XRP di DefiLlama menunjuk "XRPL EVM".
RANTAI = {"ETH": "Ethereum", "SOL": "Solana", "ADA": "Cardano", "XRP": "XRPL", "XLM": "Stellar"}
TANPA_RANTAI = {"BTC", "LTC"}    # TVL DeFi tidak mencerminkan penggunaan koin ini
KATA_BURUK = re.compile(r"lawsuit|\bsue[sd]?\b|SEC (charges|sues)|\bcharged\b|\bhack|exploit|drain|stolen|delist|"
                        r"bankrupt|insolven|halt(s|ed)? (withdraw|trading|network|block)|outage|fraud|collapse", re.I)
ACARA_AWAL = [
    {"tanggal": "2026-10-31", "koin": "SOL", "nama": "Upgrade Alpenglow (Agave 4.3)", "perkiraan": True},
    {"tanggal": "2026-12-10", "koin": "ETH", "nama": "Upgrade Glamsterdam", "perkiraan": True},
    {"tanggal": "2027-01-31", "koin": "ADA", "nama": "Hard fork Dijkstra", "perkiraan": True},
    {"tanggal": "2027-07-28", "koin": "LTC", "nama": "Halving LTC", "perkiraan": True},
    {"tanggal": "2028-04-17", "koin": "BTC", "nama": "Halving BTC", "perkiraan": True},
]

TANGGA = {}   # sym -> hasil hitung_tangga() untuk run ini
ALASAN = {}   # sym -> mengapa koin itu tidak punya tangga
HARIAN = {}   # sym -> [(datetime, close)] 365 hari, bila sudah diambil di run ini


def pasang(modul_pantau):
    global P
    P = modul_pantau


def berkas_acara():
    return P.FOLDER_DATA / "acara.json"


# ---------------------------------------------------------------- Tangga beli & jual
def bulan_sesudah(tgl, bulan):
    return tgl + timedelta(days=round(bulan * 30.44))


def musim(hari):
    """(awal musim, halving berikutnya). Satu musim = beli di masa jatuh, jual sesudah halving berikutnya."""
    h = list(HALVING)
    while bulan_sesudah(h[-1], AKHIR_JUAL) <= hari:
        h.append(h[-1] + timedelta(days=1461))       # belum ditulis di HALVING: perkirakan 4 tahun kemudian
    i = max(j for j, x in enumerate(h) if bulan_sesudah(x, AKHIR_JUAL) <= hari)
    return bulan_sesudah(h[i], AKHIR_JUAL), h[i + 1]


def ambil_peringkat(id_koin):
    """Peringkat nilai pasar di CoinMarketCap."""
    return int(P.ambil_json(f"{P.CMC}/v3/cryptocurrency/detail/lite?id={id_koin}")["data"]["statistics"]["rank"])


def tahap_beli(seri, sudah, sampai):
    """Tanggal tahap beli (iso): hari pertama MVRV < 1, lalu tiap >= JEDA_TAHAP hari selama MVRV masih < 1.
    `sudah` hanya dilanjutkan, tidak dihitung ulang, supaya revisi data tidak menggeser tahap yang sudah dikirim."""
    hasil = list(sudah)
    for t in sorted(seri):
        if t < sampai and seri[t] < 1 and (
                not hasil or (date.fromisoformat(t) - date.fromisoformat(hasil[-1])).days >= JEDA_TAHAP):
            hasil.append(t)
    return hasil


def ambil_mvrv(awal):
    """{tanggal: MVRV BTC} = nilai pasar dibagi harga beli rata-rata semua pemegang (CoinMetrics, tanpa kunci)."""
    j = P.ambil_json("https://community-api.coinmetrics.io/v4/timeseries/asset-metrics?assets=btc&metrics=CapMVRVCur"
                     f"&frequency=1d&page_size=10000&start_time={awal.isoformat()}")
    return {x["time"][:10]: float(x["CapMVRVCur"]) for x in j["data"] if x.get("CapMVRVCur")}


def tutup_pada(sym, koin, tgl, sekarang):
    """Harga tutup koin pada tanggal (iso) itu; 0 bila koin belum diperdagangkan."""
    for t, c in harian(sym, koin, sekarang):
        if t.date().isoformat() == tgl:
            return c
    k = koin.get(sym) or P.KOIN_AWAL[sym]
    akhir = calendar.timegm((date.fromisoformat(tgl) + timedelta(days=1)).timetuple())
    return next((q["quote"]["close"] for q in P.ambil_candle(k["id"], akhir) if q["timeOpen"][:10] == tgl), 0)


def perbarui_tangga(koin, st, daftar, sekarang):
    """Perbarui harga beli rata-rata pemegang BTC (sekali sehari), tahap beli, dan harga koin di tiap tahap."""
    awal, halving = musim(sekarang.date())
    tg = st.get("tangga")
    if not tg or tg["awal"] != awal.isoformat():
        tg = st["tangga"] = {"awal": awal.isoformat(), "tahap": [], "jual": {}, "cicilan": 0, "peringkat": {}}
    kemarin = (sekarang.date() - timedelta(days=1)).isoformat()
    if tg.get("mvrv_hari", "") < kemarin and tg.get("mvrv_dicoba", "") < (sekarang - timedelta(hours=1)).isoformat():
        tg["mvrv_dicoba"] = sekarang.isoformat()
        try:
            seri = ambil_mvrv(awal)
            akhir = max(seri)
            btc = tutup_pada("BTC", koin, akhir, sekarang)
            if not btc:
                raise ValueError(f"harga BTC {akhir} belum ada")
            tg.update(mvrv_hari=akhir, pemegang=btc / seri[akhir])
            sudah = [t["tgl"] for t in tg["tahap"]]
            tg["tahap"] += [{"tgl": t, "harga": {}} for t in tahap_beli(seri, sudah, halving.isoformat())[len(sudah):]]
        except Exception as e:
            print(f"[!] Harga beli rata-rata pemegang BTC gagal: {e}")
    for t in tg["tahap"]:
        for sym in daftar:
            if sym not in t["harga"]:
                try:
                    t["harga"][sym] = tutup_pada(sym, koin, t["tgl"], sekarang)
                except Exception as e:
                    print(f"[!] Harga {sym} {t['tgl']} gagal: {e}")
    for sym, k in koin.items():
        if sym not in tg["peringkat"]:
            try:
                tg["peringkat"][sym] = ambil_peringkat(k["id"])
            except Exception as e:
                print(f"[!] Peringkat {sym} gagal: {e}")
    return tg


def hitung_tangga(sym, tg, halving):
    """(anak tangga satu koin, None) atau (None, alasan koin itu belum / tidak diberi tangga)."""
    pr = tg["peringkat"].get(sym)
    if pr is None or pr > PERINGKAT_MAKS:
        return None, f"koin terlalu kecil (peringkat {pr})" if pr else "peringkat belum diketahui"
    h = [t["harga"][sym] for t in tg["tahap"] if t["harga"].get(sym)]
    if not h or (sym == "BTC" and not tg.get("pemegang")):
        return None, "menunggu tahap beli"
    modal = len(h) / sum(1 / x for x in h)      # uang sama besar di tiap tahap = rata-rata harmonik
    btc = sym == "BTC"
    return {"modal": modal, "tahap": len(h), "turun": modal * (1 + (TURUN_BTC if btc else TURUN_ALT)),
            "jual": [tg["pemegang"] * x for x in TANGGA_BTC] if btc else [modal * x for x in TANGGA_ALT],
            "sudah": tg["jual"].setdefault(sym, []), "jadwal": [bulan_sesudah(halving, b) for b in CICILAN]}, None


def keterangan_tangga(sym, harga):
    """Baris tambahan untuk laporan Low/Peak lama: anak tangga jual berikutnya."""
    a = TANGGA.get(sym)
    sisa = [x for i, x in enumerate(a["jual"]) if i not in a["sudah"]] if a else []
    if not sisa:
        return ""
    jarak = "sudah tercapai" if harga >= sisa[0] else f"{(sisa[0] / harga - 1) * 100:+.0f}%"
    return f"\n🪜 Jual 30% di {P.usd_idr(sisa[0])} ({jarak})"


# ---------------------------------------------------------------- Data harian
def ambil_metrik(id_koin, sekarang):
    """Ringkasan candle harian ±400 hari: Mayer, volume, kenaikan, tertinggi 12 bulan."""
    q = P.ambil_candle(id_koin, int(sekarang.timestamp()))
    baris = [(date.fromisoformat(x["timeOpen"][:10]), x["quote"]["high"], x["quote"]["close"],
              x["quote"].get("volume") or 0) for x in q]
    baris = [b for b in baris if b[0] < sekarang.date()]   # hanya hari yang sudah selesai
    c = [b[2] for b in baris]; v = [b[3] for b in baris]; n = len(c)

    def naik(h):
        return c[-1] / c[-1 - h] - 1 if n > h else None

    vol_lalu = sum(v[-97:-7]) / 90 if n >= 97 else 0
    metrik = {"hari": baris[-1][0].isoformat(), "tutup": c[-1],
              "mayer": c[-1] / (sum(c[-200:]) / 200) if n >= 200 else None,
              "naik7": naik(7), "naik60": naik(60), "vol7_90": sum(v[-7:]) / 7 / vol_lalu if vol_lalu else None,
              "tinggi12": max(b[1] for b in baris[-365:]), "tutup365": c[-366] if n > 365 else None}
    return metrik, [(datetime(b[0].year, b[0].month, b[0].day), b[2]) for b in baris[-365:]]


def harian(sym, koin, sekarang):
    if sym not in HARIAN:
        k = koin.get(sym) or P.KOIN_AWAL.get(sym)
        HARIAN[sym] = P.ambil_harian(k["id"], sekarang) if k else []
    return HARIAN[sym]


def siapkan(koin, harga, riwayat, status, sekarang):
    """Perbarui ringkasan harian (sekali sehari) dan hitung tangga semua koin untuk run ini."""
    st = status.setdefault("strategi", {})
    for lama in ("zona", "mahal"):                             # sisa versi sebelum Jan 2027
        st.pop(lama, None)
    st.get("anjlok", {}).pop("beli", None)
    daftar = list(koin) + ([] if "BTC" in koin else ["BTC"])   # BTC selalu dibutuhkan (pasar anjlok, tahap beli)
    kemarin = (sekarang.date() - timedelta(days=1)).isoformat()
    metrik = st.setdefault("metrik", {})
    for sym in list(metrik):
        if sym not in daftar:
            metrik.pop(sym)
    kurang = st.get("metrik_hari", "") < kemarin or any(s not in metrik for s in daftar)
    if kurang and st.get("metrik_dicoba", "") < (sekarang - timedelta(hours=1)).isoformat():
        st["metrik_dicoba"] = sekarang.isoformat()
        for sym in daftar:
            k = koin.get(sym) or P.KOIN_AWAL.get(sym)
            try:
                metrik[sym], HARIAN[sym] = ambil_metrik(k["id"], sekarang)
            except Exception as e:
                print(f"[!] Data harian {sym} gagal: {e}")
        if all(s in metrik for s in daftar):
            st["metrik_hari"] = min(metrik[s]["hari"] for s in daftar)

    tg = perbarui_tangga(koin, st, daftar, sekarang)
    halving = musim(sekarang.date())[1]
    TANGGA.clear(); ALASAN.clear()
    for sym in koin:
        a, alasan = hitung_tangga(sym, tg, halving)
        if a:
            TANGGA[sym] = a
        else:
            ALASAN[sym] = alasan


# ---------------------------------------------------------------- Pesan & gambar
def rp(x):
    """Rupiah ringkas untuk gambar: Rp27.346, Rp44,6 jt, Rp1,48 M."""
    return P.rupiah_ringkas(x * P.KURS_IDR[0]) if P.KURS_IDR else "-"


def dua(x):
    """Dolar dan rupiah dalam satu baris gambar."""
    return f"{P.uang(x)} · {rp(x)}"


def bulan_tahun(t):
    return f"{P.BULAN[t.month - 1]} {t.year}"


def bagian_tangga(sym, harga):
    """Bagian tabel tangga beli & jual untuk gambar satu koin: [(judul, warna, [(label, nilai, keterangan)])]."""
    a = TANGGA.get(sym)
    if not a:
        return [("TANGGA BELI & JUAL", ABU, [("Tanpa sinyal", "-", ALASAN.get(sym, "-"))])]
    jarak = lambda v: f"{(v / harga - 1) * 100:+.0f}% dari sekarang"  # noqa: E731
    jual = [(f"Jual 30%{' lagi' if i else ''}", dua(x), "sudah dikirim" if i in a["sudah"] else "tercapai" if harga >= x else jarak(x))
            for i, x in enumerate(a["jual"])]
    return [("BELI BERTAHAP", HIJAU, [(f"Rata-rata {a['tahap']} tahap (modal)", dua(a["modal"]), jarak(a["modal"])),
                                      ("Bisa turun dulu ke", dua(a["turun"]),
                                       "-19% s/d -34% di 3 siklus lalu" if sym == "BTC" else "separuh koin besar sedalam ini")]),
            ("JUAL BERTAHAP", MERAH, jual + [
                ("Jual 10% tiap kali", ", ".join(P.BULAN[t.month - 1] for t in a["jadwal"][:-1]) + f" {a['jadwal'][-2].year}", ""),
                ("Jual semua sisanya", bulan_tahun(a["jadwal"][-1]), "jangan ditahan ke siklus berikut")])]


def gambar_koin(sym, koin, harga, sekarang, lencana, warna, bagian=(), catatan=BUKAN_SARAN):
    a = TANGGA.get(sym)
    garis = [(a["turun"], ABU, "bisa turun"), (a["modal"], HIJAU, "modal")] + [
        (x, MERAH, f"jual 30%{' lagi' if i else ''}") for i, x in enumerate(a["jual"])] if a else []
    return P.buat_grafik("grafik_tangga", sym, harga, garis, harian(sym, koin, sekarang), lencana, warna,
                         list(bagian) + bagian_tangga(sym, harga), catatan, P.uang, rp, P.BULAN)


def baris_fg_mayer(sym, fg, metrik):
    ekstra = []
    if fg:
        ekstra.append(("Fear & Greed", f"{fg['skor']}/100", fg["nama"]))
    mb = metrik.get("BTC", {}).get("mayer"); mk = metrik.get(sym, {}).get("mayer")
    if mb and mk:
        ekstra.append(("Mayer BTC · koin", f"{mb:.2f} · {mk:.2f}", "harga dibagi rata-rata 200 hari"))
    return ekstra


def bagian_sesudah_jual(sym, i, harga):
    """Apa yang biasanya terjadi sesudah anak tangga jual ke-i, dalam harga."""
    if sym == "BTC":
        s = SESUDAH_BTC[i]
        return (f"SESUDAH LEVEL INI · tercapai di {s['kasus']} lalu", ABU, [
            ("Masih bisa naik ke", dua(harga * (1 + s["naik"][0])), f"{s['naik'][0] * 100:+.0f}% s/d {s['naik'][1] * 100:+.0f}%"),
            ("Lalu jatuh ke", dua(harga * (1 + s["turun"][0])), f"{s['turun'][0] * 100:.0f}% s/d {s['turun'][1] * 100:.0f}%")])
    s, modal = SESUDAH_ALT[i], TANGGA[sym]["modal"]
    return ("SESUDAH LEVEL INI · 98 koin besar, 2 siklus lalu", ABU, [
        ("Naik dulu ke", dua(modal * s["naik"]), f"peluang ±{s['peluang']}%"),
        ("Turun dulu ke", dua(modal * s["balik"]), f"peluang ±{100 - s['peluang']}%"),
        ("Ditahan s/d dasar berikut", dua(harga * (1 + s["tahan"])), f"biasanya {s['tahan'] * 100:.0f}%")])


def kirim(judul, png, kering, berkas):
    return P.kirim_laporan(judul, "", png, kering, berkas)


def tabel_semua(koin, harga, judul, subjudul, tambahan, catatan=CATATAN_TABEL):
    kolom = [("Koin", 0.05, "left"), ("Sekarang", 0.29, "right"), ("Modal (beli)", 0.455, "right"),
             ("Bisa turun ke", 0.625, "right"), ("Jual 30%", 0.79, "right"), ("Jual 30% lagi", 0.96, "right")]
    baris = []
    for sym in koin:
        a, h = TANGGA.get(sym), harga.get(sym)
        sel = [(sym, None, True), (f"{P.uang(h)}\n{rp(h)}" if h else "-", None, False)]
        if a:
            sel += [(f"{P.uang(a['modal'])}\n{rp(a['modal'])}", HIJAU, False), (f"{P.uang(a['turun'])}\n{rp(a['turun'])}", ABU, False)]
            sel += [(f"{P.uang(x)}\n{rp(x)}", ABU if i in a["sudah"] else MERAH, i not in a["sudah"]) for i, x in enumerate(a["jual"])]
        else:
            sel += [("", None, False)] * 3 + [(f"tanpa sinyal:\n{ALASAN.get(sym, '-')}", ABU, False)]
        baris.append(sel)
    return P.buat_grafik("grafik_tabel", judul, subjudul, kolom, baris, catatan, tambahan)


def teks_tahap(tg, hari):
    """Baris keterangan tahap beli yang sudah dan berikutnya."""
    if not tg.get("pemegang"):
        return "Beli bertahap: menunggu data harga beli rata-rata pemegang BTC"
    batas = f"bila BTC ditutup di bawah {P.uang(tg['pemegang'])} ({rp(tg['pemegang'])})"
    tahap = [date.fromisoformat(t["tgl"]) for t in tg["tahap"]]
    if not tahap:
        return f"Beli tahap 1: {batas}"
    sudah = " s/d ".join(f"{t.day} {P.BULAN[t.month - 1]}" for t in dict.fromkeys((tahap[0], tahap[-1])))
    lanjut = max(tahap[-1] + timedelta(days=JEDA_TAHAP), hari)
    return f"Beli: {len(tahap)} tahap ({sudah}). Tahap {len(tahap) + 1}: mulai {lanjut.day} {P.BULAN[lanjut.month - 1]}, {batas}"


def teks_cicilan(halving):
    j = [bulan_tahun(bulan_sesudah(halving, b)) for b in CICILAN]
    return f"Sisa 40%: jual 10% di {', '.join(j[:-1])}; semua sisanya {j[-1]} (perkiraan jadwal halving)"


# ---------------------------------------------------------------- Acara (sell the news)
def baca_acara():
    try:
        return json.loads(berkas_acara().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [dict(a) for a in ACARA_AWAL]


def simpan_acara(acara):
    acara.sort(key=lambda a: a["tanggal"])
    P.FOLDER_DATA.mkdir(exist_ok=True)
    berkas_acara().write_text(json.dumps(acara, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def teks_acara(acara, hari, batas_hari=None):
    mendatang = [a for a in acara if a["tanggal"] >= hari.isoformat()
                 and (batas_hari is None or a["tanggal"] <= (hari + timedelta(days=batas_hari)).isoformat())]
    return [f"{a['tanggal']}{' (perkiraan)' if a.get('perkiraan') else ''} · {a['koin']} · {a['nama']}" for a in mendatang]


def perintah_acara(argumen, hari):
    """/acara, /acara tambah 2027-07-28 LTC Halving LTC, /acara hapus 3. Mengembalikan teks balasan."""
    acara = baca_acara()
    if not argumen:
        daftar = teks_acara(acara, hari)
        if not daftar:
            return "Belum ada acara mendatang. Tambah: /acara tambah 2027-07-28 LTC Halving LTC"
        return ("<b>Acara mendatang</b> (sell the news dicek H-7)\n" +
                "\n".join(f"{i}. {html.escape(t)}" for i, t in enumerate(daftar, 1)) +
                "\n\nTambah: /acara tambah YYYY-MM-DD KOIN nama acara\nHapus: /acara hapus NOMOR")
    aksi = argumen[0].lower()
    if aksi == "tambah" and len(argumen) >= 4:
        try:
            tgl = date.fromisoformat(argumen[1])
        except ValueError:
            return "Format tanggal harus YYYY-MM-DD, contoh: /acara tambah 2027-07-28 LTC Halving LTC"
        baru = {"tanggal": tgl.isoformat(), "koin": argumen[2].upper(), "nama": " ".join(argumen[3:]), "perkiraan": False}
        acara.append(baru)
        simpan_acara(acara)
        return f"✅ Acara ditambahkan: {html.escape(baru['tanggal'])} · {html.escape(baru['koin'])} · {html.escape(baru['nama'])}"
    if aksi == "hapus" and len(argumen) == 2 and argumen[1].isdigit():
        mendatang = [a for a in acara if a["tanggal"] >= hari.isoformat()]
        i = int(argumen[1]) - 1
        if not 0 <= i < len(mendatang):
            return "Nomor acara tidak ada. Lihat daftarnya dengan /acara"
        acara.remove(mendatang[i])
        simpan_acara(acara)
        return f"🗑 Acara dihapus: {html.escape(mendatang[i]['nama'])}"
    return "Contoh: /acara · /acara tambah 2027-07-28 LTC Halving LTC · /acara hapus 2"


# ---------------------------------------------------------------- Jaringan & berita
def berita_buruk(id_koin, jumlah=3):
    """Judul berita CoinMarketCap terbaru yang mengandung kata kunci buruk: [(judul, url)]."""
    try:
        data = P.ambil_json(f"https://api.coinmarketcap.com/content/v3/news?coins={id_koin}&page=1&size=40")["data"]
    except Exception as e:
        print(f"[!] Berita gagal: {e}")
        return []
    hasil = [(b["meta"]["title"], b["meta"].get("sourceUrl", "")) for b in data if KATA_BURUK.search(b["meta"]["title"])]
    return hasil[:jumlah]


_RANTAI_LLAMA = None


def nama_rantai(sym):
    global _RANTAI_LLAMA
    if sym in TANPA_RANTAI:
        return None
    if sym in RANTAI:
        return RANTAI[sym]
    if _RANTAI_LLAMA is None:
        try:
            _RANTAI_LLAMA = {c.get("tokenSymbol"): c["name"] for c in P.ambil_json("https://api.llama.fi/v2/chains")}
        except Exception:
            _RANTAI_LLAMA = {}
    return _RANTAI_LLAMA.get(sym)


def penggunaan_jaringan(sym, metrik):
    """Perubahan TVL dalam JUMLAH KOIN selama 12 bulan (bebas dari efek naik-turun harga), atau None."""
    rantai = nama_rantai(sym)
    m = metrik.get(sym) or {}
    if not (rantai and m.get("tutup365")):
        return None
    data = P.ambil_json(f"https://api.llama.fi/v2/historicalChainTvl/{rantai.replace(' ', '%20')}")
    if len(data) < 370:
        return None
    sekarang_tvl = data[-1]["tvl"]
    target = data[-1]["date"] - 365 * 86400
    lalu_tvl = min(data, key=lambda x: abs(x["date"] - target))["tvl"]
    if not lalu_tvl:
        return None
    return {"rantai": rantai, "tvl": sekarang_tvl, "tvl_lalu": lalu_tvl,
            "asli": (sekarang_tvl / m["tutup"]) / (lalu_tvl / m["tutup365"]) - 1,
            "dolar": sekarang_tvl / lalu_tvl - 1, "harga": m["tutup"] / m["tutup365"] - 1}


# ---------------------------------------------------------------- Pemeriksaan utama
def jalankan(koin, harga, riwayat, status, fg, sekarang, kering, tes, antrean):
    """Kirim semua sinyal strategi. Mengembalikan True bila ada pesan yang gagal terkirim."""
    st = status.setdefault("strategi", {})
    metrik = st.get("metrik", {})
    hari = sekarang.date()
    halving = musim(hari)[1]
    tg = st.get("tangga") or {"tahap": [], "jual": {}, "cicilan": 0}
    gagal = False
    jaringan = st.setdefault("jaringan", {"bulan": "", "melemah": {}})

    # 1) Pasar anjlok / pulih
    an = st.setdefault("anjlok", {"aktif": False})
    btc = harga.get("BTC") or metrik.get("BTC", {}).get("tutup")
    tinggi = max(metrik.get("BTC", {}).get("tinggi12") or 0, btc or 0)
    turun = btc / tinggi - 1 if btc and tinggi else 0
    umum = [(teks_tahap(tg, hari), HIJAU), (teks_cicilan(halving), MERAH), *((x, ABU) for x in PELUANG_TERCAPAI)]
    if tg.get("mvrv_hari") and (hari - date.fromisoformat(tg["mvrv_hari"])).days > 3:    # jangan sampai macet tanpa ketahuan
        umum.insert(0, (f"PERHATIAN: data pemegang BTC macet sejak {tg['mvrv_hari']}, sinyal beli tidak bisa dipercaya", MERAH))
    if not an["aktif"] and turun <= ANJLOK_MULAI:
        png = tabel_semua(koin, harga, "Pasar anjlok: tangga beli & jual",
                          f"BTC {dua(btc)} ({turun * 100:.0f}% dari tertinggi 12 bulan)", umum)
        if kirim(f"🚨 <b>PASAR ANJLOK</b>: BTC {P.usd_idr(btc)} turun {turun * 100:.0f}% dari tertinggi 12 bulan\n"
                 f"{html.escape(teks_tahap(tg, hari))}.", png, kering, "pasar_anjlok.png"):
            an.update(aktif=True, mulai=hari.isoformat())
        else:
            gagal = True
    elif an["aktif"] and turun >= ANJLOK_PULIH:
        if kirim(f"✅ <b>PASAR PULIH</b>: BTC {P.usd_idr(btc)} ({turun * 100:.0f}% dari tertinggi 12 bulan).",
                 None, kering, "-"):
            an["aktif"] = False
        else:
            gagal = True

    # 2) Tahap beli baru: satu pesan untuk semua koin. Tahap lama (baru dipasang, data terlambat) cukup tercantum di tabel.
    tahap = tg["tahap"]
    if tahap and tg.get("beli_terakhir", "") < tahap[-1]["tgl"]:
        if (hari - date.fromisoformat(tahap[-1]["tgl"])).days > 7:
            tg["beli_terakhir"] = tahap[-1]["tgl"]
        else:
            n, t = len(tahap), date.fromisoformat(tahap[-1]["tgl"])
            tutup = tahap[-1]["harga"].get("BTC") or btc      # harga saat ini bisa sudah naik lagi; yang memicu adalah harga tutup
            kapan = f"{t.day} {P.BULAN[t.month - 1]}"
            png = tabel_semua(koin, harga, f"Beli tahap {n}",
                              f"BTC ditutup {dua(tutup)} ({kapan}), di bawah harga beli rata-rata pemegangnya {dua(tg['pemegang'])}",
                              umum + [("Siklus lalu, sesudah beli bertahap masih turun lagi: altcoin -52% dari modal, BTC -19%", MERAH),
                                      (KALAH_DARI_BTC, ABU)])
            judul = (f"🟢 <b>BELI TAHAP {n}</b> · semua koin di tabel\nBTC ditutup {P.usd_idr(tutup)} pada {kapan}, di bawah harga "
                     f"beli rata-rata pemegangnya ({P.usd_idr(tg['pemegang'])})")
            if kirim(judul, png, kering, "beli_tahap.png"):
                tg["beli_terakhir"] = tahap[-1]["tgl"]
            else:
                gagal = True

    # 3) Anak tangga jual per koin: 30% di harga pertama, 30% lagi di harga kedua
    for sym in koin:
        a, h = TANGGA.get(sym), harga.get(sym)
        for i, batas in enumerate(a["jual"] if a and h else ()):
            if h < batas or i in a["sudah"]:
                continue
            dasar = (f"{TANGGA_BTC[i]:.2f}x harga beli rata-rata pemegang BTC" if sym == "BTC" else f"{TANGGA_ALT[i]:.0f}x modal")
            png = gambar_koin(sym, koin, h, sekarang, f"JUAL TAHAP {i + 1}", MERAH, [bagian_sesudah_jual(sym, i, h)])
            judul = (f"🔴 <b>JUAL TAHAP {i + 1} · {sym}</b>: jual 30%{' lagi' if i else ''} di sini (dari jumlah awal)\n{P.usd_idr(h)}\n"
                     f"Sudah {dasar.replace('.', ',')}")
            if kirim(judul, png, kering, f"jual_{sym}.png"):
                a["sudah"].append(i)
            else:
                gagal = True

    # 4) Cicilan jual menurut waktu: 9/12/15/18 bulan sesudah halving, satu pesan untuk semua koin
    tempo = sum(bulan_sesudah(halving, b) <= hari for b in CICILAN)
    if TANGGA and tempo > tg["cicilan"]:
        porsi = "SEMUA SISA koin" if tempo == len(CICILAN) else "10%"
        png = tabel_semua(koin, harga, f"Jual cicilan {tempo} dari {len(CICILAN)}: {porsi}",
                          f"{CICILAN[tempo - 1]} bulan sesudah halving BTC", umum[1:2] +
                          [("4 siklus lalu: puncak BTC 12-18 bulan sesudah halving, lalu turun 68-85%", ABU)])
        if kirim(f"🔴 <b>JUAL CICILAN {tempo} dari {len(CICILAN)}</b> · semua koin di tabel: jual {porsi}", png, kering,
                 "jual_cicilan.png"):
            tg["cicilan"] = tempo
        else:
            gagal = True

    harian_baru = st.get("cek_harian") != st.get("metrik_hari")
    for sym in koin:
        h = harga.get(sym); m = metrik.get(sym, {})
        if not (h and m and harian_baru):
            continue
        terakhir = st.setdefault("terakhir", {}).setdefault(sym, {})
        melemah = jaringan["melemah"].get(sym)

        # 5) Kasus khusus koin: anjlok jauh lebih dalam dari BTC + volume tinggi
        b7 = metrik.get("BTC", {}).get("naik7")
        if (sym != "BTC" and m.get("naik7") is not None and b7 is not None and m["naik7"] - b7 <= -KASUS_SELISIH
                and (m.get("vol7_90") or 0) >= KASUS_VOLUME
                and terakhir.get("kasus", "") < (hari - timedelta(days=JEDA_ULANG_HARI)).isoformat()):
            berita = berita_buruk((koin.get(sym) or {}).get("id"))
            daftar = "\n".join(f'• <a href="{html.escape(u)}">{html.escape(j)}</a>' for j, u in berita) or \
                     "• (belum ada judul berita dengan kata kunci kasus; cek berita koin ini)"
            keterangan = [("Koin 7 hari", f"{m['naik7'] * 100:+.0f}%", f"BTC {b7 * 100:+.0f}%"),
                          ("Volume 7 hari", f"{m['vol7_90']:.1f}x", "dibanding 90 hari sebelumnya")] + baris_fg_mayer(sym, fg, metrik)
            if melemah:
                keterangan.append(("Jaringan", "MELEMAH", f"penggunaan {melemah * 100:+.0f}% dalam 12 bulan"))
            png = gambar_koin(sym, koin, h, sekarang, "KASUS KHUSUS", MERAH, [("KETERANGAN", ABU, keterangan)],
                              "Pola serupa: XRP gugatan SEC Des 2020 (tertinggal -47% dari BTC dalam 90 hari), SOL runtuhnya "
                              "FTX Nov 2022. Bukan saran keuangan.")
            judul = (f"🚨 <b>KASUS KHUSUS · {sym}</b>: {m['naik7'] * 100:+.0f}% dalam 7 hari, BTC {b7 * 100:+.0f}% · "
                     f"volume {m['vol7_90']:.1f}x\n{P.usd_idr(h)}\nBerita terkait:\n{daftar}")
            if kirim(judul, png, kering, f"kasus_{sym}.png"):
                terakhir["kasus"] = hari.isoformat()
            else:
                gagal = True

        # 6) Sell the news: H-7 sampai hari acara, bila harga sudah naik >= 30% dalam 60 hari
        for a in baca_acara():
            sisa = (date.fromisoformat(a["tanggal"]) - hari).days
            kunci = f"acara {a['tanggal']} {a['nama']}"
            if a["koin"] != sym or not 0 <= sisa <= 7 or terakhir.get(kunci) or (m.get("naik60") or 0) < SELL_NEWS_NAIK:
                continue
            png = P.buat_grafik("grafik_acara", sym, a["nama"], date.fromisoformat(a["tanggal"]), sisa, h,
                                harian(sym, koin, sekarang), m["naik60"], m.get("vol7_90") or 0,
                                P.uang, rp, P.BULAN, a.get("perkiraan"))
            if kirim(f"🔔 <b>WASPADA SELL THE NEWS · {sym}</b>: {html.escape(a['nama'])} {sisa} hari lagi, harga sudah "
                     f"naik {m['naik60'] * 100:+.0f}% dalam 60 hari\n{P.usd_idr(h)}", png, kering, f"acara_{sym}.png"):
                terakhir[kunci] = hari.isoformat()
            else:
                gagal = True

    # 7) Kesehatan jaringan: sebulan sekali, pesan hanya bila status berubah
    bulan = hari.strftime("%Y-%m")
    if harian_baru and jaringan["bulan"] != bulan:
        hasil = {}
        for sym in koin:
            try:
                r = penggunaan_jaringan(sym, metrik)
            except Exception as e:
                print(f"[!] TVL {sym} gagal: {e}")
                r = None
            if r:
                hasil[sym] = r
        berubah = [s for s, r in hasil.items() if (r["asli"] <= JARINGAN_TURUN) != bool(jaringan["melemah"].get(s))]
        if berubah:
            kolom = [("Koin", 0.05, "left"), ("TVL dolar", 0.40, "right"), ("Harga", 0.58, "right"),
                     ("Penggunaan asli", 0.80, "right"), ("Status", 0.96, "right")]
            baris = [[(s, None, True), (f"{r['dolar'] * 100:+.0f}%", None, False), (f"{r['harga'] * 100:+.0f}%", None, False),
                      (f"{r['asli'] * 100:+.0f}%", MERAH if r["asli"] <= JARINGAN_TURUN else HIJAU, True),
                      ("MELEMAH" if r["asli"] <= JARINGAN_TURUN else "sehat",
                       MERAH if r["asli"] <= JARINGAN_TURUN else HIJAU, True)] for s, r in hasil.items()]
            png = P.buat_grafik("grafik_tabel", "Kesehatan jaringan (12 bulan)",
                                "Penggunaan asli = TVL DefiLlama dihitung dalam jumlah koin (bebas efek harga)",
                                kolom, baris, "Melemah = penggunaan turun >= 30% dalam 12 bulan. Bukan saran keuangan.", [])
            teks = "\n".join(f"{'⚠️' if hasil[s]['asli'] <= JARINGAN_TURUN else '✅'} {s}: penggunaan jaringan "
                             f"{hasil[s]['asli'] * 100:+.0f}% dalam 12 bulan" for s in berubah)
            if kirim(f"📉 <b>KESEHATAN JARINGAN</b>\n{teks}", png, kering, "jaringan.png"):
                for s in berubah:
                    jaringan["melemah"][s] = hasil[s]["asli"] if hasil[s]["asli"] <= JARINGAN_TURUN else None
                jaringan["bulan"] = bulan
            else:
                gagal = True
        else:
            jaringan["bulan"] = bulan
    if harian_baru:
        st["cek_harian"] = st.get("metrik_hari")

    # 8) Tabel semua koin: perkenalan sekali sesudah aturan baru dipasang, mingguan (Senin mulai 07:00 WIB), /siklus, --tes
    wib = sekarang.astimezone(P.WIB)
    minggu = wib.strftime("%G-W%V")
    mingguan = wib.weekday() == 0 and wib.hour >= 7 and st.get("mingguan") != minggu
    perkenalan = not st.get("tangga_dikenalkan") and bool(TANGGA)
    if perkenalan or mingguan or "#siklus" in antrean or tes:
        tambahan = [(("PASAR ANJLOK" if an["aktif"] else "Pasar normal") +
                     f" · BTC {turun * 100:.0f}% dari tertinggi 12 bulan (anjlok bila <= -40%)",
                     MERAH if an["aktif"] else ABU)] + umum
        acara = teks_acara([a for a in baca_acara() if a["koin"] in koin or a["koin"] == "BTC"], hari, 30)
        tambahan += [("Acara 30 hari ke depan:", "#1e293b")] + [(f"  {t}", ABU) for t in acara] if acara else \
            [("Acara 30 hari ke depan: tidak ada", ABU)]
        lemah = [s for s, v in jaringan["melemah"].items() if v and s in koin]
        if lemah:
            tambahan.append((f"Jaringan melemah: {', '.join(lemah)}", MERAH))
        nama = "Ringkasan mingguan" if mingguan and not perkenalan else "Tangga beli & jual"
        png = tabel_semua(koin, harga, nama, f"{wib:%d-%m-%Y %H:%M} WIB · kurs 1 USD = "
                          f"{P.rupiah(P.KURS_IDR[0]) if P.KURS_IDR else '-'}", tambahan)
        judul = ("🪜 <b>Aturan baru: tangga beli &amp; jual</b>\nMenggantikan BELI UTAMA, zona mahal, JUAL KUAT, dan euforia." if perkenalan
                 else "🗓 <b>Ringkasan mingguan</b>" if mingguan else "🪜 <b>Tangga beli &amp; jual</b>")
        if kirim(judul, png, kering, "ringkasan.png"):
            st["tangga_dikenalkan"] = bool(TANGGA) or st.get("tangga_dikenalkan", False)
            if mingguan:
                st["mingguan"] = minggu
        else:
            gagal = True
    for permintaan in sorted(x for x in antrean if x.startswith("#siklus:")):
        sym = permintaan.split(":", 1)[1]
        if sym not in koin or not harga.get(sym):
            P.kirim_teks(f"{html.escape(sym)} tidak dipantau atau harganya belum tersedia.")
            continue
        png = gambar_koin(sym, koin, harga[sym], sekarang, "TANGGA", ABU, [("KETERANGAN", ABU, baris_fg_mayer(sym, fg, metrik))])
        kirim(f"🪜 <b>Tangga beli &amp; jual {html.escape(sym)}</b>", png, kering, f"tangga_{sym}.png")
    return gagal

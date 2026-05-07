"""
LNA Nonlinear Simulation - Ana Orkestratör Script

Calistirma:
    python3 main.py

4 testi sirayla yapar:
  1) Stage3 standalone P1dB
  2) Stage3 standalone two-tone OIP3
  3) Cascade (Stage1 + Stage2 + Stage3) P1dB
  4) Cascade two-tone OIP3

Cikti:
  - outputs/ klasorune PNG grafikleri
  - outputs/summary.png ozet tablosu
  - Konsola sayisal sonuclar
"""
import sys
from pathlib import Path

ROOT = Path(__file__).parent.absolute()
sys.path.insert(0, str(ROOT / "src"))

import numpy as np
import skrf as rf

from sparam import cascade_stage1, cascade_stage2, get_s21_at
from measure import (
    sweep_p1db_standalone, sweep_oip3_standalone,
    sweep_p1db_cascade, sweep_oip3_cascade,
    find_p1db, compute_oip3,
)
import plotting


# ---- Konfigurasyon ----
FREQ_CENTER = 2.4e9
F1 = 2.395e9   # two-tone tone 1
F2 = 2.405e9   # two-tone tone 2  (10 MHz aralik)
DATA_DIR = ROOT / "data"
OUT_DIR = ROOT / "outputs"
SIM_DIR = ROOT / "sim"
GP_LIB = str(DATA_DIR / "BFP740FESD_GP.lib").replace(chr(92), "/")
S2P_6 = DATA_DIR / "BFP740FESD_6mA.s2p"
S2P_20 = DATA_DIR / "BFP740FESD_20mA.s2p"
S2P_30 = DATA_DIR / "BFP740FESD_30mA.s2p"

# Pin tarama listeleri
PIN_P1DB_STANDALONE = [-30, -25, -20, -15, -10, -7, -5, -3, -1, 0, 2]
PIN_OIP3_STANDALONE = [-25, -20, -15, -10, -7]
PIN_P1DB_CASCADE    = [-55, -50, -45, -42, -40, -38, -36, -34]
PIN_OIP3_CASCADE    = [-50, -45, -42, -40, -37]


def banner(s):
    print("\n" + "=" * 70)
    print(f"  {s}")
    print("=" * 70)


def main():
    OUT_DIR.mkdir(exist_ok=True)
    SIM_DIR.mkdir(exist_ok=True)

    # Eksik dosya kontrolu
    missing = [p for p in [S2P_6, S2P_20, S2P_30] if not p.exists()]
    if missing:
        print("HATA: Eksik S2P dosyalari:")
        for m in missing:
            print(f"  {m}")
        print("\nLutfen Infineon BFP740FESD S2P dosyalarini data/ klasorune koy.")
        sys.exit(1)
    if not Path(GP_LIB).exists():
        print(f"HATA: Gummel-Poon lib eksik: {GP_LIB}")
        sys.exit(1)

    # Stage1 ve Stage2 lineer S21 hesabi (cascade testleri icin)
    banner("S-parameter cascade hesabi (Stage1 + Stage2 MN dahil)")
    freq = rf.Frequency(2.0, 2.8, 81, "GHz")
    st1_ntwk = cascade_stage1(S2P_6, freq=freq)
    st2_ntwk = cascade_stage2(S2P_20, freq=freq)
    s21_st1 = get_s21_at(st1_ntwk, FREQ_CENTER)
    s21_st2 = get_s21_at(st2_ntwk, FREQ_CENTER)
    print(f"Stage1 (6mA, MN dahil)  @ 2.4 GHz: |S21| = {20*np.log10(abs(s21_st1)):.2f} dB, "
          f"phase = {np.degrees(np.angle(s21_st1)):.1f} deg")
    print(f"Stage2 (20mA, MN dahil) @ 2.4 GHz: |S21| = {20*np.log10(abs(s21_st2)):.2f} dB, "
          f"phase = {np.degrees(np.angle(s21_st2)):.1f} deg")

    results = []

    # ---- TEST 1: Stage3 Standalone P1dB ----
    banner("TEST 1: Stage3 Standalone P1dB @ 2.4 GHz")
    r1 = sweep_p1db_standalone(PIN_P1DB_STANDALONE, FREQ_CENTER, GP_LIB,
                                  SIM_DIR, t_sim_ns=60, settle_ns=20)
    if len(r1["pin_dbm"]) >= 3:
        p1in, g1, p1out = find_p1db(r1["pin_dbm"], r1["gain_db"])
        print(f"\n  >> P1dB_in = {p1in:.2f} dBm")
        print(f"  >> G_lin   = {g1:.2f} dB")
        print(f"  >> P1dB_out= {p1out:.2f} dBm")
        plotting.plot_p1db(r1["pin_dbm"], r1["pout_dbm"], r1["gain_db"],
                            p1in, g1, p1out,
                            "Stage3 Standalone P1dB @ 2.4 GHz",
                            OUT_DIR / "01_stage3_p1db.png")
    else:
        p1in, g1, p1out = None, None, None
        print("  ! Yetersiz veri")

    # ---- TEST 2: Stage3 Standalone OIP3 ----
    banner("TEST 2: Stage3 Standalone Two-tone OIP3")
    print(f"  Tones: f1={F1/1e9:.4f} GHz, f2={F2/1e9:.4f} GHz, spacing=10 MHz")
    r2 = sweep_oip3_standalone(PIN_OIP3_STANDALONE, F1, F2, GP_LIB,
                                  SIM_DIR, t_sim_ns=600, settle_ns=200)
    if len(r2["pin_dbm"]) >= 1:
        iip3_1, oip3_1, _ = compute_oip3(r2["pin_dbm"], r2["p_fund_dbm"],
                                            r2["p_im3_dbm"])
        if iip3_1 is not None:
            print(f"\n  >> IIP3 = {iip3_1:.2f} dBm")
            print(f"  >> OIP3 = {oip3_1:.2f} dBm")
            plotting.plot_oip3(r2["pin_dbm"], r2["p_fund_dbm"], r2["p_im3_dbm"],
                                iip3_1, oip3_1,
                                "Stage3 Standalone OIP3 @ 2.4 GHz",
                                OUT_DIR / "02_stage3_oip3.png")
        else:
            iip3_1, oip3_1 = None, None
            print("  ! IM3 olculemedi")
    else:
        iip3_1, oip3_1 = None, None
        print("  ! Yetersiz veri")

    results.append(("Stage3 Standalone", p1in, p1out, g1, iip3_1, oip3_1))

    # ---- TEST 3: Cascade P1dB ----
    banner("TEST 3: Cascade (Stage1 + Stage2 + Stage3) P1dB @ 2.4 GHz")
    r3 = sweep_p1db_cascade(PIN_P1DB_CASCADE, FREQ_CENTER, s21_st1, s21_st2,
                              GP_LIB, SIM_DIR, t_sim_ns=60, settle_ns=20)
    if len(r3["pin_dbm"]) >= 3:
        p3in, g3, p3out = find_p1db(r3["pin_dbm"], r3["gain_db"])
        print(f"\n  >> P1dB_in = {p3in:.2f} dBm")
        print(f"  >> G_lin   = {g3:.2f} dB")
        print(f"  >> P1dB_out= {p3out:.2f} dBm")
        plotting.plot_p1db(r3["pin_dbm"], r3["pout_dbm"], r3["gain_db"],
                            p3in, g3, p3out,
                            "Cascade LNA P1dB @ 2.4 GHz",
                            OUT_DIR / "03_cascade_p1db.png")
    else:
        p3in, g3, p3out = None, None, None
        print("  ! Yetersiz veri")

    # ---- TEST 4: Cascade OIP3 ----
    banner("TEST 4: Cascade Two-tone OIP3")
    r4 = sweep_oip3_cascade(PIN_OIP3_CASCADE, F1, F2, s21_st1, s21_st2,
                              GP_LIB, SIM_DIR, t_sim_ns=600, settle_ns=200)
    if len(r4["pin_dbm"]) >= 1:
        iip3_3, oip3_3, _ = compute_oip3(r4["pin_dbm"], r4["p_fund_dbm"],
                                            r4["p_im3_dbm"])
        if iip3_3 is not None:
            print(f"\n  >> IIP3 = {iip3_3:.2f} dBm")
            print(f"  >> OIP3 = {oip3_3:.2f} dBm")
            plotting.plot_oip3(r4["pin_dbm"], r4["p_fund_dbm"], r4["p_im3_dbm"],
                                iip3_3, oip3_3,
                                "Cascade LNA OIP3 @ 2.4 GHz",
                                OUT_DIR / "04_cascade_oip3.png")
        else:
            iip3_3, oip3_3 = None, None
            print("  ! IM3 olculemedi")
    else:
        iip3_3, oip3_3 = None, None
        print("  ! Yetersiz veri")

    results.append(("Cascade LNA", p3in, p3out, g3, iip3_3, oip3_3))

    # ---- OZET ----
    banner("OZET TABLO")
    print(f"{'Test':<22} {'G_lin':>10} {'P1dB_in':>10} {'P1dB_out':>10} "
          f"{'IIP3':>10} {'OIP3':>10}")
    print("-" * 75)
    for label, p1in_, p1out_, glin_, iip3_, oip3_ in results:
        def fmt(v, suf=""):
            return f"{v:+.2f} {suf}" if v is not None else "  -   "
        print(f"{label:<22} {fmt(glin_, 'dB'):>10} {fmt(p1in_, 'dBm'):>10} "
              f"{fmt(p1out_, 'dBm'):>10} {fmt(iip3_, 'dBm'):>10} "
              f"{fmt(oip3_, 'dBm'):>10}")

    plotting.plot_summary(results, OUT_DIR / "00_summary.png")
    print(f"\nTum grafikler: {OUT_DIR}")
    print("Bitti.")


if __name__ == "__main__":
    main()

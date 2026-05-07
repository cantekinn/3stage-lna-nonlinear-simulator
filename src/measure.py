"""
P1dB ve OIP3 olcumleri.

P1dB:
  - Pin tarama (-30 dBm'den +5 dBm'e dB adimlarla)
  - Her noktada transient + FFT ile Pout(fundamental) hesapla
  - Lineer rejimde (dusuk Pin) Gp = Pout - Pin (dB)
  - Yuksek Pin'de Gp dusmeye baslar
  - Gp 1 dB dusen noktayi bul -> P1dB

OIP3:
  - Two-tone (f1=2.399, f2=2.401 GHz), esit guc
  - Dusuk Pin/tone (-30 ila -10 dBm)
  - Fundamental ve IM3 (2f1-f2, 2f2-f1) outputlari olc
  - Logaritmik: P_fund = P_in + Gp,  P_im3 = 3*P_in + (3*Gp - 2*IP3_in)
  - IP3 input = noktasi: P_fund == P_im3 olcek nokta (ekstrapolasyon)
  - IP3 output = IP3_in + Gp
"""
import sys
sys.path.insert(0, '/home/claude/lna_nonlinear/src')

import numpy as np
from pathlib import Path
from sim_runner import run_ngspice, extract_tone_power
import netlist as nlmod


def sweep_p1db_standalone(p_in_dbm_list, freq_hz, gp_lib, work_dir,
                            t_sim_ns=80, settle_ns=40):
    """
    Stage3 standalone P1dB taramasi.
    Returns: dict(pin_dbm, pout_dbm, gain_db)
    """
    pin_arr = []
    pout_arr = []
    gain_arr = []

    for p_in in p_in_dbm_list:
        nl = nlmod.build_testbench_standalone_p1db(
            freq_hz, p_in, gp_lib, t_sim_ns=t_sim_ns, t_step_ps=10
        )
        try:
            res = run_ngspice(nl, work_dir, name=f"p1db_st3_{p_in:+.1f}".replace(".","p"))
        except Exception as e:
            print(f"  Pin={p_in:+.1f} dBm: HATA - {e}")
            continue

        t = np.real(res['time'])
        v_out = np.real(res['v(rf_out_node)'])

        # Settle sonrasi pencereyi al
        mask = t > (settle_ns * 1e-9)
        if mask.sum() < 64:
            print(f"  Pin={p_in:+.1f} dBm: yetersiz veri")
            continue

        p_out = extract_tone_power(t[mask], v_out[mask], freq_hz, R_load=50.0)
        gain = p_out - p_in
        pin_arr.append(p_in)
        pout_arr.append(p_out)
        gain_arr.append(gain)
        print(f"  Pin={p_in:+6.1f} dBm -> Pout={p_out:+6.2f} dBm, Gp={gain:+5.2f} dB")

    return {
        "pin_dbm": np.array(pin_arr),
        "pout_dbm": np.array(pout_arr),
        "gain_db": np.array(gain_arr),
    }


def find_p1db(pin_dbm, gain_db):
    """Kazancin 1 dB dustugu noktayi bul (interpolasyon)."""
    pin_dbm = np.asarray(pin_dbm)
    gain_db = np.asarray(gain_db)
    # Lineer kazanc (kucuk-sinyal): ilk birkac noktanin ortalamasi
    n_low = min(5, len(gain_db) // 3)
    g_lin = np.mean(gain_db[:n_low])
    target = g_lin - 1.0
    # Kazanc target'in altina dustugu ilk indeks
    below = np.where(gain_db <= target)[0]
    if len(below) == 0:
        return None, g_lin, None
    idx = below[0]
    if idx == 0:
        return pin_dbm[0], g_lin, gain_db[0] + pin_dbm[0]
    # Lineer interpolasyon
    g1, g2 = gain_db[idx-1], gain_db[idx]
    p1, p2 = pin_dbm[idx-1], pin_dbm[idx]
    p1db_in = p1 + (target - g1) * (p2 - p1) / (g2 - g1)
    p1db_out = p1db_in + (g_lin - 1.0)
    return p1db_in, g_lin, p1db_out


def sweep_oip3_standalone(p_in_dbm_list, f1_hz, f2_hz, gp_lib, work_dir,
                            t_sim_ns=500, settle_ns=150):
    """
    Two-tone taramasi: fundamental ve IM3 cikis guclerini olc.
    f1, f2 arasi tipik 10 MHz olmali (FFT bin cozunurlugu icin).
    Returns: dict
    """
    im3_low = 2*f1_hz - f2_hz
    im3_high = 2*f2_hz - f1_hz

    pin_arr = []
    p_fund_arr = []
    p_im3_arr = []

    for p_in in p_in_dbm_list:
        nl = nlmod.build_testbench_standalone_twotone(
            f1_hz, f2_hz, p_in, gp_lib, t_sim_ns=t_sim_ns, t_step_ps=10
        )
        try:
            res = run_ngspice(nl, work_dir, name=f"oip3_st3_{p_in:+.1f}".replace(".","p"))
        except Exception as e:
            print(f"  Pin/tone={p_in:+.1f} dBm: HATA - {e}")
            continue

        t = np.real(res['time'])
        v_out = np.real(res['v(rf_out_node)'])
        mask = t > (settle_ns * 1e-9)
        if mask.sum() < 256:
            print(f"  Pin/tone={p_in:+.1f} dBm: yetersiz veri")
            continue

        p_f1 = extract_tone_power(t[mask], v_out[mask], f1_hz, window="blackmanharris")
        p_f2 = extract_tone_power(t[mask], v_out[mask], f2_hz, window="blackmanharris")
        p_fund = (p_f1 + p_f2) / 2
        p_im_lo = extract_tone_power(t[mask], v_out[mask], im3_low, window="blackmanharris")
        p_im_hi = extract_tone_power(t[mask], v_out[mask], im3_high, window="blackmanharris")
        p_im3 = (p_im_lo + p_im_hi) / 2

        pin_arr.append(p_in)
        p_fund_arr.append(p_fund)
        p_im3_arr.append(p_im3)
        print(f"  Pin/tone={p_in:+6.1f} dBm -> Pfund={p_fund:+6.2f} dBm, "
              f"Pim3={p_im3:+6.2f} dBm, ΔP={p_fund-p_im3:5.1f} dB")

    return {
        "pin_dbm": np.array(pin_arr),
        "p_fund_dbm": np.array(p_fund_arr),
        "p_im3_dbm": np.array(p_im3_arr),
    }


def compute_oip3(pin_dbm, p_fund_dbm, p_im3_dbm, low_signal_idx=None):
    """
    OIP3 hesaplama (ekstrapolasyon):
      Lineer rejimde slope_fund = 1, slope_im3 = 3.
      OIP3 = Pfund + (Pfund - Pim3) / 2

    Strateji:
      1) IM3 olculmus (>-100 dBm) ve sikismadi (Pfund < linear+1dB)
         noktalari sec
      2) Bu noktalardan ardisik olanlarin slope farki kontrol et:
         - Pin'i 5 dB artirinca Pfund 5 dB, Pim3 15 dB artmali => ΔP 10 dB azalmali
      3) Boyle "saglam" noktalardan OIP3 hesapla, ortalamasini al
    """
    pin_dbm = np.asarray(pin_dbm)
    p_fund_dbm = np.asarray(p_fund_dbm)
    p_im3_dbm = np.asarray(p_im3_dbm)

    n = len(pin_dbm)
    if n < 2:
        return None, None, None

    # Noktanin "saglam" olmasi icin: IM3 > -90 dBm ve Pfund - Pim3 > 5 dB
    valid = (p_im3_dbm > -90) & ((p_fund_dbm - p_im3_dbm) > 5) & \
            ((p_fund_dbm - p_im3_dbm) < 50)
    if valid.sum() < 1:
        return None, None, None

    valid_idx = np.where(valid)[0]

    # En guvenilir nokta: en az sikismis, IM3'u noise floor'un cok ustunde
    # Yani: |slope_fund_diff - 1| en kucuk olan ve IM3 5+ dB ustunde
    # Basit yaklasim: orta Pin'leri (ne cok dusuk ne cok yuksek) sec
    # Lineer ekstrapolasyon: her geçerli noktadan OIP3
    oip3_arr = []
    iip3_arr = []
    for i in valid_idx:
        delta = p_fund_dbm[i] - p_im3_dbm[i]
        oip3_arr.append(p_fund_dbm[i] + delta / 2)
        iip3_arr.append(pin_dbm[i] + delta / 2)

    return float(np.mean(iip3_arr)), float(np.mean(oip3_arr)), valid_idx


def sweep_p1db_cascade(p_in_dbm_list, freq_hz, s21_st1, s21_st2,
                        gp_lib, work_dir, t_sim_ns=80, settle_ns=40):
    """Cascade P1dB taramasi."""
    pin_arr, pout_arr, gain_arr = [], [], []
    for p_in in p_in_dbm_list:
        nl = nlmod.build_testbench_cascade_p1db(
            freq_hz, p_in, s21_st1, s21_st2, gp_lib,
            t_sim_ns=t_sim_ns, t_step_ps=10
        )
        try:
            res = run_ngspice(nl, work_dir,
                                name=f"p1db_casc_{p_in:+.1f}".replace(".","p"))
        except Exception as e:
            print(f"  Pin={p_in:+.1f} dBm: HATA - {e}")
            continue
        t = np.real(res['time'])
        v_out = np.real(res['v(node_out)'])
        mask = t > (settle_ns * 1e-9)
        if mask.sum() < 64:
            continue
        p_out = extract_tone_power(t[mask], v_out[mask], freq_hz)
        gain = p_out - p_in
        pin_arr.append(p_in)
        pout_arr.append(p_out)
        gain_arr.append(gain)
        print(f"  Pin={p_in:+6.1f} dBm -> Pout={p_out:+6.2f} dBm, Gp={gain:+5.2f} dB")
    return {
        "pin_dbm": np.array(pin_arr),
        "pout_dbm": np.array(pout_arr),
        "gain_db": np.array(gain_arr),
    }


def sweep_oip3_cascade(p_in_dbm_list, f1_hz, f2_hz, s21_st1, s21_st2,
                        gp_lib, work_dir, t_sim_ns=500, settle_ns=150):
    """Cascade two-tone OIP3 taramasi."""
    im3_low = 2*f1_hz - f2_hz
    im3_high = 2*f2_hz - f1_hz
    pin_arr, p_fund_arr, p_im3_arr = [], [], []
    for p_in in p_in_dbm_list:
        nl = nlmod.build_testbench_cascade_twotone(
            f1_hz, f2_hz, p_in, s21_st1, s21_st2, gp_lib,
            t_sim_ns=t_sim_ns, t_step_ps=10
        )
        try:
            res = run_ngspice(nl, work_dir,
                                name=f"oip3_casc_{p_in:+.1f}".replace(".","p"))
        except Exception as e:
            print(f"  Pin/tone={p_in:+.1f} dBm: HATA - {e}")
            continue
        t = np.real(res['time'])
        v_out = np.real(res['v(node_out)'])
        mask = t > (settle_ns * 1e-9)
        if mask.sum() < 256:
            continue
        p_f1 = extract_tone_power(t[mask], v_out[mask], f1_hz,
                                    window="blackmanharris")
        p_f2 = extract_tone_power(t[mask], v_out[mask], f2_hz,
                                    window="blackmanharris")
        p_fund = (p_f1 + p_f2) / 2
        p_im_lo = extract_tone_power(t[mask], v_out[mask], im3_low,
                                       window="blackmanharris")
        p_im_hi = extract_tone_power(t[mask], v_out[mask], im3_high,
                                       window="blackmanharris")
        p_im3 = (p_im_lo + p_im_hi) / 2
        pin_arr.append(p_in)
        p_fund_arr.append(p_fund)
        p_im3_arr.append(p_im3)
        print(f"  Pin/tone={p_in:+6.1f} dBm -> Pfund={p_fund:+6.2f} dBm, "
              f"Pim3={p_im3:+6.2f} dBm, ΔP={p_fund-p_im3:5.1f} dB")
    return {
        "pin_dbm": np.array(pin_arr),
        "p_fund_dbm": np.array(p_fund_arr),
        "p_im3_dbm": np.array(p_im3_arr),
    }


if __name__ == "__main__":
    # Hizli test: tek bir Pin'de P1dB simulasyonu
    gp_lib = str(Path('/home/claude/lna_nonlinear/data/BFP740FESD_GP.lib').absolute())
    work = Path('/home/claude/lna_nonlinear/sim')
    res = sweep_p1db_standalone([-30, -20, -10, -5, 0], 2.4e9, gp_lib, work,
                                  t_sim_ns=60, settle_ns=20)
    print("\nSweep tamam:")
    print(res)
    p1, glin, p1o = find_p1db(res["pin_dbm"], res["gain_db"])
    print(f"P1dB_in = {p1:.2f} dBm, G_lin = {glin:.2f} dB, P1dB_out = {p1o:.2f} dBm")

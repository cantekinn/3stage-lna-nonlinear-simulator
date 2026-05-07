"""
Stage3 nonlinear ngspice netlist olustur.

Iki mod:
  1) standalone_stage3: Sadece Stage3 (matching + transistor + bias)
     Input port: 50 ohm sinusoidal source
  2) cascade_full: Stage1_linear -> Stage2_linear -> Stage3_nonlinear

Test tipi:
  - tone_p1db:   Tek-tone 2.4 GHz, P_in tarama (V_amp degisken)
  - two_tone:    f1=2.399, f2=2.401 GHz, esit guc

Stage3 detaylari (Stage3_Nonlinear.net'ten):
  - C_DCB_in = 10 pF (DC blok input)
  - R_in3 = 13 ohm seri (base stabilizasyon)
  - VBB = 0.85 V (base bias)
  - C_byp_B = 100 pF (base bypass)
  - RFC_B = W=0.48mm L=17.171mm mikroşerit (~85 ohm, ~87° @2.4GHz, ~λ/4)
  - RFC_C = W=0.48mm L=17.171mm mikroşerit (collector RFC)
  - VCC = 3.0 V
  - C_byp_C = 100 pF (collector bypass)
  - C_DCB_out = 10 pF (DC blok output)
  - Stage3_InputMN: seri 5mm W=1.492mm
  - Stage3_OutputMN: seri 13.46mm + open stub 6.23mm (W=1.492mm)

Cascade icin Stage1 ve Stage2 lineer transducer olarak:
  - 50 ohm input + voltage gain + 50 ohm Thevenin (sparam.py'den)
"""
import numpy as np
from pathlib import Path
from microstrip import microstrip_z0_eeff, microstrip_electrical


# Substrat parametreleri (FR4)
SUB_ER = 4.4
SUB_H = 0.8     # mm
SUB_T = 0.035   # mm
SUB_TAND = 0.02


def _tline_segment(name, n1, n2, gnd, W_mm, L_mm, freq_hz):
    """ngspice lossless transmission line satiri uret."""
    p = microstrip_electrical(W_mm, SUB_H, L_mm, SUB_ER, freq_hz, SUB_T, SUB_TAND)
    Z0 = p["Z0"]
    td = p["td_s"]
    return f"T{name} {n1} {gnd} {n2} {gnd} Z0={Z0:.4f} TD={td:.6e}"


def _open_stub(name, n1, gnd, W_mm, L_mm, freq_hz):
    """Open-circuit shunt stub."""
    p = microstrip_electrical(W_mm, SUB_H, L_mm, SUB_ER, freq_hz, SUB_T, SUB_TAND)
    Z0 = p["Z0"]
    td = p["td_s"]
    open_node = f"openend_{name}"
    return (
        f"T{name} {n1} {gnd} {open_node} {gnd} Z0={Z0:.4f} TD={td:.6e}\n"
        f"R{name}_open {open_node} {gnd} 1G"
    )


def build_stage3_subckt(freq_ref_hz, gp_lib_path):
    """
    Stage3 subcircuit'i: input_rf -> n_in -> [DC blok + R_in3 + base] -> transistor
       collector -> [DC blok] -> output_rf
    VCC ve VBB harici dugumler (test bench saglar).

    Returns: subcircuit netlist string
    Subckt ports: rf_in, rf_out, vcc, vbb, gnd
    """
    lines = [
        "* === Stage3 Nonlinear Subcircuit (matching + transistor + bias) ===",
        ".subckt stage3_nl rf_in rf_out vcc vbb",
        "*-- Input Matching Network: seri 5mm W=1.492 --",
        _tline_segment("INMN3", "rf_in", "mn3_out", "0", 1.492, 5.0, freq_ref_hz),
        "*-- DC blocking capacitor input --",
        "C_DCB_in mn3_out base_pre 10p",
        "*-- R_in3 seri base stabilizasyon (13 ohm) --",
        "R_in3 base_pre base_t 13",
        "*-- Base bias network: VBB -> 100pF byp -> RFC_B (W=0.48 L=17.171 mm) -> base --",
        "C_byp_B vbb 0 100p",
        _tline_segment("RFC_B", "vbb", "base_t", "0", 0.48, 17.171, freq_ref_hz),
        "*-- Transistor (Gummel-Poon) --",
        "* Pinout: C B E1 E2",
        "XQ3 coll_t base_t 0 0 BFP740FESD",
        "*-- Collector bias network: VCC -> 100pF byp -> RFC_C -> collector --",
        "C_byp_C vcc 0 100p",
        _tline_segment("RFC_C", "vcc", "coll_t", "0", 0.48, 17.171, freq_ref_hz),
        "*-- DC blocking capacitor output --",
        "C_DCB_out coll_t out_pre 10p",
        "*-- Output Matching Network: seri 13.46mm + open stub 6.23mm --",
        _tline_segment("OUTMN3_ser", "out_pre", "rf_out", "0", 1.492, 13.46, freq_ref_hz),
        _open_stub("OUTMN3_stub", "rf_out", "0", 1.492, 6.23, freq_ref_hz),
        ".ends stage3_nl",
    ]
    return "\n".join(lines)


def build_testbench_standalone_p1db(
    freq_hz, p_in_dbm, gp_lib_path, t_sim_ns=80, t_step_ps=10
):
    """
    Standalone Stage3 P1dB testi netlist'i.
    Input: 50 ohm sinusoidal source @ freq_hz, V_peak = sqrt(2*P*R)
    DC supplies: VCC=3V, VBB=0.85V
    Transient: settling icin 50 ns, sonra 30 ns analiz (3 GHz Nyquist'in
    cok ustunde, FFT cozunurlugu 1/(30 ns)=33 MHz, yeterli)
    """
    from sim_runner import dbm_to_vpeak

    v_peak = dbm_to_vpeak(p_in_dbm)
    v_src_peak = 2 * v_peak  # Thevenin: kaynak emf'i, 50 ohm/50 ohm bolucu

    netlist = []
    netlist.append(f"* === Stage3 Standalone P1dB test @ {freq_hz/1e9:.3f} GHz, Pin={p_in_dbm:.1f} dBm ===")
    netlist.append('.include "' + str(gp_lib_path).replace(chr(92), "/") + '"')
    netlist.append(build_stage3_subckt(freq_hz, gp_lib_path))
    netlist.append("")
    netlist.append("*-- DC supplies --")
    netlist.append("V_VCC vcc_net 0 3.0")
    netlist.append("V_VBB vbb_net 0 0.84")
    netlist.append("")
    netlist.append("*-- RF source: 50 ohm Thevenin sinusoidal --")
    netlist.append(f"V_src src_int 0 SIN(0 {v_src_peak:.6e} {freq_hz:.6e} 0 0 0)")
    netlist.append("R_src src_int rf_in_node 50")
    netlist.append("")
    netlist.append("*-- DUT --")
    netlist.append("X_dut rf_in_node rf_out_node vcc_net vbb_net stage3_nl")
    netlist.append("")
    netlist.append("*-- 50 ohm load --")
    netlist.append("R_load rf_out_node 0 50")
    netlist.append("")
    netlist.append("*-- Transient analiz --")
    netlist.append(".options reltol=1e-3 abstol=1e-10 vntol=1e-6 chgtol=1e-13")
    netlist.append(".options gmin=1e-12 method=trap")
    netlist.append(".tran {step}p {tmax}n".format(
        step=t_step_ps, tmax=t_sim_ns))
    netlist.append("")
    netlist.append(".end")
    return "\n".join(netlist)


def build_testbench_standalone_twotone(
    freq1_hz, freq2_hz, p_in_dbm_per_tone, gp_lib_path,
    t_sim_ns=200, t_step_ps=10
):
    """
    Standalone Stage3 two-tone OIP3 testi.
    Esit guclu iki sinus, freq1 ve freq2. Cikista fundamental ve IM3
    (2f1-f2, 2f2-f1) bant icinde olcum.
    """
    from sim_runner import dbm_to_vpeak

    v_peak = dbm_to_vpeak(p_in_dbm_per_tone)
    v_src_peak = 2 * v_peak

    netlist = []
    netlist.append(f"* === Stage3 Standalone Two-tone OIP3 test ===")
    netlist.append(f"* f1={freq1_hz/1e9:.4f} GHz, f2={freq2_hz/1e9:.4f} GHz, "
                   f"Pin/tone={p_in_dbm_per_tone:.1f} dBm")
    netlist.append('.include "' + str(gp_lib_path).replace(chr(92), "/") + '"')
    netlist.append(build_stage3_subckt(freq1_hz, gp_lib_path))
    netlist.append("")
    netlist.append("V_VCC vcc_net 0 3.0")
    netlist.append("V_VBB vbb_net 0 0.84")
    netlist.append("")
    netlist.append("*-- Two-tone source: V_src = A*sin(w1 t) + A*sin(w2 t) --")
    netlist.append(f"V_s1 s1 0 SIN(0 {v_src_peak:.6e} {freq1_hz:.6e} 0 0 0)")
    netlist.append(f"V_s2 s2 s1 SIN(0 {v_src_peak:.6e} {freq2_hz:.6e} 0 0 0)")
    netlist.append("R_src s2 rf_in_node 50")
    netlist.append("")
    netlist.append("X_dut rf_in_node rf_out_node vcc_net vbb_net stage3_nl")
    netlist.append("R_load rf_out_node 0 50")
    netlist.append("")
    netlist.append(".options reltol=1e-3 abstol=1e-10 vntol=1e-6 chgtol=1e-13")
    netlist.append(".options gmin=1e-12 method=trap itl4=200")
    netlist.append(".tran {step}p {tmax}n".format(
        step=t_step_ps, tmax=t_sim_ns))
    netlist.append(".end")
    return "\n".join(netlist)


def build_testbench_cascade_p1db(
    freq_hz, p_in_dbm, s21_stage1, s21_stage2, gp_lib_path,
    t_sim_ns=80, t_step_ps=10
):
    """
    Cascade (Stage1+Stage2 lineer + Stage3 nonlinear) P1dB testi.
    """
    from sim_runner import dbm_to_vpeak
    from sparam import linear_transducer_subckt

    v_peak = dbm_to_vpeak(p_in_dbm)
    v_src_peak = 2 * v_peak

    st1_sub, _, _ = linear_transducer_subckt("stage1_lin", s21_stage1)
    st2_sub, _, _ = linear_transducer_subckt("stage2_lin", s21_stage2)

    netlist = []
    netlist.append(f"* === Cascade P1dB test @ {freq_hz/1e9:.3f} GHz, Pin={p_in_dbm:.1f} dBm ===")
    netlist.append('.include "' + str(gp_lib_path).replace(chr(92), "/") + '"')
    netlist.append("")
    netlist.append(st1_sub)
    netlist.append("")
    netlist.append(st2_sub)
    netlist.append("")
    netlist.append(build_stage3_subckt(freq_hz, gp_lib_path))
    netlist.append("")
    netlist.append("V_VCC vcc_net 0 3.0")
    netlist.append("V_VBB vbb_net 0 0.84")
    netlist.append("")
    netlist.append(f"V_src src_int 0 SIN(0 {v_src_peak:.6e} {freq_hz:.6e} 0 0 0)")
    netlist.append("R_src src_int node_in 50")
    netlist.append("")
    netlist.append("*-- Cascade chain --")
    netlist.append("X_st1 node_in node_12 stage1_lin")
    netlist.append("X_st2 node_12 node_23 stage2_lin")
    netlist.append("X_st3 node_23 node_out vcc_net vbb_net stage3_nl")
    netlist.append("")
    netlist.append("R_load node_out 0 50")
    netlist.append("")
    netlist.append(".options reltol=1e-3 abstol=1e-10 vntol=1e-6 chgtol=1e-13")
    netlist.append(".options gmin=1e-12 method=trap")
    netlist.append(".tran {step}p {tmax}n".format(
        step=t_step_ps, tmax=t_sim_ns))
    netlist.append(".end")
    return "\n".join(netlist)


def build_testbench_cascade_twotone(
    freq1_hz, freq2_hz, p_in_dbm_per_tone, s21_stage1, s21_stage2,
    gp_lib_path, t_sim_ns=200, t_step_ps=10
):
    """Cascade two-tone OIP3 testi."""
    from sim_runner import dbm_to_vpeak
    from sparam import linear_transducer_subckt

    v_peak = dbm_to_vpeak(p_in_dbm_per_tone)
    v_src_peak = 2 * v_peak

    st1_sub, _, _ = linear_transducer_subckt("stage1_lin", s21_stage1)
    st2_sub, _, _ = linear_transducer_subckt("stage2_lin", s21_stage2)

    netlist = []
    netlist.append(f"* === Cascade Two-tone OIP3 test ===")
    netlist.append(f"* f1={freq1_hz/1e9:.4f} GHz, f2={freq2_hz/1e9:.4f} GHz, "
                   f"Pin/tone={p_in_dbm_per_tone:.1f} dBm")
    netlist.append('.include "' + str(gp_lib_path).replace(chr(92), "/") + '"')
    netlist.append(st1_sub)
    netlist.append(st2_sub)
    netlist.append(build_stage3_subckt(freq1_hz, gp_lib_path))
    netlist.append("")
    netlist.append("V_VCC vcc_net 0 3.0")
    netlist.append("V_VBB vbb_net 0 0.84")
    netlist.append(f"V_s1 s1 0 SIN(0 {v_src_peak:.6e} {freq1_hz:.6e} 0 0 0)")
    netlist.append(f"V_s2 s2 s1 SIN(0 {v_src_peak:.6e} {freq2_hz:.6e} 0 0 0)")
    netlist.append("R_src s2 node_in 50")
    netlist.append("X_st1 node_in node_12 stage1_lin")
    netlist.append("X_st2 node_12 node_23 stage2_lin")
    netlist.append("X_st3 node_23 node_out vcc_net vbb_net stage3_nl")
    netlist.append("R_load node_out 0 50")
    netlist.append(".options reltol=1e-3 abstol=1e-10 vntol=1e-6 chgtol=1e-13")
    netlist.append(".options gmin=1e-12 method=trap")
    netlist.append(".tran {step}p {tmax}n".format(
        step=t_step_ps, tmax=t_sim_ns))
    netlist.append(".end")
    return "\n".join(netlist)


if __name__ == "__main__":
    gp_lib = Path("/home/claude/lna_nonlinear/data/BFP740FESD_GP.lib").absolute()
    nl = build_testbench_standalone_p1db(2.4e9, -20.0, str(gp_lib))
    print(nl)

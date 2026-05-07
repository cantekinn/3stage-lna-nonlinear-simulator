"""
S-parameter modülü.

Stage1 ve Stage2 küçük-sinyalde lineer çalışıyor, S2P ölçüm verisi
zaten bias'lı. Bu modül:
  1) S2P dosyalarını skrf ile okur
  2) Matching network'leri mikroşerit (Hammerstad-Jensen) ile modeller
  3) Stage1_System ve Stage2_System'i scikit-rf ile cascade hesaplar
  4) 2.4 GHz'de S21 (kompleks, magnitude + faz) çıkartır
  5) ngspice için "lineer transducer" subcircuit'i yazar:
       50 ohm input + voltage gain + 50 ohm output Thevenin

Yaklaşım: tek frekansta (2.4 GHz) ve yakın two-tone (2.399/2.401 GHz)
çalıştığımız için bu transducer dogru sonuc verir. Geniş bant icin
frekans-bagimli model gerekirdi.
"""
import numpy as np
import skrf as rf
from pathlib import Path
from microstrip import microstrip_z0_eeff


def load_s2p(path):
    return rf.Network(str(path))


def _media_for_width(W_mm, H_mm, Er, T_mm, tand, freq):
    """Belirli genislikteki mikroşerit için skrf media döner."""
    Z0, Eeff = microstrip_z0_eeff(W_mm, H_mm, Er, T_mm)
    # Kompleks gamma: alpha (kayıp) + j*beta
    lam0 = 3e8 / freq.f
    alpha_d = (np.pi / lam0) * (Er * (Eeff - 1)) / (np.sqrt(Eeff) * (Er - 1)) * tand
    beta = 2 * np.pi * freq.f * np.sqrt(Eeff) / 3e8
    gamma = alpha_d + 1j * beta
    media = rf.media.DefinedGammaZ0(frequency=freq, z0=50.0, gamma=gamma)
    return media, Z0


def mlin(W_mm, H_mm, L_mm, Er, T_mm, tand, freq):
    """Seri mikroşerit hat -> skrf 2-port."""
    media, Z0 = _media_for_width(W_mm, H_mm, Er, T_mm, tand, freq)
    return media.line(L_mm * 1e-3, unit='m', z0=Z0)


def open_stub(W_mm, H_mm, L_mm, Er, T_mm, tand, freq):
    """Open-circuit shunt stub -> skrf 2-port (shunt eleman)."""
    media, Z0 = _media_for_width(W_mm, H_mm, Er, T_mm, tand, freq)
    line = media.line(L_mm * 1e-3, unit='m', z0=Z0)
    return media.shunt(line ** media.open())


def series_resistor(R, freq):
    """Seri direnç -> skrf 2-port."""
    media = rf.media.DefinedGammaZ0(frequency=freq, z0=50.0,
                                      gamma=1j * 2 * np.pi * freq.f / 3e8)
    return media.resistor(R)


def cascade_stage1(s2p_path, Er=4.4, H_mm=0.8, T_mm=0.035, tand=0.02, freq=None):
    """Stage1_System: InputMN -> 6mA tranzistor -> R_out1(70) -> OutputMN"""
    # Stage1_InputMN: seri 6.6mm W=0.48 + shunt-stub 0.8mm W=1.492
    in_ser = mlin(0.48, H_mm, 6.6, Er, T_mm, tand, freq)
    in_stub = open_stub(1.492, H_mm, 0.8, Er, T_mm, tand, freq)
    inputMN = in_ser ** in_stub

    tr = load_s2p(s2p_path).interpolate(freq)
    R_out1 = series_resistor(70.0, freq)

    # Stage1_OutputMN: seri 22.4mm W=1.492 + shunt-stub 6.466mm W=1.492
    out_ser = mlin(1.492, H_mm, 22.4, Er, T_mm, tand, freq)
    out_stub = open_stub(1.492, H_mm, 6.466, Er, T_mm, tand, freq)
    outputMN = out_ser ** out_stub

    return inputMN ** tr ** R_out1 ** outputMN


def cascade_stage2(s2p_path, Er=4.4, H_mm=0.8, T_mm=0.035, tand=0.02, freq=None):
    """Stage2_System: InputMN -> 20mA tranzistor -> R_out2(55) -> OutputMN"""
    inputMN = mlin(1.492, H_mm, 5.0, Er, T_mm, tand, freq)
    tr = load_s2p(s2p_path).interpolate(freq)
    R_out2 = series_resistor(55.0, freq)
    out_ser = mlin(1.492, H_mm, 21.4, Er, T_mm, tand, freq)
    out_stub = open_stub(1.492, H_mm, 7.33, Er, T_mm, tand, freq)
    outputMN = out_ser ** out_stub
    return inputMN ** tr ** R_out2 ** outputMN


def get_s21_at(ntwk, freq_hz):
    """Kompleks S21 değerini belirli frekansta interpolasyonla al."""
    f_ghz = freq_hz / 1e9
    n = ntwk.interpolate(rf.Frequency.from_f([f_ghz], unit='GHz'))
    return complex(n.s[0, 1, 0])


def linear_transducer_subckt(name, s21_complex, z0=50.0):
    """
    Lineer transducer ngspice subcircuit'i.
    Port: n1 (in), n2 (out). Gnd: 0 (üst seviyeden gelir).
    Model:
      - Input port: R_in = 50 ohm (S11=0 varsayımı, lineer rejim)
      - Voltage gain: VCVS, gain = 2*|S21| (Thevenin/source bölücü için)
      - Output Thevenin direnci: 50 ohm
    50 ohm yük varsa: V_load / V_in = |S21|, güç kazancı = |S21|^2

    Faz şu an ihmal: P1dB skaler, OIP3 two-tone'da iki tone arası faz
    farkı kritik degil cunku 2 kHz farkla baglanti var.
    """
    mag = abs(s21_complex)
    s21_db = 20 * np.log10(mag) if mag > 0 else -200.0
    phase_deg = np.degrees(np.angle(s21_complex))

    lines = [
        f"* Linear transducer {name}: |S21|={s21_db:.2f} dB, ang={phase_deg:.1f} deg",
        f".subckt {name} n_in n_out",
        f"R_in n_in 0 {z0}",
        f"E_amp ampout 0 n_in 0 {2*mag:.6e}",
        f"R_out_th ampout n_out {z0}",
        f".ends {name}",
    ]
    return "\n".join(lines), s21_db, phase_deg


if __name__ == "__main__":
    freq = rf.Frequency(2.0, 2.8, 81, 'GHz')

    s2p_6 = Path('/home/claude/lna_nonlinear/data/BFP740FESD_6mA.s2p')
    s2p_20 = Path('/home/claude/lna_nonlinear/data/BFP740FESD_20mA.s2p')

    if not (s2p_6.exists() and s2p_20.exists()):
        print(f"S2P dosyaları eksik: {s2p_6}, {s2p_20}")
    else:
        st1 = cascade_stage1(s2p_6, freq=freq)
        st2 = cascade_stage2(s2p_20, freq=freq)

        s21_1 = get_s21_at(st1, 2.4e9)
        s21_2 = get_s21_at(st2, 2.4e9)

        print(f"Stage1 (6mA, MN dahil)  @ 2.4 GHz: "
              f"|S21|={20*np.log10(abs(s21_1)):.2f} dB, "
              f"ang={np.degrees(np.angle(s21_1)):.1f} deg")
        print(f"Stage2 (20mA, MN dahil) @ 2.4 GHz: "
              f"|S21|={20*np.log10(abs(s21_2)):.2f} dB, "
              f"ang={np.degrees(np.angle(s21_2)):.1f} deg")

        # Subcircuit ornegi
        sub1, db1, ph1 = linear_transducer_subckt("stage1_lin", s21_1)
        print("---")
        print(sub1)

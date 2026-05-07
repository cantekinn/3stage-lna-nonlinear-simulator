"""
Hammerstad-Jensen mikroşerit hat hesaplayıcı.
W, H (mm), Er, frekans (Hz) -> Z0 (ohm), Eeff, electrical length (rad)
Stub'lar ve seri hatlar için ngspice LTRA modeli parametreleri üretir.
"""
import numpy as np

C0 = 2.99792458e8  # m/s


def microstrip_z0_eeff(W_mm, H_mm, Er, T_mm=0.035):
    """
    Hammerstad-Jensen kapalı formuller (frekanssız, kalın iletken düzeltmeli).
    Returns: Z0 (ohm), Eeff (boyutsuz)
    """
    W = W_mm * 1e-3
    H = H_mm * 1e-3
    T = T_mm * 1e-3

    # Kalın iletken düzeltmesi (W -> Weff)
    if T > 0:
        if W / H >= 1.0 / (2 * np.pi):
            dW = (T / np.pi) * (1 + np.log(2 * H / T))
        else:
            dW = (T / np.pi) * (1 + np.log(4 * np.pi * W / T))
        W = W + dW

    u = W / H

    # Hammerstad-Jensen Eeff
    a = 1 + (1 / 49) * np.log((u**4 + (u / 52) ** 2) / (u**4 + 0.432)) + \
        (1 / 18.7) * np.log(1 + (u / 18.1) ** 3)
    b = 0.564 * ((Er - 0.9) / (Er + 3)) ** 0.053
    Eeff = (Er + 1) / 2 + (Er - 1) / 2 * (1 + 10 / u) ** (-a * b)

    # Hammerstad-Jensen Z0
    fu = 6 + (2 * np.pi - 6) * np.exp(-((30.666 / u) ** 0.7528))
    Z01 = (60 / np.sqrt(Eeff)) * np.log(fu / u + np.sqrt(1 + (2 / u) ** 2))

    return Z01, Eeff


def microstrip_electrical(W_mm, H_mm, L_mm, Er, freq_hz, T_mm=0.035, tand=0.02):
    """
    Mikroşerit hatın elektriksel parametreleri.
    Returns: dict(Z0, Eeff, beta, alpha_db_per_m, theta_rad, td_s)
        Z0: ohm
        beta: rad/m (faz sabiti)
        alpha: dB/m (kayıp) - sadece dielektrik kaybı, iletken ihmal
        theta: bL elektriksel uzunluk (rad)
        td: zaman gecikmesi (s) - ngspice LTRA için
    """
    Z0, Eeff = microstrip_z0_eeff(W_mm, H_mm, Er, T_mm)
    lam0 = C0 / freq_hz
    lam_g = lam0 / np.sqrt(Eeff)
    beta = 2 * np.pi / lam_g
    L_m = L_mm * 1e-3
    theta = beta * L_m

    # Dielektrik kaybı (Np/m -> dB/m)
    # alpha_d = (pi/lam0) * (Er*(Eeff-1))/(sqrt(Eeff)*(Er-1)) * tand
    alpha_d_np = (np.pi / lam0) * (Er * (Eeff - 1)) / (np.sqrt(Eeff) * (Er - 1)) * tand
    alpha_db_per_m = alpha_d_np * 8.686

    # Zaman gecikmesi (LTRA için)
    vp = C0 / np.sqrt(Eeff)
    td = L_m / vp

    return {
        "Z0": Z0,
        "Eeff": Eeff,
        "beta": beta,
        "alpha_db_per_m": alpha_db_per_m,
        "theta_rad": theta,
        "theta_deg": np.degrees(theta),
        "td_s": td,
        "L_m": L_m,
    }


def ngspice_tline(name, n1, n2, gnd, W_mm, H_mm, L_mm, Er, freq_hz, T_mm=0.035, tand=0.02):
    """
    Mikroşerit hatı ngspice TLINE (lossy) elemanı olarak yazar.
    LTRA modeli ngspice 42'de mevcuttur.
    Returns: ngspice satırı (string), parametre dict
    """
    p = microstrip_electrical(W_mm, H_mm, L_mm, Er, freq_hz, T_mm, tand)
    Z0 = p["Z0"]
    td = p["td_s"]
    # ngspice lossless tline (T): Tname n1 gnd n2 gnd Z0=... TD=...
    line = f"T{name} {n1} {gnd} {n2} {gnd} Z0={Z0:.4f} TD={td:.6e}"
    return line, p


def ngspice_open_stub(name, n1, gnd, W_mm, H_mm, L_mm, Er, freq_hz, T_mm=0.035, tand=0.02):
    """
    Open-circuit shunt stub: bir ucu n1, diğer ucu boşta.
    ngspice'ta yine T elemanı, uzak ucu yüksek empedansa baglıyoruz (1G ohm).
    """
    p = microstrip_electrical(W_mm, H_mm, L_mm, Er, freq_hz, T_mm, tand)
    Z0 = p["Z0"]
    td = p["td_s"]
    open_node = f"stub_{name}_open"
    lines = [
        f"T{name} {n1} {gnd} {open_node} {gnd} Z0={Z0:.4f} TD={td:.6e}",
        f"Ropen_{name} {open_node} {gnd} 1e9",
    ]
    return "\n".join(lines), p


if __name__ == "__main__":
    # Hızlı doğrulama: 50 ohm hat W=1.492 mm @ FR4 h=0.8mm
    p1 = microstrip_electrical(1.492, 0.8, 10.0, 4.4, 2.4e9)
    print(f"W=1.492mm: Z0={p1['Z0']:.2f} ohm, Eeff={p1['Eeff']:.3f}, "
          f"L=10mm -> theta={p1['theta_deg']:.1f} deg")
    p2 = microstrip_electrical(0.48, 0.8, 17.171, 4.4, 2.4e9)
    print(f"W=0.48mm:  Z0={p2['Z0']:.2f} ohm, Eeff={p2['Eeff']:.3f}, "
          f"L=17.171mm -> theta={p2['theta_deg']:.1f} deg")

"""
ngspice simulator wrapper.
  - Verilen netlist'i dosyaya yazar
  - ngspice'i batch modda calistirir (-b flag)
  - Cikan .raw dosyasini okur (binary)
  - Numpy array olarak transient sonuclari doner

Transient + FFT ile P1dB ve OIP3 cikarmak icin yardimcilar.
"""
import subprocess
import numpy as np
from pathlib import Path
import struct


def run_ngspice(netlist_text, work_dir, name="sim"):
    """
    Netlist'i work_dir/name.cir olarak yaz, ngspice -b ile calistir.
    Sonuc .raw dosyasi -> numpy array dict.
    """
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    cir_path = work_dir / f"{name}.cir"
    raw_path = work_dir / f"{name}.raw"
    log_path = work_dir / f"{name}.log"

    # Netlist sonuna .end ekle (yoksa)
    if ".end" not in netlist_text.lower():
        netlist_text = netlist_text + "\n.end\n"

    cir_path.write_text(netlist_text)

    cmd = ["ngspice", "-b", "-o", str(log_path), "-r", str(raw_path), str(cir_path)]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)

    if result.returncode != 0:
        log = log_path.read_text() if log_path.exists() else ""
        raise RuntimeError(
            f"ngspice basarisiz (rc={result.returncode}):\n"
            f"STDOUT: {result.stdout}\nSTDERR: {result.stderr}\nLOG:\n{log}"
        )

    return parse_raw(raw_path)


def parse_raw(raw_path):
    """
    ngspice binary .raw dosyasini parse et.
    Returns: dict {var_name: numpy.ndarray}
    """
    with open(raw_path, "rb") as f:
        # Header ASCII, "Binary:" diyene kadar oku
        header_lines = []
        line = b""
        while True:
            byte = f.read(1)
            if not byte:
                break
            if byte == b"\n":
                line_str = line.decode("ascii", errors="replace").strip()
                header_lines.append(line_str)
                if line_str.lower().startswith("binary:"):
                    break
                line = b""
            else:
                line += byte

        # Header'dan No. Variables, No. Points, Variables listesini cek
        n_vars = 0
        n_points = 0
        var_names = []
        flags = ""
        in_var_block = False
        for h in header_lines:
            if h.lower().startswith("no. variables:"):
                n_vars = int(h.split(":")[1].strip())
            elif h.lower().startswith("no. points:"):
                n_points = int(h.split(":")[1].strip())
            elif h.lower().startswith("flags:"):
                flags = h.split(":")[1].strip().lower()
            elif h.lower().startswith("variables:"):
                in_var_block = True
                continue
            elif in_var_block:
                parts = h.split()
                if len(parts) >= 2 and parts[0].isdigit():
                    var_names.append(parts[1])
                    if len(var_names) >= n_vars:
                        in_var_block = False

        # Binary data: real veya complex
        is_complex = "complex" in flags
        dtype_count = n_vars * n_points * (2 if is_complex else 1)
        data = np.fromfile(f, dtype=np.float64, count=dtype_count)
        if is_complex:
            data = data.view(np.complex128)

        # Reshape: data layout is [point0_var0, point0_var1, ..., point1_var0, ...]
        data = data.reshape((n_points, n_vars)).T  # shape: (n_vars, n_points)

        result = {name: data[i] for i, name in enumerate(var_names)}
        return result


def extract_tone_power(t, v_signal, freq, R_load=50.0, window="hann"):
    """
    Zamansal sinyalden belirli bir frekanstaki tone'un gücünü cikar.
    t, v_signal: numpy array (essit aralikli olmali, transient'tan)
    freq: ilgilenilen tone frekansi (Hz)
    R_load: yuk empedansi
    Returns: P_dBm at frekans
    """
    n = len(t)
    if n < 32:
        return -200.0
    dt_samples = np.diff(t)
    if np.std(dt_samples) / np.mean(dt_samples) > 0.05:
        t_uniform = np.linspace(t[0], t[-1], n)
        v_uniform = np.interp(t_uniform, t, v_signal)
        t = t_uniform
        v_signal = v_uniform

    dt = t[1] - t[0]

    # Daha iyi bin cozunurlugu icin: pencereyi tone periyodunun tam katina yuvarla
    # (FFT spektral sızıntıyı azaltır, IM3 ve fundamental ayrıştırılır)
    period = 1.0 / freq
    n_periods = int((t[-1] - t[0]) / period)
    if n_periods >= 8:
        n_samples_window = int(n_periods * period / dt)
        n_samples_window = min(n_samples_window, n)
        v_signal = v_signal[:n_samples_window]
        n = n_samples_window

    if window == "blackmanharris":
        # Daha iyi yan-lob bastirma (IM3 olcumu icin)
        try:
            from scipy.signal.windows import blackmanharris
            w = blackmanharris(n)
        except ImportError:
            w = np.hanning(n)
        cg = np.mean(w)
    elif window == "hann":
        w = np.hanning(n)
        cg = np.mean(w)
    else:
        w = np.ones(n)
        cg = 1.0

    v_win = v_signal * w
    V = np.fft.rfft(v_win) / (n * cg / 2)
    freqs = np.fft.rfftfreq(n, dt)

    idx = np.argmin(np.abs(freqs - freq))
    # Komsu binlerin pikini al
    lo = max(0, idx - 1)
    hi = min(len(V), idx + 2)
    V_peak = np.max(np.abs(V[lo:hi]))

    V_rms = V_peak / np.sqrt(2)
    P_watts = V_rms**2 / R_load
    P_dbm = 10 * np.log10(P_watts * 1000) if P_watts > 0 else -200.0
    return P_dbm


def dbm_to_vpeak(p_dbm, R=50.0):
    """dBm -> peak voltage (50 ohm sistemde)."""
    p_w = 10 ** (p_dbm / 10) / 1000
    v_rms = np.sqrt(p_w * R)
    return v_rms * np.sqrt(2)


def vpeak_to_dbm(v_peak, R=50.0):
    """Peak voltage -> dBm."""
    v_rms = v_peak / np.sqrt(2)
    p_w = v_rms**2 / R
    return 10 * np.log10(p_w * 1000) if p_w > 0 else -200.0


if __name__ == "__main__":
    # Hızlı sanity check: 1 mW (0 dBm) 50 ohm -> peak voltage
    vp = dbm_to_vpeak(0)
    print(f"0 dBm in 50 ohm -> Vpeak = {vp*1000:.2f} mV   (beklenen 316 mV)")
    pp = vpeak_to_dbm(vp)
    print(f"Round-trip: {pp:.2f} dBm")

"""
Sonuc grafikleri:
  - Pin vs Pout + 1 dB sıkışma noktasi (her test icin)
  - Two-tone fundamental + IM3 + OIP3 ekstrapolasyonu (her test icin)
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def plot_p1db(pin, pout, gain, p1db_in, g_lin, p1db_out, title, fname):
    """Pin vs Pout grafigi, P1dB isareti, ideal lineer cizgisi."""
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.5))

    # Pin vs Pout
    ax = axs[0]
    ax.plot(pin, pout, "o-", color="C0", label="Simulasyon", markersize=6)
    if p1db_in is not None:
        # Ideal lineer cizgi
        pin_lin = np.linspace(pin.min(), pin.max(), 50)
        pout_lin = pin_lin + g_lin
        ax.plot(pin_lin, pout_lin, "--", color="C2",
                alpha=0.6, label=f"Ideal lineer (Gp={g_lin:.1f} dB)")
        ax.axvline(p1db_in, color="C3", linestyle=":", alpha=0.7)
        ax.axhline(p1db_out, color="C3", linestyle=":", alpha=0.7)
        ax.plot([p1db_in], [p1db_out], "rs", markersize=10,
                label=f"P1dB: Pin={p1db_in:.1f} dBm, Pout={p1db_out:.1f} dBm")
    ax.set_xlabel("Input Power (dBm)")
    ax.set_ylabel("Output Power (dBm)")
    ax.set_title("Pin vs Pout")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower right", fontsize=9)

    # Gain vs Pin
    ax = axs[1]
    ax.plot(pin, gain, "o-", color="C0", markersize=6)
    if p1db_in is not None:
        ax.axhline(g_lin, color="C2", linestyle="--", alpha=0.6,
                   label=f"G_lineer = {g_lin:.2f} dB")
        ax.axhline(g_lin - 1, color="C3", linestyle=":", alpha=0.6,
                   label=f"-1 dB seviyesi")
        ax.axvline(p1db_in, color="C3", linestyle=":", alpha=0.7,
                   label=f"P1dB_in = {p1db_in:.1f} dBm")
    ax.set_xlabel("Input Power (dBm)")
    ax.set_ylabel("Power Gain (dB)")
    ax.set_title("Power Gain vs Pin")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower left", fontsize=9)

    fig.suptitle(title, fontsize=13, fontweight="bold")
    fig.tight_layout()
    fig.savefig(fname, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {fname}")


def plot_oip3(pin, p_fund, p_im3, iip3, oip3, title, fname):
    """Two-tone fundamental ve IM3, ekstrapolasyon ile OIP3."""
    fig, ax = plt.subplots(figsize=(8, 6))

    ax.plot(pin, p_fund, "o-", color="C0", markersize=7,
            label="Fundamental (f1, f2 ort.)")
    ax.plot(pin, p_im3, "s-", color="C3", markersize=7,
            label="IM3 (2f1-f2, 2f2-f1 ort.)")

    if iip3 is not None and oip3 is not None:
        # Ekstrapolasyon cizgileri
        pin_ext = np.linspace(min(pin.min(), iip3 - 10),
                                max(pin.max(), iip3 + 5), 100)
        # Lineer rejimde Gp = Pfund - Pin (en dusuk Pin'den al)
        g_lin = p_fund[0] - pin[0]
        fund_line = pin_ext + g_lin
        im3_line = 3 * pin_ext + (g_lin - 2 * iip3) * 1  # slope 3
        # IM3 line: P_im3 = 3*Pin + b, where (iip3, oip3) noktasinda kesisir
        # oip3 = iip3 + g_lin (fundamental)
        # oip3 = 3*iip3 + b (im3) => b = oip3 - 3*iip3
        b_im3 = oip3 - 3 * iip3
        im3_line = 3 * pin_ext + b_im3

        ax.plot(pin_ext, fund_line, "--", color="C0", alpha=0.5,
                label="Fundamental ekstrapolasyon (slope=1)")
        ax.plot(pin_ext, im3_line, "--", color="C3", alpha=0.5,
                label="IM3 ekstrapolasyon (slope=3)")
        ax.plot([iip3], [oip3], "k*", markersize=18, zorder=10,
                label=f"IP3: IIP3={iip3:.1f}, OIP3={oip3:.1f} dBm")

    ax.set_xlabel("Input Power per Tone (dBm)")
    ax.set_ylabel("Output Power (dBm)")
    ax.set_title(title, fontsize=13, fontweight="bold")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="lower right", fontsize=9)
    ax.set_ylim(bottom=max(p_im3.min() - 20, -100))

    fig.tight_layout()
    fig.savefig(fname, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {fname}")


def plot_summary(results, fname):
    """
    Tum sonuçlari ozetleyen tablo grafigi.
    results: list of (label, p1db_in, p1db_out, g_lin, iip3, oip3)
    """
    fig, ax = plt.subplots(figsize=(10, 3 + 0.5 * len(results)))
    ax.axis("off")

    # Tablo verileri
    headers = ["Test", "G_lin (dB)", "P1dB_in (dBm)", "P1dB_out (dBm)",
                "IIP3 (dBm)", "OIP3 (dBm)", "OIP3-P1dB (dB)"]
    rows = []
    for label, p1in, p1out, glin, iip3, oip3 in results:
        oip3_p1db = (oip3 - p1out) if (oip3 is not None and p1out is not None) else None
        rows.append([
            label,
            f"{glin:.2f}" if glin is not None else "-",
            f"{p1in:.2f}" if p1in is not None else "-",
            f"{p1out:.2f}" if p1out is not None else "-",
            f"{iip3:.2f}" if iip3 is not None else "-",
            f"{oip3:.2f}" if oip3 is not None else "-",
            f"{oip3_p1db:.2f}" if oip3_p1db is not None else "-",
        ])

    table = ax.table(cellText=rows, colLabels=headers, loc="center",
                       cellLoc="center", colColours=["#dde"] * len(headers))
    table.auto_set_font_size(False)
    table.set_fontsize(10)
    table.scale(1, 1.8)
    ax.set_title("LNA Nonlinear Performance Summary @ 2.4 GHz",
                  fontsize=14, fontweight="bold", pad=20)
    fig.tight_layout()
    fig.savefig(fname, dpi=140, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> {fname}")

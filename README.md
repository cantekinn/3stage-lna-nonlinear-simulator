# LNA Nonlinear Simulation (Python + ngspice)

2.4 GHz üç katlı BFP740FESD LNA için P1dB ve OIP3 simülasyonu.
AWR Microwave Office'te Harmonic Balance kurulamadığı durumda
Python + ngspice tabanlı alternatif.

## Yapı

```
lna_nonlinear/
├── main.py                # Ana orkestratör - tek komutla 4 testi çalıştırır
├── src/
│   ├── microstrip.py      # Hammerstad-Jensen Z0/Eeff hesabı
│   ├── sparam.py          # S2P okuma, cascade S21 hesabı (skrf)
│   ├── netlist.py         # ngspice netlist üretici (Stage3 + cascade)
│   ├── sim_runner.py      # ngspice subprocess wrapper, FFT tone extraction
│   ├── measure.py         # P1dB ve OIP3 sweep + interpolasyon
│   └── plotting.py        # Matplotlib grafikleri
├── data/
│   ├── BFP740FESD_GP.lib  # Gummel-Poon SPICE modeli (Infineon, v2.1)
│   ├── BFP740FESD_6mA.s2p   # Bias'lı S-parametre verisi (Stage1)
│   ├── BFP740FESD_20mA.s2p  # (Stage2)
│   └── BFP740FESD_30mA.s2p  # (referans, Stage3 nonlinear modelle simule)
├── sim/                   # ngspice çıktıları (.cir, .raw, .log)
└── outputs/               # Final PNG grafikleri ve özet tablo
```

## Kurulum

### 1. ngspice

**Linux (Ubuntu/Debian):**
```bash
sudo apt-get install ngspice
```

**Windows:**
```powershell
winget install ngspice
```
veya http://ngspice.sourceforge.net/download.html adresinden indir.

**macOS:**
```bash
brew install ngspice
```

ngspice'ın PATH'te olduğundan emin ol:
```bash
ngspice -v
```

### 2. Python paketleri

```bash
pip install scikit-rf numpy scipy matplotlib
```

Python 3.10+ gerekli.

## S2P Dosyalari

`data/` klasörüne Infineon'dan indirdiğin BFP740FESD S-parameter dosyalarını koy:
- `BFP740FESD_6mA.s2p` (V_CE=3V, I_C=6mA)
- `BFP740FESD_20mA.s2p` (V_CE=3V, I_C=20mA)
- `BFP740FESD_30mA.s2p` (V_CE=3V, I_C=30mA)

Infineon sayfasi: https://www.infineon.com/cms/en/product/rf/rf-transistor/

## Calistirma

```bash
cd lna_nonlinear
python3 main.py
```

Yaklasik 1-3 dakika surer (4 test, her biri 5-10 Pin noktasi). Cikti:

```
outputs/
├── 00_summary.png            # Tum sonuclarin tablosu
├── 01_stage3_p1db.png        # Stage3 standalone P1dB grafigi (2 panel)
├── 02_stage3_oip3.png        # Stage3 standalone OIP3 ekstrapolasyon
├── 03_cascade_p1db.png       # Cascade P1dB
└── 04_cascade_oip3.png       # Cascade OIP3
```

## Tasarim Parametreleri

`main.py` icinde duzenleyebilirsin:

| Parametre | Deger | Aciklama |
|---|---|---|
| `FREQ_CENTER` | 2.4 GHz | Calisma frekansi |
| `F1`, `F2` | 2.395, 2.405 GHz | Two-tone (10 MHz aralik) |
| `PIN_P1DB_STANDALONE` | -30 ila +2 dBm | Stage3 P1dB taramasi |
| `PIN_OIP3_STANDALONE` | -25 ila -7 dBm | Stage3 OIP3 taramasi |
| `PIN_P1DB_CASCADE` | -55 ila -34 dBm | Cascade P1dB taramasi |
| `PIN_OIP3_CASCADE` | -50 ila -37 dBm | Cascade OIP3 taramasi |

Substrat (FR4) parametreleri `src/netlist.py` icinde:
- `SUB_ER = 4.4`, `SUB_H = 0.8 mm`, `SUB_T = 0.035 mm`, `SUB_TAND = 0.02`

DC supply degerleri ve VBB de aynı dosyada (`build_stage3_subckt` fonksiyonu).

## Onemli Notlar

### VBB Fine-tune

`VBB = 0.85 V` ile baslangic. Bu degerle Gummel-Poon modeli I_C ≈ 38 mA
veriyor. Sen kendi AWR projende I_C tam 30 mA'a denk gelecek sekilde
VBB'yi ayarlamis olabilirsin. `src/netlist.py`'da `V_VBB` degerini
gerek olursa duzelt:

```python
netlist.append("V_VBB vbb_net 0 0.85")  # Bu degeri degistir
```

Ya da once DC OP testi calistir, I_C'yi kontrol et:
```bash
python3 tests/test_dc.py
```

### Mimari

- **Stage1 ve Stage2:** Bias'li S2P verisi kullanildi, kucuk-sinyal lineer
  rejim varsayildi. scikit-rf ile matching network + S2P cascade hesaplandi,
  2.4 GHz'de tek bir kompleks S21 cikartilip ngspice'a behavioral
  transducer (VCVS + 50Ω Thevenin) olarak gomuldu. Bu yaklasim genis
  bantta dogru olmazdi, ancak 2.4 GHz tek-tone ve yakin two-tone
  (10 MHz aralik) icin yeterli dogruluktadir.
- **Stage3:** Tam Gummel-Poon nonlinear transistor + bias + matching
  network ngspice'ta. Nonlineerlik buradan gelir (P1dB, OIP3).

### Convergence

Cok dusuk Pin (-50 dBm altinda cascade icin, -30 dBm altinda standalone
icin) durumlarinda ngspice transient'ta zaman zaman timestep too small
hatasi verir. Bu noktalar simulasyon listesinde atlanir. Daha cok nokta
gerekirse `.tran` step'i kucult veya `.options reltol`'u gevset.

### AWR ile Karsilastirma

AWR'de kucuk-sinyal S21 sonuçlarinla karsilastir:
- Stage1 (MN dahil) S21 @ 2.4 GHz
- Stage2 (MN dahil) S21 @ 2.4 GHz
- Cascade toplam S21

Buradaki sayilar AWR'ninkilere yakin olmali (~1 dB icinde). Sapma varsa
substrat parametreleri, MN boyutlari, veya S2P interpolasyon farkindan
gelir.

## Tek tek modulleri test

Her modul kendi basina calistirilabilir:

```bash
python3 src/microstrip.py     # Z0 hesabi sanity (50 ohm hatti dogrula)
python3 src/sparam.py         # Cascade S21 hesabi
python3 src/netlist.py        # Ornek netlist olustur (stdout)
python3 src/sim_runner.py     # dBm/Volt donusum sanity
python3 src/measure.py        # Hizli P1dB sweep
python3 tests/test_dc.py      # DC operating point dogrulama
```

## Veri Akisi

1. `main.py` → S2P okur, cascade S21 hesaplar (skrf)
2. Her test icin `netlist.py` ngspice netlist'i uretir
3. `sim_runner.py` ngspice'i batch modda calistirir, .raw dosyasi okur
4. `measure.py` FFT ile tone gucleri cikarir
5. `plotting.py` PNG grafikleri uretir
6. Sonuclar `outputs/` klasorune yazilir

## Bilinen Sinirlamalar

- Lineer transducer modeli faz bilgisini dahil etmez (sadece magnitude).
  Tek-tone P1dB icin bu sorun degil. Two-tone'da tone'lar arasi faz
  iliskisi onemli olabilir, ama 10 MHz aralik ile ihmal edilebilir.
- Mikroşerit modeli lossless (sadece dielektrik kayip dahil). Iletken
  kayiplari (skin effect) yok. 2.4 GHz'de etkisi <1 dB.
- Substrat (FR4) tek katmanli, viasiz model. PCB layout etkileri yok.
- Two-tone aralik 10 MHz olmak zorunda. Daha az verirsen FFT bin'i
  IM3'u fundamental'dan ayiramaz. Daha cok verirsen Stage3 MN'in
  frekans cevabi degisir.

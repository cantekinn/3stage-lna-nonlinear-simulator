"""
Stage3 DC operating point dogrulamasi.
Beklenen: I_C ~ 30 mA, V_CE ~ 3 V
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from pathlib import Path
from netlist import build_stage3_subckt
from sim_runner import run_ngspice

ROOT = Path(__file__).parent.parent.absolute()
gp_lib_path = ROOT / 'data' / 'BFP740FESD_GP.lib'
gp_lib = str(gp_lib_path).replace(chr(92), '/')

nl = []
nl.append('* === Stage3 DC operating point ===')
nl.append('.include "' + gp_lib + '"')
nl.append(build_stage3_subckt(2.4e9, gp_lib))
nl.append('V_VCC vcc_net 0 3.0')
nl.append('V_VBB vbb_net 0 0.84')
nl.append('V_src rf_in_node 0 0')
nl.append('X_dut rf_in_node rf_out_node vcc_net vbb_net stage3_nl')
nl.append('R_load rf_out_node 0 50')
nl.append('.op')
nl.append('.end')

work = ROOT / 'sim'
try:
    result = run_ngspice('\n'.join(nl), work, name='dc_op')
    ic = -float(result['i(v_vcc)'][0]) * 1000
    ib = -float(result['i(v_vbb)'][0]) * 1000
    vc = float(result['v(x_dut.coll_t)'][0])
    print('DC Operating Point:')
    print(f'  I_C         = {ic:.2f} mA   (hedef ~30 mA)')
    print(f'  I_B         = {ib:.3f} mA')
    if ib > 0:
        print(f'  Beta        = {ic/ib:.1f}')
    print(f'  V_collector = {vc:.3f} V')
    print()
    if 28 <= ic <= 32:
        print('  ==> Tamam, I_C hedef araliginda. main.py calistirabilirsin.')
    else:
        print(f'  ==> I_C hedeften farkli. src/netlist.py icinde "V_VBB vbb_net 0 0.84"')
        print(f'      degerini ayarla. I_C cok dusukse VBB artir, cok yuksekse azalt.')
        print(f'      Her 0.005 V degisim yaklasik 3-5 mA I_C degistirir.')
except Exception as e:
    print(f'HATA: {e}')

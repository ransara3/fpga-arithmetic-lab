"""Launch isolated Vivado processes, preserve logs, and reuse original self-checking TBs."""
import argparse, datetime, hashlib, json, os, re, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
ARCHS = ['multiplier_shift_add', 'multiplier_radix4', 'divider_restoring', 'divider_two_step', 'matrix_multiplier']
def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--vivado', required=True)
    p.add_argument('--architecture', choices=['all']+ARCHS, default='all')
    p.add_argument('--configuration', choices=['default'], default='default', help='Only verified hardware configuration; runtime modes are simulated')
    p.add_argument('--clock-period', type=float, default=10.)
    p.add_argument('--synthesis-only', action='store_true')
    p.add_argument('--skip-simulation', action='store_true')
    a=p.parse_args()
    if a.clock_period <= 0 or not __import__('math').isfinite(a.clock_period): p.error('clock period must be finite and positive')
    stamp=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=5, minutes=30))).strftime('%Y%m%d_%H%M%S_%f')
    run=ROOT/'reports'/'runs'/stamp; run.mkdir(parents=True)
    archs=ARCHS if a.architecture=='all' else [a.architecture]
    manifest={'run':stamp,'part':'xc7z010clg400-1','clock_period_ns':a.clock_period,'mode':'synthesis' if a.synthesis_only else 'implementation','architectures':archs,'sources':{str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in list((ROOT/'rtl').glob('*.v'))+list((ROOT/'tb').glob('*.v'))},'command':sys.argv,'analysis_sources':{str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (ROOT/'scripts').glob('*') if f.is_file()}}
    (run/'manifest.json').write_text(json.dumps(manifest,indent=2))
    failed=False
    for arch in archs:
        out=run/arch/'default'; logs=out/'logs'; logs.mkdir(parents=True)
        print(f'Running {arch}: {out}',flush=True)
        with (logs/'console.log').open('w') as log:
            result=subprocess.run([a.vivado,'-mode','batch','-notrace','-source',str(ROOT/'scripts/run_performance_analysis.tcl'),'-log',str(logs/'vivado.log'),'-journal',str(logs/'vivado.jou'),'-tclargs',arch,str(out),str(a.clock_period),manifest['mode']],cwd=logs,stdout=log,stderr=subprocess.STDOUT)
        failed |= result.returncode != 0
        if not (out/'status.tsv').exists(): (out/'status.tsv').write_text(f'state\tstage\treason\nfailed\tlaunch\tVivado exited {result.returncode}\n')
        if not a.skip_simulation:
            try: simulate(arch,out,a.vivado)
            except Exception as e:
                failed=True; (out/'simulation/error.txt').write_text(str(e)); print(f'Simulation failed: {e}',flush=True)
        print(f'{arch}: Vivado exit {result.returncode}',flush=True)
    with (run/'summary_generation.log').open('w') as log:
        result=subprocess.run([sys.executable,str(ROOT/'scripts/extract_performance_metrics.py'),str(run)],stdout=log,stderr=subprocess.STDOUT)
    if result.returncode: print((run/'summary_generation.log').read_text(),file=sys.stderr)
    if result.returncode == 0:
        with (run/'validation.log').open('w') as log:
            validation=subprocess.run([sys.executable,str(ROOT/'scripts/validate_performance_results.py'),str(run)],stdout=log,stderr=subprocess.STDOUT)
        failed |= validation.returncode != 0
        if validation.returncode: print((run/'validation.log').read_text(),file=sys.stderr)
    print(f'Reports: {run}',flush=True)
    return 1 if failed or result.returncode else 0

def simulate(arch,out,vivado):
    sim=out/'simulation'; sim.mkdir(exist_ok=True)
    tb='tb_matrix_multiplier' if arch=='matrix_multiplier' else ('tb_multiplier' if arch.startswith('multiplier') else 'tb_divider')
    bindir=Path(vivado).parent
    commands=[['xvlog',*[str(f) for f in sorted((ROOT/'rtl').glob('*.v'))],str(ROOT/'tb'/f'{tb}.v'),'--log','functional_compile.tool.log'],['xelab','--timescale','1ns/1ps',tb,'-s',tb,'--log','functional_elaborate.tool.log'],['xsim',tb,'-runall','--log','functional_simulation.tool.log']]
    for command in commands:
        with (sim/f'{command[0]}.log').open('w') as f:
            r=subprocess.run([str(bindir/command[0]),*command[1:]],cwd=sim,stdout=f,stderr=subprocess.STDOUT)
        if r.returncode: raise RuntimeError(f'{command[0]} exited {r.returncode}; see simulation logs')
    text=(sim/'xsim.log').read_text()
    if re.search(r'FAIL|FATAL|ERROR:',text) or f'PASS {tb}: all cases' not in text: raise RuntimeError('Self-checking testbench failed')
    rows=[]
    if arch=='matrix_multiplier':
        for case,size,cycles in re.findall(r'PASS test_id=(\d+) size=(\d+) cycles=(\d+)',text):
            rows.append(dict(test_id=int(case),runtime_operand_width=8,matrix_size=int(size),execution_cycles=int(cycles),operation='valid' if int(size) else 'invalid_mode'))
    else:
        for case,mode,base,fast in re.findall(r'PASS test_id=(\d+) mode=([01]+) cycles baseline=(\d+) fast=(\d+)',text):
            width={0:8,1:16,2:32,3:64,4:128}.get(int(mode,2))
            cycles=int(fast if arch in ['multiplier_radix4','divider_two_step'] else base)
            operation='invalid_mode' if width is None else ('divide_by_zero' if arch.startswith('divider') and (int(case) in [12,22,32,42,52,73,74]) else 'valid')
            rows.append(dict(test_id=int(case),runtime_operand_width=width,matrix_size=None,execution_cycles=cycles,operation=operation))
    if not rows: raise RuntimeError('No cycle measurements found')
    defines=['-d',f'CORE={arch}']
    if arch=='matrix_multiplier': defines+=['-d','MATRIX']
    elif arch.startswith('divider'): defines+=['-d','DIVIDER']
    perf_commands=[['xvlog','--sv',*defines,str(ROOT/'scripts/tb_performance.sv'),'--log','performance_compile.tool.log'],['xelab','--timescale','1ns/1ps','tb_performance','-s','performance','--log','performance_elaborate.tool.log'],['xsim','performance','-runall','--log','performance_simulation.tool.log']]
    for command in perf_commands:
        with (sim/f'performance_{command[0]}.log').open('w') as f:
            r=subprocess.run([str(bindir/command[0]),*command[1:]],cwd=sim,stdout=f,stderr=subprocess.STDOUT)
        if r.returncode: raise RuntimeError(f'Performance {command[0]} failed')
    perf=(sim/'performance_xsim.log').read_text()
    if 'PASS tb_performance: all measurements completed' not in perf or re.search(r'FAIL|FATAL|ERROR:',perf): raise RuntimeError('Performance instrumentation failed')
    intervals={}
    for cfg,lat,ii,samples in re.findall(r'PERF configuration=(\d+) latency_cycles=(\d+) initiation_interval_cycles=(\d+) samples=(\d+)',perf):
        key=[3,5,7][int(cfg)] if arch=='matrix_multiplier' else [8,16,32,64,128][int(cfg)]
        intervals[key]=(int(lat),int(ii))
    for row in rows:
        if row['operation']=='valid':
            key=row['matrix_size'] if arch=='matrix_multiplier' else row['runtime_operand_width']
            lat,ii=intervals[key]
            if lat!=row['execution_cycles']: raise RuntimeError('Latency disagreement between functional and performance testbenches')
            row['initiation_interval_cycles']=ii
    (sim/'cycles.json').write_text(json.dumps(rows,indent=2))
if __name__=='__main__': sys.exit(main())

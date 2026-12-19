"""Extract actual reports; unknown values stay N/A. Never combine implementation with synthesis."""
import csv, json, os, re, sys
from pathlib import Path

def read(p): return p.read_text(errors='replace') if p.exists() else ''
def match(pattern,text,group=1):
    m=re.search(pattern,text,re.M); return m.group(group).strip() if m else None
def number(x):
    try: return float(x)
    except (TypeError,ValueError): return None
def tsv(p):
    return dict(line.split('\t',1) for line in read(p).splitlines()[1:] if '\t' in line)
def write_csv(path,rows):
    keys=list(dict.fromkeys(k for row in rows for k in row)) or ['status']
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,keys); w.writeheader(); w.writerows({k:('N/A' if v is None else v) for k,v in r.items()} for r in rows)
def extract(run):
    manifest=json.loads((run/'manifest.json').read_text()); stages={'synthesis':[],'implementation':[]}; latency=[]; statuses=[]
    for arch in manifest['architectures']:
        out=run/arch/'default'
        status_records=list(csv.DictReader(read(out/'status.tsv').splitlines(), delimiter='\t'))
        status=status_records[0] if status_records else {'state':'unavailable','stage':'unknown','reason':'Missing status.tsv'}
        status.update(architecture=arch)
        status['synthesis_status']='success' if (out/'checkpoints/synthesized.dcp').exists() else 'failed'
        status['placement_status']='success' if (out/'checkpoints/placed.dcp').exists() else 'not_completed'
        status['routing_status']='success' if (out/'checkpoints/routed.dcp').exists() else 'not_completed'
        status['simulation_status']='success' if (out/'simulation/cycles.json').exists() else 'not_completed'
        statuses.append(status)
        for stage in stages:
            d=out/stage; u=read(d/'utilization.rpt'); t=read(d/'timing_summary.rpt'); c=read(d/'critical_path.rpt'); power=read(d/'power.rpt'); internal=tsv(d/'internal_timing.tsv')
            if not u: continue
            row=dict(architecture=arch,hardware_configuration='default_fixed_128_runtime' if arch!='matrix_multiplier' else 'default_fixed_8bit_7lanes_runtime_size',compile_time_operand_width=8 if arch=='matrix_multiplier' else 128,fpga_part=manifest['part'],vivado_version=internal.get('vivado_version'),stage=stage,**{k:status[k] for k in ['synthesis_status','placement_status','routing_status']},clock_period_ns=manifest['clock_period_ns'],target_frequency_MHz=1000/manifest['clock_period_ns'])
            for name,labels in {'LUT':['Slice LUTs','CLB LUTs'],'FF':['Slice Registers','CLB Registers'],'DSP':['DSPs'],'BRAM':['Block RAM Tile'],'CARRY4':['CARRY4']}.items():
                cells=None
                for label in labels:
                    m=re.search(r'^\|\s*'+re.escape(label)+r'\s*\*?\s*\|([^\n]+)',u,re.M)
                    if m: cells=[v.strip() for v in m.group(1).split('|')]; break
                row[name]=number(cells[0].replace(',','')) if cells else None
                if name in ['LUT','FF']: row[name+'_utilization_percent']=number(cells[-2]) if cells else None
            m=re.search(r'WNS\(ns\).*?\n\s*-+[^\n]*\n\s*([-\d.]+)\s+([-\d.]+)\s+(\d+)\s+(\d+)\s+([-\d.]+)\s+([-\d.]+)\s+(\d+)',t,re.S)
            for i,k in enumerate(['WNS_ns','TNS_ns','setup_failing_endpoints','setup_total_endpoints','WHS_ns','THS_ns','hold_failing_endpoints']): row[k]=number(m.group(i+1)) if m else None
            row['setup_timing_status']='met' if row['WNS_ns'] is not None and row['WNS_ns']>=0 else ('violated' if row['WNS_ns'] is not None else None)
            row['hold_timing_status']='met' if row['WHS_ns'] is not None and row['WHS_ns']>=0 else ('violated' if row['WHS_ns'] is not None else None)
            for k,prop in [('same_clock_setup_slack_ns','SLACK'),('critical_data_path_delay_ns','DATAPATH_DELAY'),('logic_delay_ns','DATAPATH_LOGIC_DELAY'),('routing_delay_ns','DATAPATH_NET_DELAY'),('logic_levels','LOGIC_LEVELS')]: row[k]=number(internal.get(prop))
            row['physical_io_buffers']=number(internal.get('physical_io_buffers'))
            verification=tsv(out/'implementation/routing_verification.tsv') if stage=='implementation' else {}
            row['implicit_OOC_boundary_nets']=number(verification.get('implicit_boundary_ports'))
            row['routable_internal_routing_errors']=number(verification.get('routable_internal_errors'))
            row['routing_scope']='internal core; implicit boundary ports excluded' if stage=='implementation' else None
            eligible=internal.get('STARTPOINT_CLOCK')=='sys_clk' and internal.get('ENDPOINT_CLOCK')=='sys_clk' and number(internal.get('REQUIREMENT'))==manifest['clock_period_ns'] and row['same_clock_setup_slack_ns'] is not None
            minimum=manifest['clock_period_ns']-row['same_clock_setup_slack_ns'] if eligible else None
            row['estimated_minimum_period_ns']=minimum if minimum and minimum>0 else None
            row['estimated_Fmax_MHz']=1000/minimum if minimum and minimum>0 else None
            row['unconstrained_timing_paths']='present; exact path count not reported' if '(none)' in t.split('Unconstrained Path Table')[-1].split('Timing Details')[0] else None
            for key in ['no_clock','unconstrained_internal_endpoints','no_input_delay','no_output_delay']:
                row[key]=number(match(r'checking '+key+r' \((\d+)\)',t))
            row['external_interface_timing']='unconstrained; no input/output delays'
            drc=read(d/'drc.rpt')
            row['DRC_issues']=number(match(r'Checks found:\s*(\d+)',drc))
            row['DRC_rules']='; '.join(f'{rule}:{severity}' for rule,severity in re.findall(r'^([A-Z0-9]+-\d+)#\d+ (\w+)',drc,re.M))
            for key,label in [('estimated_total_on_chip_power_W','Total On-Chip Power (W)'),('static_power_W','Device Static (W)'),('dynamic_power_W','Dynamic (W)'),('power_confidence','Confidence Level')]:
                row[key]=match(r'\|\s*'+re.escape(label)+r'\s*\|\s*([^|]+)',power)
            row['power_assumptions']='vectorless default activity, default environment; see power.rpt; estimated, not measured'
            stages[stage].append(row)
        for measurement in json.loads(read(out/'simulation/cycles.json') or '[]'):
            r=dict(architecture=arch,hardware_configuration='default',**measurement)
            r['latency_at_100MHz_ns']=r['execution_cycles']*10
            r['initiation_interval_cycles']=measurement.get('initiation_interval_cycles'); r['estimated_throughput_at_100MHz_ops_per_second']=100000000/r['initiation_interval_cycles'] if r['initiation_interval_cycles'] else None
            for stage in stages:
                hardware=next((x for x in stages[stage] if x['architecture']==arch),{})
                period=hardware.get('estimated_minimum_period_ns')
                r[f'{stage}_estimated_latency_at_Fmax_ns']=r['execution_cycles']*period if period else None
                r[f'{stage}_estimated_throughput_at_Fmax_ops_per_second']=1e9/(period*r['initiation_interval_cycles']) if period and r['initiation_interval_cycles'] else None
            latency.append(r)
    summary=run/'summary'; summary.mkdir(exist_ok=True)
    for stage,rows in stages.items(): write_csv(summary/f'{stage}_summary.csv',rows)
    write_csv(summary/'run_status.csv',statuses); write_csv(summary/'latency_summary.csv',latency)
    for family in ['multiplier','divider','matrix']: write_csv(summary/f'{family}_comparison.csv',[r for rows in stages.values() for r in rows if r['architecture'].startswith(family)])
    (summary/'analysis_summary.md').write_text('# Actual performance analysis\n\n'+ '\n'.join(f"- {s['architecture']}: synthesis {s['synthesis_status']}, placement {s['placement_status']}, routing {s['routing_status']}, simulation {s['simulation_status']}; {s.get('reason','')}" for s in statuses)+'\n\nAll cores have fixed hardware widths and runtime modes. No width sweep hardware duplicates.\nExternal input/output delays are absent: interface paths are unconstrained. Fmax is estimated only from the worst same-clock register setup path, and does not establish board interface timing.\nPower is vectorless estimation with default activity and environment; confidence and assumptions are in each power report.\nCycles exclude acceptance edge and end at done edge, sampled after nonblocking updates. Matrix loading and asynchronous readout are excluded. Independent continuous-start instrumentation measures acceptance intervals across three consecutive operations per mode. Throughput estimates use measured initiation interval and exclude interface transfers.\nTiming violations and DRC details must be reviewed in the stage reports.\n')
    with (summary/'analysis_summary.md').open('a') as f:
        for stage,rows in stages.items():
            f.write(f'\n## {stage.title()} metrics\n\n| Core | LUT | FF | WNS (ns) | Estimated Fmax (MHz) | Estimated power (W) | Confidence |\n|---|---:|---:|---:|---:|---:|---|\n')
            for r in rows:
                f.write('| '+' | '.join(str(r.get(k)) if r.get(k) is not None else 'N/A' for k in ['architecture','LUT','FF','WNS_ns','estimated_Fmax_MHz','estimated_total_on_chip_power_W','power_confidence'])+' |\n')
            f.write('\nCoverage/DRC: '+ '; '.join(f"{r['architecture']}: {r.get('no_input_delay')} inputs and {r.get('no_output_delay')} outputs without delays; {r.get('DRC_rules')}" for r in rows)+'\n')
    with (summary/'analysis_summary.md').open('a') as f:
        f.write('\n## Measured normal-operation cycles\n\n| Core | Runtime width / matrix size | Latency cycles | Initiation interval cycles |\n|---|---|---:|---:|\n')
        seen=set()
        for r in latency:
            if r['operation']!='valid': continue
            key=(r['architecture'],r['runtime_operand_width'],r['matrix_size'],r['execution_cycles'])
            if key in seen: continue
            seen.add(key)
            cfg=f"{r['matrix_size']}x{r['matrix_size']}" if r['matrix_size'] else f"{r['runtime_operand_width']} bits"
            f.write(f"| {r['architecture']} | {cfg} | {r['execution_cycles']} | {r['initiation_interval_cycles']} |\n")
        f.write('\n100 MHz latency and throughput are cycle-derived projections, not evidence of timing closure. Inspect WNS/WHS and failing endpoint counts before using that clock. Area-versus-parameter-width plots are omitted because the RTL exposes no such parameters.\n')
    plots(summary,stages,latency)
    # Stable convenience view: replace only generated summary files, retain every historical run.
    latest=run.parents[1]/'summary'; latest.mkdir(exist_ok=True)
    import shutil
    if (latest/'plots').exists(): shutil.rmtree(latest/'plots')
    shutil.copytree(summary,latest,dirs_exist_ok=True)
    (latest/'latest_run.txt').write_text(str(run)+'\n')
    return stages

def plots(summary,stages,latency):
    os.environ.setdefault('MPLCONFIGDIR',str(Path(__file__).resolve().parents[1]/'reports/.matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    dest=summary/'plots'; dest.mkdir(exist_ok=True)
    def bar(name,labels,values,title,units):
        if not values: return
        fig,ax=plt.subplots(figsize=(10,5)); ax.bar(labels,values); ax.set_title(title); ax.set_ylabel(units); ax.tick_params(axis='x',labelrotation=25); fig.tight_layout(); fig.savefig(dest/f'{name}.png',dpi=150); plt.close(fig)
    for stage,rows in stages.items():
        ok=[r for r in rows if r['synthesis_status']=='success' and (stage=='synthesis' or r['routing_status']=='success')]
        for field,unit in [('LUT','LUTs'),('LUT_utilization_percent','%'),('FF','Flip-flops'),('FF_utilization_percent','%'),('DSP','DSPs'),('critical_data_path_delay_ns','ns'),('estimated_Fmax_MHz','MHz'),('estimated_total_on_chip_power_W','W')]:
            data=[(r['architecture'],number(r.get(field))) for r in ok if number(r.get(field)) is not None]
            bar(f'{stage}_{field}',[x[0] for x in data],[x[1] for x in data],f'{stage.title()}: {field.replace("_"," ")}',unit)
    valid=[r for r in latency if r['operation']=='valid']
    for field,unit in [('execution_cycles','cycles'),('latency_at_100MHz_ns','ns')]:
        fig,ax=plt.subplots(figsize=(9,5))
        for arch in sorted({r['architecture'] for r in valid}):
            points=sorted({((r['matrix_size'] if arch=='matrix_multiplier' else r['runtime_operand_width']),r[field]) for r in valid if r['architecture']==arch})
            if arch=='matrix_multiplier': continue
            ax.plot([x[0] for x in points],[x[1] for x in points],marker='o',label=arch)
        if ax.lines:
            ax.set(xlabel='Runtime operand width (bits)',ylabel=unit,title=('Measured operation cycles' if field=='execution_cycles' else 'Cycle-derived latency at 100 MHz; timing closure required')); ax.legend(); fig.tight_layout(); fig.savefig(dest/f'runtime_width_{field}.png',dpi=150)
        plt.close(fig)
    matrix=sorted({(r['matrix_size'],r['latency_at_100MHz_ns']) for r in valid if r['architecture']=='matrix_multiplier'})
    bar('matrix_latency',[f'{n}x{n}' for n,_ in matrix],[v for _,v in matrix],'Matrix compute latency projected at 100 MHz; timing closure required','ns')
    for family,base,fast in [('multiplier','multiplier_shift_add','multiplier_radix4'),('divider','divider_restoring','divider_two_step')]:
        points=[]
        for width in [8,16,32,64,128]:
            b=next((r['execution_cycles'] for r in valid if r['architecture']==base and r['runtime_operand_width']==width),None)
            f=next((r['execution_cycles'] for r in valid if r['architecture']==fast and r['runtime_operand_width']==width),None)
            if b and f: points.append((str(width),b/f))
        bar(f'{family}_speedup',[x[0] for x in points],[x[1] for x in points],f'{family.title()} cycle speedup at equal clock; runtime width in bits','speedup (x)')
if __name__=='__main__': extract(Path(sys.argv[1]).resolve())

#!/usr/bin/env python3
"""Isolated RTL trace checks and documentation asset verification, no synthesis.
Requires iverilog/vvp. For extracted Debian Icarus use --iverilog-base path/to/ivl.
"""
from pathlib import Path
import argparse, hashlib, json, re, subprocess, tempfile, sys, xml.etree.ElementTree as ET
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import generate_architecture as gen
from PIL import Image
HERE=Path(__file__).resolve().parent
ROOT=gen.ROOT

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--iverilog',default='iverilog');ap.add_argument('--vvp',default='vvp');ap.add_argument('--iverilog-base');a=ap.parse_args()
    manifest=json.loads((gen.RUN/'manifest.json').read_text())
    before={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in {**manifest['sources'],**manifest['analysis_sources']}}
    for p,h in before.items():assert h=={**manifest['sources'],**manifest['analysis_sources']}[p],p
    with tempfile.TemporaryDirectory(prefix='dsd-architecture-sim-') as temp:
        executable=Path(temp)/'examples.vvp'
        cmd=[a.iverilog]
        if a.iverilog_base:cmd+=['-B',a.iverilog_base]
        cmd+=['-g2012','-s','rtl_examples','-o',str(executable),str(HERE/'rtl_examples.sv')]+[str(ROOT/'rtl'/f'{n}.v') for n in gen.NAMES]
        compile_result=subprocess.run(cmd,cwd=temp,capture_output=True,text=True,check=True)
        result=subprocess.run([a.vvp,str(executable)],cwd=temp,capture_output=True,text=True)
        (HERE/'rtl_trace.log').write_text(result.stdout+result.stderr)
        if result.returncode: raise RuntimeError(result.stdout+result.stderr)
    (HERE/'rtl_trace.log').write_text(result.stdout)
    assert 'PASS,documentation RTL examples and branch checks' in result.stdout
    data={}
    for line in result.stdout.splitlines():
        tokens=line.split(',')
        if tokens[0] in ['SA','R4','DV','TV','MM','C']:
            data[(tokens[0],int(tokens[1]))]=list(map(int,tokens[2:]))
    # Independently calculate the documented post-edge states and compare all
    # listed scalar internal registers, cycle counts, outputs, busy and done.
    for tag,step in [('SA',1),('R4',2)]:
        m,q,s=13,11,0;L=8//step
        assert data[tag,0]==[13,11,0,0,1,0,0]
        for c in range(1,L+1):
            s+=(q&((1<<step)-1))*m;m<<=step;q>>=step
            assert data[tag,c]==[m,q,s,c,int(c<L),int(c==L),143 if c==L else 0],(tag,c)
        assert data[tag,L+1][-3:]==[0,0,143]
    for tag,step in [('DV',1),('TV',2)]:
        stream=173;r=q=0;L=8//step
        assert data[tag,0]==[0,0,0,173,1,0,0,0,0]
        for c in range(1,L+1):
            for _ in range(step):
                trial=2*r+(stream>>7);bit=int(trial>=13);r=trial-13 if bit else trial;q=2*q+bit;stream=stream*2&255
            assert data[tag,c]==[r,q,c*step,stream,int(c<L),int(c==L),13 if c==L else 0,4 if c==L else 0,0],(tag,c)
        assert data[tag,L+1][-5:]==[0,0,13,4,0]
    assert data['MM',0]==[0,0,0,0,0,1,0]
    accum=[0,0,0];c_expected={};matrix=[[1,2,3],[4,5,6],[7,8,9]]
    for c in range(1,10):
        row=(c-1)//3;k=(c-1)%3
        products=[matrix[row][k]*matrix[k][j] for j in range(3)]
        sums=[accum[j]+products[j] for j in range(3)]
        if k==2:
            for j,v in enumerate(sums):c_expected[7*row+j]=v
            accum=[0,0,0]
        else:accum=sums
        post_row=row+1 if k==2 and row<2 else row
        assert data['MM',c]==[post_row,(k+1)%3,*accum,int(c<9),int(c==9),*products],c
        docrow=gen.MATRIX_EXAMPLE[c-1]
        assert docrow[:3]==[c,row,k]
        assert docrow[3]=='('+','.join(map(str,products))+')'
        assert docrow[4]=='('+','.join(map(str,accum))+')'
    for addr,value in c_expected.items():assert data['C',addr]==[value]
    # Existing run's cycle records independently support every width/size formula.
    import csv
    measured=list(csv.DictReader((gen.RUN/'summary/latency_summary.csv').open()))
    checked=0
    for row in measured:
        if row['operation']!='valid':continue
        n=row['architecture'];w=int(row['runtime_operand_width']) if row['runtime_operand_width'] not in ['', 'N/A'] else 0
        size=int(row['matrix_size']) if row['matrix_size'] not in ['', 'N/A'] else 0
        expected=size*size if n=='matrix_multiplier' else w//2 if n in ['multiplier_radix4','divider_two_step'] else w
        assert int(row['execution_cycles'])==expected,row
        assert int(row['initiation_interval_cycles'])==expected+1,row
        checked+=1
    assert checked>=23,checked
    # Port tables cover every declared port; no absent signals slipped in.
    port_checks={}
    for n in gen.NAMES:
        rtl=(ROOT/'rtl'/f'{n}.v').read_text();md=(gen.HERE/f'{n}.md').read_text()
        declared=re.findall(r'^\s*(?:input|output)\s+(?:wire|reg)\s*(?:\[\d+:\d+\])?\s*(\w+)\s*[,\n]',rtl,re.M)
        section=md.split('## Input and output signals\n',1)[1].split('\n## ',1)[0]
        assert all(f'`{p}`' in section for p in declared),n
        assert '## Internal registers' in md
        port_checks[n]=len(declared)
    # Parse each diagram and ensure Graphviz actually emitted viable images.
    diagrams=[]
    for dot in sorted(gen.DIAG.glob('*.dot')):
        svg=dot.with_suffix('.svg');png=dot.with_suffix('.png')
        root=ET.parse(svg).getroot();assert root.tag.endswith('svg')
        with Image.open(png) as im:im.verify()
        assert png.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
        assert all(p.stat().st_size>100 for p in [dot,svg,png])
        diagrams.append(dot.stem)
    assert len(diagrams)==10
    # Verify every relative Markdown link and embedded diagram target exists.
    for md in gen.HERE.glob('*.md'):
        for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',md.read_text()):
            if '://' not in target:
                dest=md.parent/target.split('#')[0]
                if dest.resolve()!=(HERE/'verification.json').resolve():assert dest.exists(),(md,target)
    for p,h in before.items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,p
    record={
      'passed':True,'pinned_report_run':gen.RUN_ID,
      'rtl_and_original_testbench_manifest_hashes_match':True,
      'manifest_source_and_analysis_files_unchanged':True,
      'source_sha256':{p:h for p,h in before.items() if p.startswith('rtl/')},
      'simulation':'Icarus Verilog 12.0, isolated temporary work directory; no synthesis or implementation run',
      'simulation_compile_stderr':compile_result.stderr,
      'numerical_checks':['13*11: every internal cycle for shift-add (8 clocks) and radix-4 (4 clocks)',
      '173/13: every internal cycle for restoring (8 clocks) and two-step (4 clocks)',
      '3x3 matrix: all 9 edges, products, sums, row/k, stores and 9 asynchronous reads',
      'All scalar width latencies 8/16/32/64/128; mode/operands/start changed while busy',
      'Valid 8-bit masked divisor zero; invalid scalar mode precedence and result hold on acceptance',
      'Invalid matrix size preserves C; out-of-range reads; busy loads ignored',
      '5x5 and 7x7 compute latencies with mode changes while busy'],
      'existing_normal_latency_records_checked':checked,
      'declared_ports_checked':port_checks,
      'rendered_diagrams_verified':diagrams,
      'diagram_semantic_review':{
        'all_controls':'Reviewed against clocked always block: reset > idle acceptance > invalid > exceptions/arithmetic; terminal tests use old counters; boxes are branch actions, not states.',
        'multiplier_shift_add':'One-bit selection, 256-bit adder/feedback and shifts, separate completed product.',
        'multiplier_radix4':'2-bit unsigned case 0/M/2M/3M, 258-bit arithmetic, no Booth states or interstage registers.',
        'divider_restoring':'MSB-aligned dividend, one 129-bit compare/conditional subtract, quotient append, exception result source.',
        'divider_two_step':'Second combinational step depends on first, consumes bit126; no interstage clocked storage; count/shift by2.',
        'matrix_multiplier':'Seven generated column lanes, common A broadcast/shared k, per-column B selection, simultaneous row stores, final term included, asynchronous read and fixed stride7.'},
      'limitations':['Simulation verifies documented examples and selected branch/latency properties, not formal equivalence or a new complete regression.',
      'Diagram rendering/link/port checks are automated; semantic accuracy also relies on source review, not automatic circuit equivalence.',
      'No netlist attribution experiment; exact LUT savings per source expression remain uncertain.',
      'Existing OOC timing omits external I/O delays; Fmax values are estimates, and two-step/matrix miss 100MHz setup.']}
    (HERE/'verification.json').write_text(json.dumps(record,indent=2)+'\n')
    print(f'PASS: RTL numerical traces, {checked} existing latency records, {len(diagrams)} diagram sets, ports, links and protected source hashes.')
if __name__=='__main__':main()

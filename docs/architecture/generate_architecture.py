#!/usr/bin/env python3
"""Regenerate RTL-based architecture notes and DOT/SVG/PNG diagrams; no synthesis.
Run from anywhere: python3 docs/architecture/generate_architecture.py --dot /path/to/dot
Uses the pinned measured run, rather than silently changing documentation provenance.
"""
from pathlib import Path
import argparse, csv, hashlib, json, re, subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RUN_ID = '20261215_164110_319385'
RUN = ROOT / 'reports/runs' / RUN_ID
NAMES = ['multiplier_shift_add', 'multiplier_radix4', 'divider_restoring', 'divider_two_step', 'matrix_multiplier']
DIAG = HERE / 'diagrams'

def table(headers, rows):
    return '| ' + ' | '.join(headers) + ' |\n|' + '|'.join('---' for _ in headers) + '|\n' + ''.join('| ' + ' | '.join(map(str, row)) + ' |\n' for row in rows)

def link(path, label):
    import os
    return f'[{label}]({os.path.relpath(path, HERE)})'

def report(name, stage, file):
    return link(RUN/name/'default'/stage/file, f'{stage} {file}')

def timing_fields(name, stage):
    t=(RUN/name/'default'/stage/'critical_path.rpt').read_text()
    return {key: re.search(r'^\s*'+re.escape(key)+r':\s*(.*)', t, re.M).group(1).strip() for key in ['Source','Destination','Data Path Delay','Logic Levels']}

MODE_TABLE = table(['`mode`','Width w','Input treatment'], [(f'`{i:03b}`',w,f'Keep low {w} bits, zero upper bits') for i,w in enumerate([8,16,32,64,128])]+[('`101`, `110`, `111`',0,'Mask both operands to zero; invalid operation')])
COMMON = '''**Confirmed RTL behavior.** All inputs are unsigned. Registers update on the rising edge. `reset` is synchronous, active high, and has priority over all work. It aborts an in-flight operation and clears outputs and internal storage. Outside reset, `done` defaults to zero each clock and is asserted for one clock at completion. `start` is accepted only when the pre-edge `busy` is zero. A start on the completion edge is ignored; a held-high start is accepted on the following edge. There is no queue, overlap, early termination for small operands, or ready/valid interface.

Cycle 0 in the examples is the acceptance edge. Latency L counts subsequent rising edges through the edge asserting `done`, after nonblocking assignments. Including acceptance gives L+1 occupied edges. The minimum acceptance-to-acceptance interval with continuously asserted `start` is L+1 clocks.
'''
WIDTH = '''The mode is decoded only on acceptance. `mask_operand` selects a constant low-bit slice and zero extension, and `selected_width` controls the stopping count. Changing the mode or input operands while busy has no effect. `mode_latched` is written but never read by the algorithm and can be optimized away. Width selection is runtime control of a single maximum-width circuit, not a Verilog parameter or a separately synthesized narrow core. Hardware LUT/FF counts therefore remain constant across runtime widths; iteration count and switching activity can change.
'''

PORT_DESCRIPTIONS = {
'clk':'Rising-edge clock.', 'reset':'Synchronous active-high reset; highest priority.',
'start':'Accept a new operation only when idle; matrix start also takes priority over load.',
'mode':'Runtime unsigned operand width; see selection table.',
'operand_a':'Multiplicand; low selected-width bits latched at acceptance.',
'operand_b':'Multiplier; low selected-width bits latched at acceptance.',
'product':'Unsigned full product, zero outside the valid result width; holds until reset or completion.',
'busy':'High from acceptance through the working interval; low on completion.',
'done':'One-clock completion pulse; cleared on the next non-reset edge.',
'dividend':'Unsigned dividend; low selected-width bits used.',
'divisor':'Unsigned divisor; zero detection uses the masked value.',
'quotient':'Unsigned quotient; held until completion/reset.',
'remainder':'Unsigned remainder; held until completion/reset.',
'divide_by_zero':'Result status; held until completion/reset, including throughout a new calculation.',
'size_mode':'00=3, 01=5, 10=7; 11 invalid. Latched at acceptance.',
'load_en':'Write one A/B element on an idle edge with start=0 and load_index<49.',
'load_matrix_b':'1 writes B; 0 writes A.',
'load_index':'Fixed-stride-7 address; 49..63 ignored.',
'load_data':'Unsigned 8-bit matrix element.',
'read_index':'Asynchronous C element address, fixed stride 7.',
'read_data':'Unsigned 19-bit C element; address >=49 returns zero. Read completed matrix after done.'}

def ports(name):
    text=(ROOT/'rtl'/f'{name}.v').read_text()
    entries=re.findall(r'^\s*(input|output)\s+(wire|reg)\s*(\[\d+:\d+\])?\s*(\w+)\s*[,\n]',text,re.M)
    return table(['Signal','Direction / RTL type','Bits','Meaning'],[(f'`{n}`',d+' '+typ,int(b[1:-1].split(':')[0])+1 if b else 1,(PORT_DESCRIPTIONS[n] if n!='start' or name=='matrix_multiplier' else 'Accept a new operation only when idle; ignored while busy.')) for d,typ,b,n in entries])

REG_COMMON = {'selected_width':'Decoded operand width (8..128), or 0 for invalid mode; stable during work.',
'mode_latched':'Accepted mode for traceability; no subsequent RTL read.',
'multiplicand_shift':'Masked A zero-extended at acceptance; shifted left after each iteration.',
'multiplier_shift':'Masked B at acceptance; shifted right after each iteration.',
'accumulator':'Running sum; zero at acceptance, next_accumulator captured on each working edge.',
'iteration_count':'Completed iteration count in multipliers; completed dividend-bit count in dividers.',
'dividend_latched':'Masked original dividend, used for divide-by-zero remainder.',
'divisor_latched':'Masked divisor held throughout operation.',
'quotient_mask':'All ones in selected width, zero elsewhere, for divide-by-zero quotient.',
'dividend_shift':'Masked dividend aligned to bit 127; shifts left by 1 or 2 each working edge.',
'remainder_register':'129-bit running restoring remainder; initialized to zero.',
'partial_quotient':'128-bit quotient under construction; initialized to zero.',
'matrix_a':'49 unsigned 8-bit input elements with row stride 7; loaded only while idle.',
'matrix_b':'49 unsigned 8-bit input elements with row stride 7; loaded only while idle.',
'matrix_c':'49 unsigned 19-bit results; each active row written at its final k; other entries hold.',
'size_mode_latched':'Accepted size mode, written but never read by the algorithm.',
'matrix_size':'Accepted dimension 3, 5, 7, or 0 for invalid.',
'current_row':'Row index being computed; increments at row completion except on final row.',
'dot_product_index':'Shared reduction index k; increments each working edge, wraps to 0 at row completion.',
'lane_accumulator':'Seven 19-bit sums, one per column; cleared at acceptance and each active row store.',
'selected_partial_product':'Combinational case result in radix-4; declared reg but NOT clocked storage.'}

def regs(name):
    text=(ROOT/'rtl'/f'{name}.v').read_text()
    entries=re.findall(r'^\s*reg\s*(\[\d+:\d+\])?\s*(\w+)\s*(\[\d+:\d+\])?\s*;',text,re.M)
    rows=[]
    for b,n,a in entries:
        # Function-local temporaries are described separately for the matrix module.
        if n not in REG_COMMON: continue
        rows.append((f'`{n}`', (b or '1 bit')+(' '+a if a else ''), REG_COMMON[n]))
    result=table(['RTL declaration','Width / array range','Role'], rows)
    result+='\nOutput registers are listed in the signal table and are also clocked storage. Declaration widths are not physical flip-flop counts: unused bits/registers can be removed, equivalent functions merged, and registers replicated during implementation.\n'
    if name=='matrix_multiplier':
        result+='\n`reset_index` and `lane_index` are integer loop variables, and `lane` is a generate-time `genvar`; none is an explicit runtime loop-counter datapath register. In `multiply_shift_add`, local `sum[15:0]`, `shifted_a[15:0]`, and integer `bit_index` are combinational function temporaries, not clocked registers. `COLUMN` is a 3-bit lane localparam.\n'
    return result

class Graph:
    def __init__(self,title,direction='TB'):
        self.lines=['digraph architecture {',f'graph [rankdir={direction}, bgcolor="white", pad="0.25", nodesep="0.35", ranksep="0.5", fontname="DejaVu Sans", label={json.dumps(title,ensure_ascii=False)}, labelloc=t, fontsize=18];','node [shape=box, style="rounded,filled", fillcolor="#e9f2fc", color="#305b80", fontname="DejaVu Sans", fontsize=11];','edge [fontname="DejaVu Sans", fontsize=10, color="#42566a"];']
    def node(self,id,label,shape='box',color=None):
        self.lines.append(f'{json.dumps(id)} [label={json.dumps(label,ensure_ascii=False)}, shape={shape}'+(f', fillcolor="{color}"' if color else '')+'];')
    def edge(self,a,b,label='',dashed=False):
        self.lines.append(f'{json.dumps(a)} -> {json.dumps(b)} [label={json.dumps(label,ensure_ascii=False)}'+(', style=dashed' if dashed else '')+'];')
    def save(self,name):
        (DIAG/f'{name}.dot').write_text('\n'.join(self.lines+['}'])+'\n')

def control(name):
    matrix=name=='matrix_multiplier'; div=name.startswith('divider'); two=name=='divider_two_step'; rad=name=='multiplier_radix4'
    g=Graph(name+' — clocked control flow (no explicit FSM)')
    nodes=[('edge','Each rising edge','oval'),('reset','reset?','diamond'),('clear','Clear all RTL storage and outputs','box'),('normal','done <= 0 by default','box'),('idle','!busy?','diamond'),('start','start?','diamond'),('accept','busy <= 1; latch mode/size and operands\nzero working accumulators/counters','box'),('wait','Hold storage and outputs','box'),('invalid',('matrix_size' if matrix else 'selected_width')+' == 0?','diamond'),('bad','busy <= 0; done <= 1\n'+('C holds' if matrix else 'result <= 0'+('; divide_by_zero <= 0' if div else '')),'box'),('end','End edge; wait for next rising edge','oval')]
    for a,b,c in nodes:g.node(a,b,c)
    for a,b,l in [('edge','reset',''),('reset','clear','yes'),('clear','end',''),('reset','normal','no'),('normal','idle',''),('idle','start','yes'),('start','accept','yes'),('accept','end',''),('idle','invalid','no'),('invalid','bad','yes'),('bad','end',''),('wait','end','')]:g.edge(a,b,l)
    if matrix:
        g.node('load','load_en && load_index < 49?','diamond');g.node('write','Write selected A or B entry')
        g.edge('start','load','no');g.edge('load','write','yes');g.edge('load','wait','no');g.edge('write','end')
        g.node('lastk','dot_product_index == matrix_size - 1?','diamond');g.edge('invalid','lastk','no')
        g.node('acc','For each lane < matrix_size:\naccumulate lane_product\ndot_product_index <= k + 1');g.edge('lastk','acc','no');g.edge('acc','end')
        g.node('store','For each lane < matrix_size:\nC[row,lane] <= accumulator + product\nclear active accumulator; k <= 0');g.edge('lastk','store','yes')
        g.node('lastrow','current_row == matrix_size - 1?','diamond');g.edge('store','lastrow')
        g.node('nextrow','current_row <= current_row + 1');g.edge('lastrow','nextrow','no');g.edge('nextrow','end')
        g.node('done','busy <= 0; done <= 1');g.edge('lastrow','done','yes');g.edge('done','end')
    else:
        g.edge('start','wait','no')
        if div:
            g.node('zero','divisor_latched == 0?','diamond');g.node('zeroresult','quotient <= quotient_mask\nremainder <= dividend_latched\ndivide_by_zero <= 1; busy <= 0; done <= 1')
            g.edge('invalid','zero','no');g.edge('zero','zeroresult','yes');g.edge('zeroresult','end');src='zero'
        else:src='invalid'
        step=2 if two else 1
        work=('Capture '+('second' if two else 'first')+' restoring step results\ndividend_shift <<= '+str(step)+'; iteration_count += '+str(step)) if div else ('accumulator <= next_accumulator\nmultiplicand_shift <<= '+('2' if rad else '1')+'\nmultiplier_shift >>= '+('2' if rad else '1')+'; iteration_count += 1')
        g.node('work',work);g.edge(src,'work','no')
        cond='iteration_count == '+('selected_width - 2' if two else '(selected_width >> 1) - 1' if rad else 'selected_width - 1')+'?\n(test uses pre-edge count)'
        g.node('last',cond,'diamond');g.edge('work','last');g.edge('last','end','no')
        g.node('done','Publish NEXT arithmetic results\n'+('divide_by_zero <= 0\n' if div else '')+'busy <= 0; done <= 1');g.edge('last','done','yes');g.edge('done','end')
    g.save(name+'_control')

def datapath(name):
    g=Graph(name+' — RTL datapath (logical grouping; not a mapped netlist)','LR')
    if name.startswith('multiplier'):
        rad=name=='multiplier_radix4'; w=258 if rad else 256;s=2 if rad else 1
        for i,l in [('in','operand_a[127:0], operand_b[127:0], mode[2:0]'),('mask','mask_operand + decode_width\nacceptance only'),('m',f'multiplicand_shift[{w-1}:0]\nleft shift {s} per working edge'),('b',f'multiplier_shift[127:0]\nright shift {s} per working edge'),('sel',f'selected_partial_product[{w-1}:0]\n'+('case bits: 0, M, M<<1, M+(M<<1)' if rad else 'bit 0 selects 0 or M')),('add',f'next_accumulator[{w-1}:0]\naccumulator + selected_partial_product'),('acc',f'accumulator[{w-1}:0]\nzero on acceptance'),('out','product[255:0]\ncapture next_accumulator[255:0] only at completion'),('ctrl','selected_width[7:0], iteration_count[7:0], busy\nterminal test; done pulse\nmode_latched[2:0] written, unused')]:g.node(i,l)
        for a,b,l in [('in','mask',''),('mask','m','zero extend A; load'),('mask','b','load B'),('mask','ctrl','width'),('m','sel','M'),('b','sel','current_multiplier_bits'),('sel','add',''),('acc','add','feedback'),('add','acc','each working edge'),('add','out','final edge')]:g.edge(a,b,l)
        g.edge('ctrl','out','completion enable',True);g.edge('ctrl','acc','work enable / initialization',True)
    elif name.startswith('divider'):
        two=name=='divider_two_step';s=2 if two else 1
        for i,l in [('in','dividend[127:0], divisor[127:0], mode[2:0]'),('mask','mask_operand + decode_width\nacceptance only'),('d','divisor_latched[127:0]'),('ds',f'dividend_shift[127:0]\nMSB aligned on load; left shift {s}'),('r','remainder_register[128:0]\nzero on acceptance'),('q','partial_quotient[127:0]\nzero on acceptance'),('s1','First combinational restoring step\ntrial_remainder = {R[127:0], dividend_shift[127]}\nsubtraction_decision = trial >= {0,D}\nnext_remainder = decision ? trial-D : trial\nnext_partial_quotient = {Q[126:0], decision}'),('out','quotient[127:0], remainder[127:0], divide_by_zero\nupdate only at completion; remainder uses low 128 bits'),('exc','dividend_latched[127:0], quotient_mask[127:0]\ninvalid: outputs 0, flag 0\nzero divisor: quotient mask, original dividend, flag 1'),('ctrl','selected_width[7:0], iteration_count[7:0], busy\ninvalid before zero before arithmetic; done pulse\nmode_latched[2:0] written, unused')]:g.node(i,l)
        for a,b,l in [('in','mask',''),('mask','d','D'),('mask','ds','align masked dividend'),('mask','exc',''),('mask','ctrl','width'),('r','s1','R'),('q','s1','Q'),('d','s1','D'),('ds','s1','bit 127')]:g.edge(a,b,l)
        final='s1'
        if two:
            g.node('s2','Second combinational restoring step (NO interstage register)\ntrial_remainder_second = {next_remainder[127:0], bit 126}\nsecond compare, conditional subtract and quotient append')
            g.edge('s1','s2','next_remainder, next_partial_quotient');g.edge('ds','s2','bit 126');g.edge('d','s2','D');final='s2'
        for a,b,l in [(final,'r','working edge'),(final,'q','working edge'),(final,'out','terminal edge'),('exc','out','exception completion')]:g.edge(a,b,l)
        g.edge('ctrl','out','completion enable',True)
    else:
        for i,l in [('load','load_en, load_matrix_b, load_index, load_data\nidle only; start has priority; index < 49'),('a','matrix_a[0:48] x 8 bits'),('b','matrix_b[0:48] x 8 bits'),('addr','index7(row,column) = 7*row+column\ncurrent_row[2:0], dot_product_index[2:0]'),('amux','Select A[current_row,k]\nshared value broadcast to 7 lanes'),('bmux','Select B[k,j] for each j=0..6'),('prod','7 combinational lanes: lane_product[j][15:0]\nCOLUMN < matrix_size ? multiply_shift_add(A,B) : 0\nfunction unrolls 8 conditional additions; no bit-cycle counter'),('sum','7 x 19-bit additions\nlane_accumulator[j] + zero-extended lane_product[j]'),('acc','lane_accumulator[0:6] x 19 bits\nnonfinal k: capture sum\nfinal k: clear active lanes'),('c','matrix_c[0:48] x 19 bits\nfinal k: store all active columns of current row'),('read','read_data[18:0] asynchronous mux\nread_index < 49 ? matrix_c[read_index] : 0'),('ctrl','size_mode -> matrix_size[2:0] on start\ncurrent_row, dot_product_index, busy, done\nsize_mode_latched written, unused')]:g.node(i,l)
        for a,b,l in [('load','a','A write'),('load','b','B write'),('a','amux',''),('b','bmux',''),('addr','amux','index7(row,k)'),('addr','bmux','index7(k,j)'),('amux','prod','A broadcast'),('bmux','prod','7 B values'),('prod','sum',''),('acc','sum','feedback'),('sum','acc','nonfinal k'),('sum','c','final k: C[index7(row,j)]'),('c','read','')]:g.edge(a,b,l)
        g.edge('ctrl','addr','counter updates',True);g.edge('ctrl','prod','active column gating',True);g.edge('ctrl','c','row-store enable',True);g.edge('ctrl','acc','clear / accumulate',True)
        g.node('aliases','first_lane_product = lane_product[0]\nfirst_lane_accumulator = lane_accumulator[0]\nwire aliases; no extra lane or register',color='#fff4d9')
        g.edge('prod','aliases','wire alias',True);g.edge('acc','aliases','wire alias',True)
    g.save(name+'_datapath')

def diagrams(name):
    return f'''## Control-flow diagram and FSM status

There is **no explicit FSM**, state register, state encoding, or state `case` in this module. `busy` and the numeric counters select branches of one clocked process. Boxes below describe actions within a clock edge; they are not invented FSM states. Branch tests and arithmetic read pre-edge register values; nonblocking writes take effect together. The mode `case` decodes a width/size, not a state.

![Clocked control flow](diagrams/{name}_control.svg)

Editable [DOT](diagrams/{name}_control.dot) · [SVG](diagrams/{name}_control.svg) · [PNG](diagrams/{name}_control.png).

## Hardware datapath block diagram

Solid arrows show data dependencies; dashed arrows show controls or labeled wire aliases. Arithmetic boxes are combinational; named clocked storage is described in the register table. Fixed shifts are RTL bit shifts and do not imply barrel shifters. Reset/clock distribution is omitted for readability. This is an RTL diagram, not a claim about one-to-one LUT/adder mapping.

![Hardware datapath](diagrams/{name}_datapath.svg)

Editable [DOT](diagrams/{name}_datapath.dot) · [SVG](diagrams/{name}_datapath.svg) · [PNG](diagrams/{name}_datapath.png).
'''

RADIX_AREA = '''**Report-confirmed comparison.** Radix-4 uses 1048 synthesis LUTs versus 1247 for shift-and-add (199 fewer, 15.96%), and 1048 routed LUTs versus 1244 (196 fewer, 15.76%). Both use zero DSPs and BRAMs. Radix-4 uses 97 CARRY4s versus 194. The synthesis logs' “Detailed RTL Component Info” reports **one three-input 258-bit adder** for radix-4, versus one two-input 256-bit adder for shift-and-add. Thus Vivado has recognized arithmetic across the radix-4 partial-product expression; it has not simply allocated every source `+` as an independent full-width adder.

**Engineering interpretation.** For two unsigned digit bits b0,b1, the radix-4 update is algebraically `accumulator + (b0 ? M : 0) + (b1 ? (M<<1) : 0)`. This exposes a combined arithmetic/selection function which the mapper can factor and pack into LUT and carry resources. The logs show a change from many LUT3 cells (1035 in shift-and-add, 141 in radix-4) to more LUT5/LUT6 cells (9/265 versus 261/641); the utilization report explicitly adjusts physical LUT counts for LUT combining. These primitive counts are not themselves occupied LUT-site totals. The observed adder recognition, packing, and reduced carry use support a mapping-based explanation for this particular result. Exact attribution of every saved LUT to arithmetic factoring, control, or register-input muxing is not available from the flat aggregate reports. No guarantee follows that radix-4 always costs less area on another tool/device/constraint set. Halving the number of *time iterations* explains latency, not spatial LUT count, and this RTL is unsigned base-4 digit selection, not Booth recoding.
'''

RESOURCE_TEXT={
'multiplier_shift_add':'''The datapath stores maximum-width operands, a 256-bit running sum and a separate 256-bit output, and implements conditional addition, width masking, shifting-register input selection, and completion control in LUT/carry logic. The count is for one reused iterative datapath, not 128 replicated multipliers. The declared clocked storage totals 917 bits including the unused 3-bit mode register; 919 physical FFs demonstrate optimization/replication rather than direct declaration counting.\n\n'''+RADIX_AREA,
'multiplier_radix4':'''258-bit arithmetic prevents truncation of the 3M carry during partial-product formation. The upper two sum bits are not exported, so not every declared bit must survive optimization. The RTL declares 921 clocked bits including mode_latched; 915 FFs are reported. `selected_partial_product` is combinational and contributes no 258-bit bank of flip-flops.\n\n'''+RADIX_AREA,
'divider_restoring':'''The LUT/carry datapath handles a 129-bit trial remainder, unsigned compare, conditional subtraction, quotient-bit append, initialization alignment/masking, and exception/output control. Storage includes working quotient/remainder, separate completed outputs, and the original dividend for divide-by-zero. mode_latched and provably unused bits can disappear. The declared clocked bits total 1047, but the report contains 915 FFs; declarations must not be counted as unoptimized physical storage. The single-step loop reuses its compare/subtract network each clock. No divider DSP macro or BRAM is reported.''',
'divider_two_step':'''Compared with restoring, routed LUTs increase from 817 to 1070 (+253), and CARRY4 from 60 to 110. RTL confirms a second dependent compare/subtract/select network. This duplicates combinational work to consume two dividend bits per clock; it does not duplicate the 128-bit working register banks or introduce an interstage pipeline. The same declarations total 1047 clocked bits, while only 913 FFs are reported (versus 915 in restoring); the two-FF difference reflects optimization, not an extra architecture register bank. Aggregate reports cannot identify all removed/merged bits.''',
'matrix_multiplier':'''RTL storage declarations contain 784 input bits (2 x 49 x 8), 931 result bits (49 x 19), 133 accumulator bits (7 x 19), and 13 control/output bits including the unused size_mode_latched: 1861 clocked bits total. Synthesis reports 1863 FFs and routing 1890: physical optimization can replicate control/data registers, so these are not exact declaration sums. Seven combinational 8-bit shift-and-add products, seven 19-bit accumulation paths, input selection, row-store decoding and asynchronous C readout account for substantial LUT work. Reports confirm zero DSP, zero BRAM, and zero LUT-as-memory: arrays map into registers and selection logic in this implementation. Multiple simultaneous reads/writes and synchronous whole-array reset are consistent with this register-based mapping; the report, rather than the word “matrix” or the function name, establishes the actual resource type. Runtime 3/5/7 selection retains all seven lanes and all 49-entry arrays. Inactive lane products are forced to zero and inactive sums/C entries are held, not physically removed. Extra routed LUT/FF usage relative to synthesis is consistent with physical optimization; exact per-function overhead is not resolved by the flat utilization report.'''
}
TIMING_TEXT={
'multiplier_shift_add':'''**Confirmed path.** The routed worst setup path launches from the replicated low multiplier bit `multiplier_shift_reg[0]_rep` and reaches `product_reg[134]/D`. It traverses partial-product selection logic `product[3]_i_4`, 33 CARRY4s, and final LUT logic `product[134]_i_1`. A carry net has fanout 128 and 2.019 ns routing delay; the replicated source net has fanout 128 and 1.213 ns routing delay.\n\n**Engineering interpretation.** Selecting whether to add the multiplicand can change the low-bit carry and propagate toward a high product bit. The wide accumulation chain and distribution of the carry result limit timing; constant one-bit shifts are not the demonstrated bottleneck. Synthesis's worst path instead starts at accumulator_reg[129] and ends at product_reg[254], so the worst launch point changes after implementation.''',
'multiplier_radix4':'''**Confirmed path.** The routed path starts at `multiplier_shift_reg[1]/C` and ends at `accumulator_reg[165]/D`, through a LUT5, 33 CARRY4s, and a LUT3. The source net has fanout 636 and 1.404 ns route delay; the carry result feeding later sum logic has fanout 127 and 1.477 ns route delay. The synthesis path starts at multiplier_shift_reg[0] and ends at accumulator_reg[255].\n\n**Engineering interpretation.** The selected base-4 digit controls a wide arithmetic function, so digit fanout, carry propagation and sum routing limit frequency. The logical 3M-plus-sum expressions should not be drawn as two independently registered pipeline stages: the synthesis log recognizes a combined three-input adder. Radix-4's routed clock period estimate is longer than shift-and-add (9.773 vs 8.763 ns), yet its half-length iteration sequence still wins elapsed execution time: 8-bit products take 39.092 vs 70.104 ns at their respective estimated Fmax (both exclude acceptance). At a common feasible frequency, latency is exactly half.''',
'divider_restoring':'''**Confirmed path.** After routing, the worst path is **a clock-enable path**, from `divisor_latched_reg[17]/C` to `remainder_reg[113]/CE`, not a remainder D-input subtract chain. It traverses `busy_i_55`, ten CARRY4s, and `quotient[127]_i_2`. Two final distribution nets have fanouts 262 and 256 and routing delays 1.618 and 1.567 ns. The synthesis worst path is different: remainder_register_reg[0] to remainder_reg[127]/D with 32 CARRY4s.\n\n**Engineering interpretation.** The routed endpoint and high fanout indicate divisor-dependent completion/exception enable distribution as the limiting path in this placement. The exact Boolean meaning of the generated busy_* cells is not proved by their names alone. A general statement that “the subtraction is the critical path” would fail to describe this routed report. The compare/subtract datapath remains part of the architecture but is not the listed worst routed endpoint.''',
'divider_two_step':'''**Confirmed path.** The routed launch is `divisor_latched_reg[1]/C`, the endpoint is `remainder_reg[122]/D`, and 51 CARRY4s plus two LUT4s and one LUT5 form 54 logic levels. The cell sequence runs through `partial_quotient_reg[1]_i_130` and its carry chain, `remainder_reg[3]_i_2` through the high-bit remainder carry chain, `partial_quotient[0]_i_10`, and `remainder[122]_i_1`.\n\n**RTL-confirmed cause and interpretation.** `trial_remainder_second` depends on `next_remainder`, so both restoring decisions and their intervening arithmetic must settle within **one clock**, with no interstage register. This lengthens the dependent combinational path. The routed logic delay is 9.293 ns versus 2.747 ns for the restoring core's worst routed path (which ends at CE); synthesis also reports 54 versus 34 levels and 11.695 versus 6.456 ns data-path delay. The lower Fmax estimate (72.207 vs 131.527 MHz) is consistent with this serial within-cycle dependency, not a slower two-cycle pipeline. At 100 MHz setup fails for 258 endpoints. Even at their respective estimated Fmax, half the cycles yields only about 1.098x execution speedup: 4 x 13.849 = 55.396 ns versus 8 x 7.603 = 60.824 ns for 8-bit division.''',
'matrix_multiplier':'''**Confirmed path.** The routed worst path launches at `dot_product_index_reg[1]/C` and ends at `matrix_c_reg[9][18]/D`. The listed chain includes address/selection LUTs, `matrix_c_reg[0][3]_i_6` (MUXF7), arithmetic carry resources, and final `matrix_c[9][18]_i_2` LUT3. It has five CARRY4s and eleven other logic levels; routing contributes 8.459 of 13.294 ns (63.63%). An early selected-address net has fanout 108 and 1.571 ns route delay, and a later arithmetic net has fanout 41 and 1.434 ns route delay. Synthesis's worst path instead starts at matrix_b_reg[25][3] and ends at matrix_c_reg[32][17].\n\n**Engineering interpretation.** Shared k addressing affects input-array multiplexing, then the combinational product and accumulation feeding row storage. Routing between selection and arithmetic, with shared operand/control fanout, explains why parallel lanes increase spatial work per cycle without guaranteeing a high clock rate. The generated cell names do not prove an exact boundary for every function-local addition. At 100 MHz setup fails for 1003 endpoints; the n-squared cycle count is a functional result, not proof that those cycles meet a 10 ns physical period.'''
}

def measured(name, metrics):
    s=metrics['synthesis'][name]; r=metrics['implementation'][name]
    text='## Measured hardware utilization\n\n**Report facts.** Pinned Vivado 2025.2 run `'+RUN_ID+'`, `xc7z010clg400-1`, OOC, one fixed hardware configuration, 10 ns clock constraint.\n\n'
    text+=table(['Stage','LUTs','FFs','CARRY4','DSP','BRAM'],[(stage,int(float(d['LUT'])),int(float(d['FF'])),int(float(d['CARRY4'])),int(float(d['DSP'])),int(float(d['BRAM']))) for stage,d in [('Synthesis',s),('Routed',r)]])
    text+='\nSources: '+report(name,'synthesis','utilization.rpt')+', '+report(name,'implementation','utilization.rpt')+', '+link(RUN/name/'default/logs/vivado.log','Vivado synthesis/implementation log')+'.\n\n'+RESOURCE_TEXT[name]+'\n\n'
    text+='## Measured critical timing paths\n\n'
    text+=table(['Stage','Startpoint clock pin','Endpoint','Logic composition','Data delay (logic + route)'],[(stage,*[timing_fields(name,stage)[key] for key in ['Source','Destination','Logic Levels','Data Path Delay']]) for stage in ['synthesis','implementation']])
    text+='\n'+table(['Stage','Setup WNS (ns)','Hold WHS (ns)','Setup failing endpoints','Estimated Fmax (MHz)'],[(stage,d['WNS_ns'],d['WHS_ns'],int(float(d['setup_failing_endpoints'])),f"{float(d['estimated_Fmax_MHz']):.3f}") for stage,d in [('Synthesis',s),('Routed',r)]])
    text+='\n'+TIMING_TEXT[name]+'\n\nSources: '+report(name,'synthesis','critical_path.rpt')+', '+report(name,'implementation','critical_path.rpt')+', '+report(name,'implementation','top_10_timing_paths.rpt')+', '+report(name,'implementation','timing_summary.rpt')+'.\n\n'
    text+='Fmax is the report pipeline estimate `1000 / (10 - same_clock_setup_slack)` MHz, including setup/clock effects; it is not `1000 / data_path_delay`. It has not been established by rerouting at that frequency. External input/output delays are absent, so interface timing is unconstrained. Internal hold timing passes in the pinned run, but successful routing alone does not imply setup timing closure. The DRC includes ZPS7-1 (PS7 not instantiated); see '+report(name,'implementation','drc.rpt')+'. No synthesis was rerun for this documentation.\n'
    return text

def mult_doc(name):
    rad=name=='multiplier_radix4';s=2 if rad else 1;w=258 if rad else 256
    intro=f'''# {name}

## Architecture overview

Source of truth: {link(ROOT/'rtl'/f'{name}.v', 'RTL source')}. **Confirmed RTL behavior:** an unsigned iterative {'base-4 digit' if rad else 'binary shift-and-add'} multiplier with runtime widths 8, 16, 32, 64, and 128 bits. One reusable arithmetic update processes {s} multiplier bit{'s' if rad else ''} per working edge. The completed result has 256 output bits. {'This is ordinary unsigned radix-4, not signed Booth multiplication.' if rad else ''}

{COMMON}
The completed `product` holds throughout idle, acceptance and calculation, then changes on completion. Invalid modes produce zero one clock after acceptance, not immediately on acceptance.

## Mathematical algorithm

Let A and B be the masked operands, S the running sum, M the shifted multiplicand, and Q the shifted multiplier (mathematical aliases for `accumulator`, `multiplicand_shift`, `multiplier_shift`; these are not extra RTL signals). Initialize S=0, M=A, Q=B. Iteration t computes:

```text
{'d = Q & 3' if rad else 'd = Q & 1'}
P = {'0, M, 2M, or 3M according to d' if rad else '(d == 1) ? M : 0'}
S_next = S + P
M_next = M << {s}
Q_next = Q >> {s}
```

After {('w/2' if rad else 'w')} iterations, `S = A*B`. Equivalently `A*B = sum_t (digit_t * A * 2^({s}*t))`. {'All multiples and sums are 258 bits; 3M is explicitly M+(M<<1), and product takes next_accumulator[255:0]. A 128-by-128 unsigned product fits 256 bits.' if rad else 'All partial products and sums are 256 bits. A 128-by-128 unsigned product fits 256 bits.'} The final edge uses `next_accumulator`, so the last digit contribution is included.

## Input and output signals

{ports(name)}
## Internal registers and combinational values

{regs(name)}
`current_multiplier_bits` is a {s}-bit wire; `selected_partial_product` is {w}-bit {'combinational reg' if rad else 'wire'}; `next_accumulator` is a {w}-bit wire. Neither the wires nor the combinational case expression are additional clocked storage.

## Datapath description

At acceptance, the mask function zeroes unused upper input bits and the multiplicand is extended to {w} bits. `multiplier_shift[{s-1}:0]` selects the partial product. The accumulator adder feeds both the working sum register and the completed-product register. Working registers shift by {s} after every arithmetic update. The product register is enabled only at completion or reset. Width decode and iteration comparison determine when the next sum is published.

## Control logic description

The branch priority is reset, idle acceptance, invalid-width completion, then arithmetic iteration. Every normal working edge increments `iteration_count` by 1. Completion compares the old count against `{'(selected_width >> 1) - 1' if rad else 'selected_width - 1'}`. Busy clears and done asserts on the same edge as the final sum is exported. Starts while busy are ignored.

{diagrams(name)}
## Cycle-by-cycle numerical example

Use `mode=000` (8 bits), A=13, B=11, expected product 143. All values below are decimal except the explicitly marked multiplier digit. Working-register columns show **post-edge** values. `product` is assumed zero after reset and holds zero until the final edge. `selected digit` and added P use pre-edge values.

'''
    rows=[(0,'accept','—',13,11,0,0,'1 / 0',0)]
    m,q,acc=13,11,0
    for t in range(1,8//s+1):
        d=q&((1<<s)-1);p=m*d;acc+=p;m<<=s;q>>=s;last=t==8//s
        rows.append((t,f'{d:0{s}b}',p,m,q,acc,t,'0 / 1' if last else '1 / 0',143 if last else 0))
    intro+=table(['Edge','Selected digit (binary)','Added P','multiplicand_shift','multiplier_shift','accumulator','iteration_count','busy / done','product'],rows)
    intro+=f'''
At edge {8//s+1}, with start low, `done=0`, `busy=0`, product=143. The example includes leading-zero digits because there is no data-dependent early exit.

## Execution cycle derivation

Acceptance initializes count=0 and performs no multiplication update. One edge consumes {s} bit{'s' if rad else ''}; the supported widths are all divisible by {s}. Thus normal L={'w/2' if rad else 'w'} and initiation interval L+1. Widths 8/16/32/64/128 require {('4/8/16/32/64' if rad else '8/16/32/64/128')} execution clocks. Invalid mode has L=1. Matrix/host/UART transfers are outside this core latency definition.

## Runtime operand-width selection

{MODE_TABLE}
{WIDTH}
## Advantages and disadvantages

'''
    intro+=('Advantages: two bits per edge halves the iteration count and common-clock execution latency; exact unsigned full product; reusable runtime-width hardware. Disadvantages: more complex digit-dependent combinational arithmetic (including 3M), wide signal fanout, and a slightly lower measured Fmax than shift-and-add. The measured area advantage is tool/mapping dependent, not guaranteed by the algorithm.\n' if rad else 'Advantages: simple binary recurrence, one conditional add per cycle, exact full-width unsigned result, and a measured routed setup pass at 100 MHz. Disadvantages: one cycle per selected bit, broad accumulator/carry logic, fixed maximum-size storage even for 8-bit operations, and no overlap between operations.\n')
    return intro

def div_doc(name):
    two=name=='divider_two_step';s=2 if two else 1
    text=f'''# {name}

## Architecture overview

Source of truth: {link(ROOT/'rtl'/f'{name}.v','RTL source')}. **Confirmed RTL behavior:** unsigned restoring division, consuming {s} dividend bit{'s' if two else ''} per working edge, most significant selected bit first. {'Two restoring recurrences are cascaded combinationally within one cycle; this is not a pipelined divider and not a radix-4 quotient-digit guess.' if two else 'One compare/conditional-subtract recurrence is reused each clock.'} Runtime widths are 8, 16, 32, 64, 128; the quotient and remainder ports are each 128 bits.

{COMMON}
`quotient`, `remainder`, and `divide_by_zero` hold through acceptance and work, and update together at completion.

## Mathematical algorithm

For masked dividend X and nonzero divisor D, initialize R=0 and Q=0. Process selected dividend bits b from MSB to LSB:

```text
T = 2*R + b
q = (T >= D)
R_next = q ? T-D : T
Q_next = 2*Q + q
```

Here R/Q/T/q are mathematical aliases for `remainder_register`, `partial_quotient`, `trial_remainder`, `subtraction_decision`, not added RTL registers. The 129-bit trial remainder compares against the zero-extended 128-bit divisor. The invariant 0 <= R < D gives the exact final relation X = Q*D + R. “Restoring” is implemented by keeping the trial value if subtraction is not permitted; no separate restore clock exists.

{'For the second recurrence, b is dividend_shift[126], R is next_remainder, and Q is next_partial_quotient. The first recurrence uses bit 127. next_remainder_second and next_partial_quotient_second are the values captured on the working edge, with no intervening register.' if two else 'The incoming bit is dividend_shift[127]. Initial left alignment places the selected dividend MSB in bit 127, then each edge shifts the dividend left by one.'}

## Input and output signals

{ports(name)}
## Internal registers and combinational values

{regs(name)}
First-step wires are `incoming_dividend_bit` (1), `trial_remainder` (129), `subtraction_decision` (1), `next_remainder` (129), and `next_partial_quotient` (128). {'Second-step wires have the same corresponding widths: incoming_dividend_bit_second, trial_remainder_second, subtraction_decision_second, next_remainder_second, next_partial_quotient_second. None stores an intermediate cycle result.' if two else ''}

## Datapath description

At acceptance the two operands are masked; the original dividend and selected-width all-ones quotient mask are saved for divide-by-zero. `dividend_shift = masked_dividend << (128-selected_width)` aligns the input stream. Trial remainder formation concatenates the low 128 remainder bits and the incoming bit. Comparison controls subtraction and quotient appending. {'The second identical logical recurrence consumes the first result before the same clock edge.' if two else 'The next remainder and quotient feed their working registers.'} Completed outputs use the **next** recurrence results, not the old working values. Only remainder bits [127:0] are exported.

## Control logic description

Priority is reset, idle acceptance, invalid width, masked divisor zero, then normal arithmetic. Invalid mode completes at edge 1 with quotient=0, remainder=0, divide_by_zero=0, even if the raw divisor is zero. For a valid mode with masked divisor zero, edge 1 returns quotient=`quotient_mask` (2^w-1), remainder=masked dividend and divide_by_zero=1. A raw nonzero divisor whose selected low bits are zero therefore follows this exception path.

Normal edges increment `iteration_count` by {s} and shift `dividend_shift` by {s}. The terminal test is `iteration_count == selected_width - {s}` using the pre-edge count. {'Both quotient bits have been appended when the terminal values are exported.' if two else 'The last quotient bit is included when the terminal values are exported.'} The exception paths do not perform normal working-register updates.

{diagrams(name)}
## Cycle-by-cycle numerical example

Use mode=000 (8 bits), dividend 173 (`10101101`), divisor 13. Expected quotient 13 and remainder 4, since 173=13*13+4. Each row shows the bit{' pair' if two else ''} consumed that cycle; remainder and quotient are decimal. For compactness `stream` is `dividend_shift >> 120`, the high 8 bits of the actual 128-bit stream register. R and Q are the actual working registers' values.

'''
    rows=[]; R=Q=0;stream=173
    rows.append([0,'accept','—',0,0,0,173,'1 / 0','0 / 0 / 0'])
    for edge in range(1,8//s+1):
        details=[];bits=''
        for _ in range(s):
            bit=(stream>>7)&1;bits+=str(bit);T=2*R+bit;dec=int(T>=13);R=T-13 if dec else T;Q=2*Q+dec;stream=(stream<<1)&255
            details.append(f'T={T}, q={dec}, R={R}, Q={Q}')
        last=edge==8//s
        rows.append([edge,bits,'; '.join(details),R,Q,edge*s,stream,'0 / 1' if last else '1 / 0','13 / 4 / 0' if last else '0 / 0 / 0'])
    text+=table(['Edge','Consumed bits (MSB first)','Within-cycle recurrence(s)','remainder_register','partial_quotient','iteration_count','stream (high 8 bits)','busy / done','quotient / remainder / flag'],rows)
    text+=f'''
At edge {8//s+1}, start=0 gives busy=0, done=0 and completed outputs remain 13/4/0. Leading quotient zeros are still processed. Special-case example: valid 8-bit 173/0 accepts at edge 0 and completes at edge 1 with quotient=255, remainder=173, flag=1; invalid mode instead returns 0/0/0 at edge 1.

## Execution cycle derivation

No dividend bit is processed on acceptance. Each normal working edge consumes {s} bit{'s' if two else ''}; L={'w/2' if two else 'w'}. Widths 8/16/32/64/128 require {('4/8/16/32/64' if two else '8/16/32/64/128')} execution clocks. All supported widths are even, so {'no odd-width final-step handling is required' if two else 'the count reaches the width exactly'}. Invalid mode or divide-by-zero has L=1, independent of width. Initiation interval is L+1, since a busy completion edge cannot also accept start.

## Runtime operand-width selection

{MODE_TABLE}
{WIDTH}
The divisor zero test occurs after masking. The original masked dividend is retained specifically to produce the divide-by-zero remainder. Mode validity takes precedence over zero detection.

## Advantages and disadvantages

'''
    text+=('Advantages: half the restoring divider iteration count at a common clock; two quotient bits per edge with the same interface and exception semantics. Disadvantages: two dependent arithmetic recurrences make a longer combinational path, increase measured LUT/carry usage, and miss the 100 MHz setup target. Independent-clock execution speedup is much smaller than 2x.\n' if two else 'Advantages: regular unsigned MSB-first recurrence, one reusable compare/subtract step per edge, deterministic latency, well-defined zero-divisor behavior, and routed internal setup/hold pass at 100 MHz. Disadvantages: w execution clocks, maximum-width storage and arithmetic even at small runtime widths, and a high-fanout divisor-dependent output-enable path in this implementation.\n')
    return text

MATRIX_EXAMPLE = [
[1,0,0,'(1,2,3)','(1,2,3)','—'],
[2,0,1,'(8,10,12)','(9,12,15)','—'],
[3,0,2,'(21,24,27)','(0,0,0)','C[0,0..2]=(30,36,42)'],
[4,1,0,'(4,8,12)','(4,8,12)','—'],
[5,1,1,'(20,25,30)','(24,33,42)','—'],
[6,1,2,'(42,48,54)','(0,0,0)','C[1,0..2]=(66,81,96)'],
[7,2,0,'(7,14,21)','(7,14,21)','—'],
[8,2,1,'(32,40,48)','(39,54,69)','—'],
[9,2,2,'(63,72,81)','(0,0,0)','C[2,0..2]=(102,126,150)']]

def matrix_doc():
    name='matrix_multiplier'
    return f'''# matrix_multiplier

## Architecture overview

Source of truth: {link(ROOT/'rtl/matrix_multiplier.v','RTL source')}. **Confirmed RTL behavior:** unsigned 8-bit matrices, runtime n=3,5,7, fixed storage for 7x7 inputs/results, and seven spatial column lanes. Each working edge computes one k contribution for all active columns of one row. It computes matrix multiplication, not element-wise multiplication. Completed elements are unsigned 19-bit sums.

{COMMON}
Loads are permitted only while idle, `start=0`, `load_en=1`, and `load_index<49`. `load_matrix_b` chooses A or B. Start has priority over a simultaneous load, and all loads are ignored while busy. A/B storage holds across operations. C entries hold until reset or a later active-row store. Reading during computation may expose old and new rows together; read the complete result after done. Size=11 accepts a request then pulses done one clock later with C intact.

## Mathematical algorithm

For 0 <= i,j < n:

```text
C[i,j] = sum(k=0..n-1) A[i,k] * B[k,j]
```

The shared row is `current_row=i`; the shared reduction index is `dot_product_index=k`; generated lane j has constant `COLUMN=j`. At each edge, active lane j adds the full product to its running sum. On k=n-1 the final addition goes directly into C[i,j] and its accumulator is cleared. This avoids an extra row-store clock. `multiply_shift_add` is an eight-iteration combinational function, unrolled into hardware; it is not an eight-clock invocation of `multiplier_shift_add`. Its local recurrence adds shifted A for each set bit of B.

Maximum element product is 255*255=65025 (16 bits). Maximum sum is 7*65025=455175 < 2^19=524288. Zero extension `{{3'd0, lane_product[j]}}` preserves unsigned 19-bit accumulation; no supported input overflows.

## Input and output signals

{ports(name)}
## Internal registers and combinational values

{regs(name)}
`lane_product[0:6]` is an array of 16-bit wires. `first_lane_product` (16) and `first_lane_accumulator` (19) are aliases of lane 0, not additional hardware lanes, registers, or I/O ports. `read_data` is combinational. `index7` is a combinational address function and `multiply_shift_add` is a combinational arithmetic function.

## Datapath description and internal parallelism

`index7(row,column)` evaluates `(row<<3)-row+column`, i.e. 7*row+column, for every supported size. A selector supplies A[i,k] once to all lanes. Each lane independently selects B[k,j], forms one full 8x8 product, and adds it to a 19-bit accumulator. The generate loop instantiates **seven** lane expressions; `COLUMN<matrix_size` makes unused lane products zero. The clocked lane loop updates only lanes j<n. There are therefore n useful products and n useful sum updates per execution edge (3/5/7), with seven physical lane structures retained.

At each final k edge, all n output columns for the current row are stored simultaneously at `matrix_c[index7(current_row,j)]`. There is no single serial C write port in the RTL. The generated combinational bit loop within each product and the seven column lanes provide two levels of internal parallel hardware evaluation. Across rows and reduction terms, execution is sequential. There is no independent lane FSM or registered multiplier pipeline.

A, B and C have 49 entries each. Address selection and asynchronous C readout are part of the datapath. External loading supplies just one A or B element per load edge; it is separate from the parallel compute operation.

## Control logic description

Reset clears all arrays, lane sums, counters and flags. Idle start latches size, sets busy, clears row/k/sums and performs no multiply-accumulate. While busy with matrix_size=0, completion leaves C untouched. During a valid calculation, if k<n-1 active lanes accumulate and k increments. If k=n-1 active lanes store sum+final product and clear their accumulators; k returns to 0. A nonfinal row increments current_row; the final row instead clears busy and asserts done. The final current_row is retained (n-1). The mode case is a decoder, not an FSM state case.

{diagrams(name)}
## Cycle-by-cycle numerical example

Use size_mode=00 (3x3). Load both A and B as:

```text
1 2 3
4 5 6
7 8 9
```

For each input matrix, write index/value pairs `0:1, 1:2, 2:3, 7:4, 8:5, 9:6, 14:7, 15:8, 16:9` with one valid load per edge, start=0 and the correct load_matrix_b. This needs 18 load edges; loading is excluded from the following compute latency. Assume reset C=0 before loading. Acceptance edge 0 sets busy=1, done=0, row=k=0 and all lane sums=0. Rows below show pre-edge row/k, product vectors, post-edge accumulators and stores for active lanes 0..2; lanes 3..6 stay zero.

{table(['Edge','Row before','k before','Products lanes 0..2','Accumulators after','C stores'], MATRIX_EXAMPLE)}
After edges 1,2,4,5,7,8 the k index advances to 1,2 respectively; edges 3,6,9 reset it to 0. Edges 3 and 6 advance row to 1 and 2; edge 9 retains row=2, sets busy=0 and done=1. All preceding compute edges have busy=1, done=0. Edge 10 with start=0 clears done and holds C. Final C is:

```text
 30  36  42
 66  81  96
102 126 150
```

Read those values at indices 0,1,2; 7,8,9; 14,15,16. Results outside the active 3x3 remain unchanged; address 49 or above returns zero.

## Execution cycle derivation: why n squared

There are n rows. Each row consumes n reduction terms, one term per edge, while all n columns are computed concurrently. Therefore L = n rows * n k-edges/row = **n^2** clocks: 9,25,49. Equivalently n^3 scalar products / n products per clock = n^2 clocks. This relies on sufficient spatial lanes for every selected column and inclusion of the final product in the row-store edge; the RTL implements both. Acceptance is a separate edge; there is no extra row-commit or done edge. Initiation interval is n^2+1 for repeated calculations on already loaded inputs. Invalid size gives L=1.

The n^2 figure excludes matrix loading, asynchronous readout, and UART/GUI/host work. Fresh inputs require at least 2n^2 valid single-element load edges. Loading plus a separate acceptance edge plus compute therefore occupies at least 3n^2+1 rising edges before readout, under this edge-count convention. This is not an end-to-end interface throughput measurement.

## Runtime matrix-size selection

{table(['size_mode','matrix_size','Active lanes','Execution clocks'], [('`00`',3,'0..2',9),('`01`',5,'0..4',25),('`10`',7,'0..6',49),('`11`',0,'None; C preserved',1)])}
The mode is decoded only on acceptance. size_mode_latched is written but never used afterward; matrix_size controls both counter bounds and lane gating. Neither element bit width nor physical array depth changes. Row stride remains seven even for 3x3 and 5x5, so a compact n*row+column layout would address the wrong elements. Mode changes while busy are ignored. All seven lanes and arrays exist for every runtime size; LUT/FF counts remain constant, while useful activity and cycle counts vary.

## Advantages and disadvantages

Advantages: all columns of a row progress concurrently; n^2 compute clocks; exact unsigned sums without overflow for supported matrices; runtime sizes reuse storage and hardware; no extra finalization edge. Disadvantages: seven combinational multipliers and selection networks consume appreciable area, input loading is serial, the asynchronous C mux contributes interface logic, and the measured implementation misses the 100 MHz setup target. The hardware has fixed 8-bit unsigned elements and fixed maximum dimension seven. There is no overlapped load/compute or atomic full-matrix output update.
'''

def summary(metrics):
    text='''# Architecture summary and technical evaluation

These documents describe the five standalone files under `rtl/`; they do not describe the UART, board wrapper, GUI, or host protocol. **Confirmed RTL** means a declaration, expression, or clocked assignment directly supports the statement. **Report fact** means an existing Vivado artifact reports the value or mapped cell path. **Engineering interpretation** means an explanation consistent with that evidence, without claiming a unique synthesis cause.

'''
    text+='## Architecture documents\n\n'+''.join(f'- [{n}]({n}.md)\n' for n in NAMES)
    text+='''
## Provenance and cycle convention

Pinned run: `reports/runs/20261215_164110_319385`, selected by `reports/summary/latest_run.txt` when this documentation was created. Vivado 2025.2, `xc7z010clg400-1`, 10 ns (100 MHz) target, out-of-context synthesis/place/route. All five current RTL SHA-256 values match that run's manifest. See '''+link(RUN/'manifest.json','run manifest')+''' and [verification record](verification/verification.json).

Cycle 0 is acceptance. L counts subsequent rising edges through completion, after nonblocking updates. No explicit FSM exists in any module; each document uses a control-flow diagram of its actual branch structure. All modules have synchronous active-high reset, idle-only start acceptance, one-cycle done, and no overlap between operations. Start held high gives initiation interval L+1. Completed scalar outputs hold through new calculation; matrix C changes by completed row and must be read as a full result after done.

## Algorithms and measured compute cycles

'''
    text+=table(['Architecture','Work per execution edge','L','Supported normal L','Minimum initiation interval'],[
('multiplier_shift_add','One multiplier bit','w','8,16,32,64,128','w+1'),
('multiplier_radix4','One unsigned base-4 digit (2 bits)','w/2','4,8,16,32,64','w/2+1'),
('divider_restoring','One dividend bit, MSB first','w','8,16,32,64,128','w+1'),
('divider_two_step','Two dependent restoring steps','w/2','4,8,16,32,64','w/2+1'),
('matrix_multiplier','One k for all n active columns of one row','n^2','9,25,49','n^2+1')])
    text+='\nThe existing '+link(RUN/'summary/latency_summary.csv','simulation-derived latency table')+' agrees with these formulas. Invalid modes complete in one clock; dividers also complete divide-by-zero in one clock. Input transfers and matrix loading/readout are excluded.\n\n## Measured hardware and timing\n\n'
    text+=table(['Core','Synthesis LUT / FF','Routed LUT / FF','CARRY4','Routed WNS (ns)','Estimated routed Fmax (MHz)','100 MHz internal setup'],[(n,f"{int(float(metrics['synthesis'][n]['LUT']))} / {int(float(metrics['synthesis'][n]['FF']))}",f"{int(float(metrics['implementation'][n]['LUT']))} / {int(float(metrics['implementation'][n]['FF']))}",int(float(metrics['implementation'][n]['CARRY4'])),metrics['implementation'][n]['WNS_ns'],f"{float(metrics['implementation'][n]['estimated_Fmax_MHz']):.3f}",metrics['implementation'][n]['setup_timing_status']) for n in NAMES])
    text+='\nAll five use zero DSP, BRAM and LUT-as-memory in the pinned utilization reports. All reported internal hold checks pass. '+link(RUN/'summary/synthesis_summary.csv','Synthesis summary')+'; '+link(RUN/'summary/implementation_summary.csv','implementation summary')+'.\n\n## Why radix-4 uses fewer LUTs here\n\n'+RADIX_AREA
    text+='\nSources: '+link(RUN/'multiplier_radix4/default/logs/vivado.log','radix-4 synthesis log')+', '+link(RUN/'multiplier_shift_add/default/logs/vivado.log','shift-and-add synthesis log')+'; each core document links the physical utilization report.\n'
    text+='''
## Why radix-4 has lower execution latency

**RTL confirmed:** it shifts by two, consumes two multiplier bits, and terminates after w/2 iterations instead of w. No assumption about the number of nonzero bits is involved. At a common feasible clock it takes exactly half the compute time. **Report-based projection:** its estimated routed minimum period is 9.773 ns versus 8.763 ns, so execution speedup at each core's own estimated Fmax is 2*8.763/9.773=1.793x. At w=128 these are 625.472 vs 1121.664 ns. These are projections from same-clock setup slack, not newly verified operating points or transfer-inclusive measurements.

## Why two-step division has lower maximum frequency

**RTL confirmed:** the second trial remainder depends on the first next remainder, with no intermediate clocked storage. Both compare/subtract/select recurrences settle in one clock. **Report facts:** 54 routed logic levels including 51 CARRY4s, 13.656 ns data delay, WNS=-3.849 ns, and estimated Fmax=72.207 MHz, versus restoring's 12 routed levels and 131.527 MHz. Restoring's routed worst endpoint is remainder output **CE**, while two-step's is remainder output **D**; the path reports must not be described as identical chains. The synthesis reports also show deeper two-step logic (54 vs 34 levels). At each estimated Fmax the compute speedup is only 2*7.603/13.849=1.098x. Half the clocks does not guarantee half the time.

## Why the matrix multiplier completes in n squared cycles

**RTL confirmed:** the seven generated column lanes compute all n selected columns concurrently. Each row needs n k-steps, and there are n rows. The final k edge stores all n results with the final product already included and clears sums for the next row. There is no separate store cycle. L=n*n; this is spatially parallel matrix multiplication with serial row/k traversal, not a single multiply-accumulate taking n cubed clocks. Each lane's eight-bit shift-and-add function is itself combinational, so no eight-clock per-product cost exists. Seven physical lanes are present; n=3/5/7 activates 3/5/7 useful product and sum updates per edge. This trades area, muxing, fanout and routing for fewer execution cycles. The routed matrix path is dominated by routing (63.63%), and setup fails at 100 MHz.

## Why resources stay constant across runtime widths and sizes

**RTL confirmed:** there are no width/size parameters changing synthesized declarations. Scalar ports and working datapaths retain their maximum widths; masking and stopping counters choose runtime work. Matrix arrays remain 49 deep with seven lanes and 8-bit inputs/19-bit sums. Inactive columns are gated by conditions, not re-elaborated away. **Report scope:** one synthesized configuration per core was measured, not five width-specific netlists or three size-specific netlists. The same hardware resource count applies to every selected mode. Switching activity, latency, and power under actual workloads may change; runtime selection alone does not prove lower physical area or power.

## Timing-path investigation and limits

The per-core notes cite both synthesized and routed `critical_path.rpt`, `top_10_timing_paths.rpt`, utilization, logs, and timing summaries. Routed limiting paths are:

'''
    text+=table(['Core','Routed source','Routed endpoint','Logic delay ns','Route delay ns'],[(n,timing_fields(n,'implementation')['Source'],timing_fields(n,'implementation')['Destination'],metrics['implementation'][n]['logic_delay_ns'],metrics['implementation'][n]['routing_delay_ns']) for n in NAMES])
    text+='''
Fmax is `1000/(10 - same_clock_setup_slack_ns)` MHz from the existing extraction flow. It includes clock/setup effects; it is not simply the inverse of data-path delay. No new synthesis, placement or routing was run. Two-step division and matrix multiplication have negative routed setup slack at 100 MHz; 100 MHz latency figures in the existing performance analysis are cycle-based projections for those modules. OOC reports omit external I/O delays and do not establish board interface timing. ZPS7-1 is present in DRC reports. Existing vectorless power reports are estimates, not power measurements.

Aggregate flat utilization and generated cell names do not uniquely assign all LUTs to source expressions or prove each synthesis optimization. Arithmetic factoring and register replication explanations are labeled interpretations where needed. This documentation makes no claim that a different device, constraint, placement seed or synthesis tool would preserve the same relative area/timing results.

## Generated assets and verification

Each core has a control-flow and hardware-datapath DOT file under [diagrams/](diagrams/), plus rendered SVG and PNG (10 diagrams, 30 diagram assets). Markdown embeds SVG and links all formats. [generate_architecture.py](generate_architecture.py) rebuilds notes and renders diagrams with Graphviz; pass `--dot` for a nonstandard executable location. The pinned report run and RTL hashes guard against silently documenting mismatched sources.

[verification/verify_architecture.py](verification/verify_architecture.py) checks all documented numerical traces against an independent recurrence and the actual RTL through an isolated simulation bench, verifies all diagrams render, checks asset signatures and Markdown links, and checks current source/report-manifest hashes. It writes [verification/verification.json](verification/verification.json). [verification/rtl_examples.sv](verification/rtl_examples.sv) is a documentation-only trace bench; original RTL, testbenches, UART, GUI and performance-analysis files are untouched. See the verification record for exact checks and the limitations of simulation and diagram review.
'''
    return text

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dot',default='dot');args=ap.parse_args()
    manifest=json.loads((RUN/'manifest.json').read_text())
    for name in NAMES:
        rel=f'rtl/{name}.v'
        assert hashlib.sha256((ROOT/rel).read_bytes()).hexdigest()==manifest['sources'][rel], f'RTL/report mismatch: {rel}'
    metrics={stage:{row['architecture']:row for row in csv.DictReader((RUN/'summary'/f'{stage}_summary.csv').open())} for stage in ['synthesis','implementation']}
    DIAG.mkdir(parents=True,exist_ok=True)
    for name in NAMES:
        control(name);datapath(name)
        doc=mult_doc(name) if name.startswith('multiplier') else div_doc(name) if name.startswith('divider') else matrix_doc()
        (HERE/f'{name}.md').write_text(doc+'\n'+measured(name,metrics))
    (HERE/'architecture_summary.md').write_text(summary(metrics))
    for dot in sorted(DIAG.glob('*.dot')):
        for fmt in ['svg','png']:
            subprocess.run([args.dot,'-T'+fmt,str(dot),'-o',str(dot.with_suffix('.'+fmt))],check=True)
    print('Generated 6 Markdown documents and 10 DOT/SVG/PNG diagram sets.')

if __name__=='__main__':main()

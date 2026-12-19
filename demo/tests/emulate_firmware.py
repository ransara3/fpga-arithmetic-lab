#!/usr/bin/env python3
"""Run the actual ARM ELF with mocked UART/timer/AXI registers (no hardware).
Optional test deps: unicorn, pyelftools. No arithmetic datapath is emulated;
AXI result registers are deliberately preloaded with fixtures.
"""
import collections
from pathlib import Path
import struct
import sys
sys.path.insert(0, str(Path(__file__).parents[1]/'build/test_deps'))
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_MEM_READ, UC_HOOK_MEM_WRITE, UC_HOOK_BLOCK
from unicorn.arm_const import UC_CPU_ARM_CORTEX_A9

ROOT=Path(__file__).parents[1]
UART=0xe0001000
TIMER=0xf8f00200
AXI=0x40000000


class BoardModel:
    def __init__(self):
        self.cpu=Uc(UC_ARCH_ARM,UC_MODE_ARM)
        self.cpu.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A9)
        for addr,size in [(0x100000,0x40000),(UART,0x1000),(0xf8f00000,0x1000),(AXI,0x1000)]:
            self.cpu.mem_map(addr,size)
        with (ROOT/'build/no_vitis/demo.elf').open('rb') as f:
            elf=ELFFile(f);self.entry=elf.header.e_entry
            for seg in elf.iter_segments():
                if seg.header.p_type=='PT_LOAD':self.cpu.mem_write(seg.header.p_vaddr,seg.data())
        self.rx=collections.deque()
        self.tx=bytearray()
        self.registers={AXI+0xe0:0x42544e33}
        self.starts=0
        self.writes=[]
        self.tick=0
        self.timeout=False
        self.target_lines=1
        self.cpu.hook_add(UC_HOOK_MEM_READ,self.read)
        self.cpu.hook_add(UC_HOOK_MEM_WRITE,self.write)
        self.cpu.hook_add(UC_HOOK_BLOCK,self.block)

    def read(self,uc,access,addr,size,value,data):
        if addr==UART:
            value=self.registers.get(addr,0)&~3  # hardware clears FIFO reset bits
        elif addr==UART+0x2c:
            value=0 if self.rx else 2
        elif addr==UART+0x30:
            value=self.rx.popleft() if self.rx else 0
        elif addr==TIMER:
            self.tick+=325000;value=self.tick&0xffffffff
        elif addr==TIMER+4:
            value=self.tick>>32
        elif UART<=addr<UART+0x1000 or AXI<=addr<AXI+0x1000 or TIMER<=addr<TIMER+0x10:
            value=self.registers.get(addr,0)
        else:return
        uc.mem_write(addr,struct.pack('<I',value))

    def write(self,uc,access,addr,size,value,data):
        if UART<=addr<UART+0x1000 or AXI<=addr<AXI+0x1000 or TIMER<=addr<TIMER+0x10:
            self.registers[addr]=value;self.writes.append((addr,value))
        if addr==UART+0x30:self.tx.append(value&255)
        if addr==AXI:
            if value==4:
                if not self.registers.get(AXI+4,0)&1:
                    self.registers[AXI+4]=2048
                    self.registers[AXI+0xe8]=self.registers.get(AXI+0xe8,0)+1
            elif value==8:
                self.registers[AXI+4]=0
                self.registers[AXI+0xe8]=self.registers.get(AXI+0xe8,0)+1
            elif value in (1,2):
                config=self.registers[AXI+8]
                self.registers[AXI+0xe4]=config|256
                for i in range(4):
                    self.registers[AXI+0x100+4*i]=self.registers.get(AXI+0x10+4*i,0)
                    self.registers[AXI+0x110+4*i]=self.registers.get(AXI+0x20+4*i,0)
                self.registers[AXI+0xe8]=self.registers.get(AXI+0xe8,0)+1
                if value==2:self.registers[AXI+4]=1024|4096
                else:self.button_start()

    def button_start(self):
        op=(self.registers[AXI+0xe4]>>4)&3
        self.starts+=1
        self.registers[AXI+0xf0]=self.registers.get(AXI+0xf0,0)+1
        self.registers[AXI+0xe8]=self.registers.get(AXI+0xe8,0)+1
        self.registers[AXI+4]=4096|(1 if self.timeout else [6,0x18,0x20][op])

    def block(self,uc,addr,size,data):
        if self.tx.count(b'\n')>=self.target_lines:uc.emu_stop()

    def command(self,line,expected_lines=1):
        from unicorn.arm_const import UC_ARM_REG_PC
        self.tx.clear();self.target_lines=expected_lines
        self.rx.extend(line.encode('ascii'))
        self.cpu.emu_start(self.entry,0,count=4000000)
        self.entry=self.cpu.reg_read(UC_ARM_REG_PC)
        text=self.tx.decode('ascii')
        assert text.count('\n')==expected_lines,repr(text)
        return text

    def fixture(self,off,value,words):
        for i in range(words):self.registers[AXI+off+4*i]=(value>>(32*i))&0xffffffff


def main():
    b=BoardModel()
    assert b.command('PING\n')=='PONG 2 25000000\n'
    assert b.registers[UART+4]==0x20
    cd=b.registers[UART+0x18];div=b.registers[UART+0x34]
    assert abs(100000000/(cd*(div+1))-115200)<115200*.03
    b.fixture(0x40,143,8);b.fixture(0x60,143,8);b.fixture(0xc0,8,1);b.fixture(0xc4,4,1)
    expected=f'OK MUL {143:064x} {143:064x} 8 4\n'
    assert b.command('MUL 8 d b\n')==expected
    a=0xf123456789abcdef0123456789abcdef
    c=0x8123456789abcdef0000000000000003
    # Arbitrary fixture verifies all 256 result bits survive ARM/UART transfer.
    result=0xfedcba98765432100123456789abcdef123456789abcdef0fedcba9876543210
    b.fixture(0x40,result,8);b.fixture(0x60,result,8)
    assert b.command(f'MUL 128 {a:x} {c:x}\n')==f'OK MUL {result:064x} {result:064x} 8 4\n'
    assert [b.registers[AXI+0x10+i*4] for i in range(4)]==[(a>>(32*i))&0xffffffff for i in range(4)]
    assert [b.registers[AXI+0x20+i*4] for i in range(4)]==[(c>>(32*i))&0xffffffff for i in range(4)]
    for off,v in [(0x80,4),(0x90,1),(0xa0,4),(0xb0,1)]:b.fixture(off,v,4)
    b.fixture(0xc8,8,1);b.fixture(0xcc,4,1)
    assert b.command('DIV 8 d 3\n')==f'OK DIV {4:032x} {1:032x} {4:032x} {1:032x} 8 4 0 0\n'
    for n in [3,5,7]:
        for i in range(n):
            for j in range(n):b.fixture(0x600+4*(7*i+j),i*n+j+10,1)
        b.fixture(0xd0,n*n,1)
        response=b.command(f'MAT {n} '+' '.join(f'{i+1:x}' for i in range(2*n*n))+'\n')
        assert response==f'OK MAT {n} {n*n} '+' '.join(f'{i+10:08x}' for i in range(n*n))+'\n'
        assert b.registers[AXI+0x400+4*(7*(n-1)+n-1)]==n*n
    assert b.command('MUL 8 100 3\n')=='ERR operand_hex_or_range\n'
    assert b.command('bad\nPING\n',2)=='ERR command\nPONG 2 25000000\n'
    assert b.command('x'*1100+'\nPING\n',2)=='ERR line_too_long_or_timeout\nPONG 2 25000000\n'
    # Upload/STATE path must remain armed indefinitely, without a START write.
    before=b.starts
    assert b.command(f'UPLOAD MUL 128 {a:x} {c:x}\n').startswith('OK UPLOAD ')
    assert b.starts==before
    waiting=b.command('STATE\n')
    assert ' GUI MUL 128 ' in waiting and waiting.split()[3]=='5120'
    sys.path.insert(0,str(ROOT))
    from gui import decode_state
    decoded=decode_state(waiting)
    assert decoded.armed and not decoded.complete and (decoded.a,decoded.b)==(a,c)
    b.tick+=3250000000
    assert b.command('STATE\n').startswith('STATE ')
    b.button_start()
    state=b.command('STATE\n')
    assert state.split()[10:12]==[f'{result:064x}',f'{result:064x}']
    # Maximum matrix snapshot includes every uploaded input and FPGA result.
    n=7
    assert b.command(f'UPLOAD MAT {n} '+' '.join(f'{i+1:x}' for i in range(98))+'\n').startswith('OK UPLOAD ')
    state=b.command('STATE\n');tokens=state.split()
    assert len(tokens)==11+3*n*n and len(state)<2048
    assert [int(x,16) for x in tokens[10:10+49]]==list(range(1,50))
    assert [int(x,16) for x in tokens[59:108]]==list(range(50,99))
    decoded=decode_state(state)
    assert decoded.matrix_a==tuple(range(1,50)) and decoded.matrix_b==tuple(range(50,99))
    assert b.command('CANCEL\n')=='OK CANCEL\n'
    b.timeout=True
    assert b.command('MUL 8 d b\n')=='ERR fpga_timeout_reset_required\n'
    assert b.command('PING\n')=='PONG 2 25000000\n'
    print('PASS actual ARM ELF emulation: startup, UART configuration, PING, full-width transfers, scalar/matrix uploads wait for button, coherent snapshots include all matrix inputs, cancel, malformed recovery, FPGA timeout; all peripherals mocked')


if __name__=='__main__':main()

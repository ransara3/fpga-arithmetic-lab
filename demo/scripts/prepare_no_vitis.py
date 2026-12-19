#!/usr/bin/env python3
"""Extract the matching Vivado PS initialization, bitstream and clocks from XSA."""
from decimal import Decimal
from pathlib import Path
import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
import zipfile
from xsa_address import extract


def prepare(xsa, output):
    base = extract(xsa)
    with zipfile.ZipFile(xsa) as z:
        roots = [ET.fromstring(z.read(n)) for n in z.namelist() if n.endswith('.hwh')]
        processors = [m for r in roots for m in r.iter('MODULE') if m.get('MODTYPE') == 'processing_system7']
        if len(processors) != 1:
            raise ValueError('Expected exactly one PS7 in exported XSA')
        params = {p.get('NAME'): p.get('VALUE') for p in processors[0].iter('PARAMETER')}
        def hz(key):
            value = Decimal(params[key])*1000000
            if value != int(value) or value <= 0:
                raise ValueError('Invalid exported clock: '+key)
            return int(value)
        cpu = hz('PCW_ACT_APU_PERIPHERAL_FREQMHZ')
        uart = hz('PCW_ACT_UART_PERIPHERAL_FREQMHZ')
        pl = hz('PCW_ACT_FPGA0_PERIPHERAL_FREQMHZ')
        if cpu % 2:
            raise ValueError('CPU clock must divide exactly by two for timer')
        if params.get('PCW_UART1_PERIPHERAL_ENABLE') != '1' or params.get('PCW_UART1_UART1_IO') != 'MIO 48 .. 49':
            raise ValueError('XSA does not route original ZYBO USB UART1 to MIO48/49')
        uartbase = int(params['PCW_UART1_BASEADDR'], 0)
        if uartbase != 0xe0001000 or int(params['PCW_DDR_RAM_BASEADDR'],0) > 0x100000 or int(params['PCW_DDR_RAM_HIGHADDR'],0) < 0x13ffff:
            raise ValueError('Unexpected UART/DDR memory map for standalone firmware')
        bitfiles = [n for n in z.namelist() if n.endswith('.bit')]
        inits = [n for n in z.namelist() if n.rsplit('/',1)[-1] == 'ps7_init.tcl']
        if len(bitfiles) != 1 or len(inits) != 1:
            raise ValueError('Export XSA with exactly one bitstream and PS initialization Tcl')
        output.mkdir(parents=True, exist_ok=True)
        (output/'demo.bit').write_bytes(z.read(bitfiles[0]))
        (output/'ps7_init.tcl').write_bytes(z.read(inits[0]))
    config = {
        'DEMO_BASEADDR': base, 'DEMO_UART_BASEADDR': uartbase,
        'DEMO_CLOCK_HZ': pl, 'DEMO_UART_CLOCK_HZ': uart, 'DEMO_TIMER_HZ': cpu//2
    }
    header = '/* Generated from exported XSA; do not substitute board defaults. */\n#ifndef BAREMETAL_HW_H\n#define BAREMETAL_HW_H\n'
    header += ''.join(f'#define {k} 0x{v:x}u\n' for k,v in config.items())+'#endif\n'
    (output/'baremetal_hw.h').write_text(header)
    (output/'hardware.tcl').write_text(f'set demo_axi_base 0x{base:08x}\n')
    (output/'hardware.json').write_text(json.dumps({**config, 'xsa': str(xsa.resolve()), 'xsa_sha256': hashlib.sha256(xsa.read_bytes()).hexdigest()},indent=2)+'\n')
    print('Extracted XSA: '+', '.join(f'{k}={v}' for k,v in config.items()))
    return config


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('xsa',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();prepare(a.xsa,a.output)

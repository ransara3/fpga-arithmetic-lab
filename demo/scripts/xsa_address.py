#!/usr/bin/env python3
"""Extract the peripheral address from the exported XSA; never assume an address."""
import argparse
from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET


def extract(path):
    addresses = set()
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.lower().endswith('.hwh'):
                continue
            for node in ET.fromstring(archive.read(name)).iter():
                if node.tag.rsplit('}', 1)[-1] != 'MEMRANGE':
                    continue
                attrs = {k.upper(): v for k, v in node.attrib.items()}
                instance = attrs.get('INSTANCE', '').strip('/').split('/')[-1]
                if instance == 'demo_axi_0' and 'BASEVALUE' in attrs:
                    addresses.add(int(attrs['BASEVALUE'], 0))
    if len(addresses) != 1:
        raise ValueError(f'Expected one demo_axi_0 MEMRANGE in XSA HWH, found {addresses}. Inspect exported platform memory map; no address was guessed.')
    return addresses.pop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('xsa', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    address = extract(args.xsa)
    args.output.write_text('/* Generated from '+args.xsa.name+'; regenerate after changing XSA. */\n'
                           '#ifndef DEMO_ADDRESS_H\n#define DEMO_ADDRESS_H\n'
                           f'#define DEMO_BASEADDR 0x{address:08x}u\n#endif\n')
    print(f'{args.output}: demo_axi_0 = 0x{address:08x}')

#!/usr/bin/env python3
"""Real Tk widget smoke test with test snapshots; no board/serial connection.
Run under a virtual display: DISPLAY=:97 demo/.venv/bin/python demo/tests/smoke_gui.py
Optional Pillow creates screenshots under demo/build/.
"""
from pathlib import Path
import importlib.util
import sys
import tkinter as tk
ROOT=Path(__file__).parents[1]
spec=importlib.util.spec_from_file_location('gui_smoke',ROOT/'gui.py')
gui=importlib.util.module_from_spec(spec);sys.modules[spec.name]=gui;spec.loader.exec_module(gui)
root=tk.Tk();app=gui.App(root);app.connected=True;app.hz=25000000
root.title('UI TEST — mock snapshots, no FPGA connected')
app.status.set('UI TEST FIXTURES — no FPGA connected')
try:
    def scalar(rev,status,source='SW',a=13,b=11,size=8):
        live=(13<<8)|(11<<12)|(15<<20)|3
        return gui.decode_state(f'STATE {rev} 1 {status} {source} MUL {size} {live} {a:032x} {b:032x} {143:064x} {143:064x} 8 4')
    app.show_state(scalar(1,1024),.02);root.update()
    assert [e.get() for e in app.tabs['MUL']['fields']]==['13','11']
    assert 'BTN3' in app.phase.get()
    app.show_state(scalar(2,5120,'GUI'),.02);root.update()
    assert str(app.tabs['MUL']['fields'][0]['state'])=='disabled'
    assert str(app.tabs['MUL']['upload']['state'])=='disabled'
    app.show_state(scalar(3,4102,'GUI'),.02);root.update()
    out=app.tabs['MUL']['output'].get('1.0','end')
    assert '143' in out and '8 cycles' in out and '0.320' in out
    assert str(app.tabs['MUL']['fields'][0]['state'])=='normal'
    app.tabs['MUL']['fields'][0].delete(0,'end');app.tabs['MUL']['fields'][0].insert(0,'23')
    app.show_state(scalar(3,4102,'GUI'),.025)
    assert app.tabs['MUL']['fields'][0].get()=='23'  # periodic polls preserve edits
    root.update()
    try:
        sys.path.insert(0,str(ROOT/'build/test_deps'))
        from PIL import ImageGrab
        ImageGrab.grab(bbox=(root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())).save(ROOT/'build/gui_scalar_preview.png')
    except ImportError:
        pass
    inputs=' '.join(f'{i:08x}' for i in range(1,99))
    values=' '.join(f'{i:08x}' for i in range(49))
    line=f'STATE 4 2 5120 GUI MAT 7 0 {0:032x} {0:032x} '+inputs+' 49 '+values
    app.show_state(gui.decode_state(line),.12);app.book.select(app.tabs['MAT']['tab']);root.update()
    fields=app.tabs['MAT']['fields']
    assert len(fields)==98 and fields[0].get()=='1' and fields[-1].get()=='98'
    assert str(fields[0]['state'])=='disabled'
    app.show_state(gui.decode_state(line.replace('STATE 4 2 5120','STATE 5 2 4128')),.12);root.update()
    assert '49 cycles' in app.tabs['MAT']['output'].get('1.0','end')
    if 'ImageGrab' in globals():
        ImageGrab.grab(bbox=(root.winfo_rootx(),root.winfo_rooty(),root.winfo_rootx()+root.winfo_width(),root.winfo_rooty()+root.winfo_height())).save(ROOT/'build/gui_matrix_preview.png')
    print('PASS real Tk smoke: live switch inputs, upload waiting locks, result rendering, edit preservation, 7x7 input/result layout (mock snapshots)')
finally:
    root.destroy()

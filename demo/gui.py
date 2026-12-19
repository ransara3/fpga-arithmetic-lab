#!/usr/bin/env python3
"""Live ZYBO client: upload inputs, press BTN3, view FPGA results.
Launch: demo/.venv/bin/python demo/gui.py
"""
from dataclasses import dataclass
from pathlib import Path
import queue
import random
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox
import serial

SERIAL_DEVICE_DIR = Path('/dev/serial/by-id')
BG = '#edf2f7'
INK = '#162b45'
MUTED = '#53677f'
ACCENT = '#126b68'


def detect_board_port():
    """Use the verified original ZYBO UART identity; never probe JTAG."""
    ports = set()
    for path in SERIAL_DEVICE_DIR.glob('usb-Digilent_*if01-port0'):
        try:
            ports.add(str(path.resolve(strict=True)))
        except FileNotFoundError:
            pass
    if not ports:
        raise ConnectionError('ZYBO not found. Connect and power the board, then try again.')
    if len(ports) != 1:
        raise ConnectionError('Multiple Digilent boards found. Connect only the demo ZYBO.')
    return ports.pop()


def operand(text, bits):
    text = text.strip()
    value = int(text, 16 if text.lower().startswith('0x') else 10)
    if not 0 <= value < 1 << bits:
        raise ValueError(f'Use an unsigned {bits}-bit value (0 to {2**bits-1}).')
    return value


def decode(line, command, n=0):
    """Decode legacy diagnostic responses, retained for offline test tools."""
    t = line.split()
    if t and t[0] == 'ERR':
        raise ValueError('Board: ' + ' '.join(t[1:]))
    if t[:2] != ['OK', command]:
        raise ValueError('Unexpected board response: ' + line)
    if command == 'MUL' and len(t) == 6:
        return [int(x, 16) for x in t[2:4]], [int(x) for x in t[4:6]], []
    if command == 'DIV' and len(t) == 10:
        return [int(x, 16) for x in t[2:6]], [int(x) for x in t[6:8]], [int(x) for x in t[8:10]]
    if command == 'MAT' and len(t) == 4+n*n and int(t[2]) == n:
        return [int(x, 16) for x in t[4:]], [int(t[3])], []
    raise ValueError('Malformed board response')


@dataclass(frozen=True)
class BoardState:
    revision: int
    run_id: int
    status: int
    source: str
    operation: str
    size: int
    live: int
    a: int
    b: int
    values: tuple
    cycles: tuple
    zeros: tuple
    matrix_a: tuple = ()
    matrix_b: tuple = ()

    @property
    def active(self):
        return bool(self.status & 1)

    @property
    def armed(self):
        return bool(self.status & (1 << 10))

    @property
    def complete(self):
        mask = {'MUL': 6, 'DIV': 0x18, 'MAT': 0x20}[self.operation]
        return not self.active and not self.armed and self.status & mask == mask


def decode_state(line):
    t = line.split()
    if len(t) < 10 or t[0] != 'STATE':
        raise ValueError('Unexpected board snapshot: '+line)
    revision, run_id, status = (int(x) for x in t[1:4])
    source, op = t[4:6]
    size, live = int(t[6]), int(t[7])
    if source not in ('SW', 'GUI') or op not in ('MUL', 'DIV', 'MAT'):
        raise ValueError('Invalid board source/operation')
    if size not in ((3, 5, 7) if op == 'MAT' else (8, 16, 32, 64, 128)):
        raise ValueError('Invalid board size')
    a, b = int(t[8], 16), int(t[9], 16)
    if not (0 <= a < 1 << 128 and 0 <= b < 1 << 128):
        raise ValueError('Invalid operand width in board snapshot')
    matrix_a, matrix_b = (), ()
    if op == 'MUL' and len(t) == 14:
        values, cycles, zeros = tuple(int(x, 16) for x in t[10:12]), tuple(map(int, t[12:14])), ()
    elif op == 'DIV' and len(t) == 18:
        values, cycles, zeros = tuple(int(x, 16) for x in t[10:14]), tuple(map(int, t[14:16])), tuple(map(int, t[16:18]))
    elif op == 'MAT' and len(t) == 11+3*size*size:
        count = size*size
        matrix_a = tuple(int(x, 16) for x in t[10:10+count])
        matrix_b = tuple(int(x, 16) for x in t[10+count:10+2*count])
        values, cycles, zeros = tuple(int(x, 16) for x in t[11+2*count:]), (int(t[10+2*count]),), ()
        if any(x < 0 or x > 255 for x in matrix_a+matrix_b):
            raise ValueError('Invalid matrix input readback')
    else:
        raise ValueError('Incomplete or malformed board snapshot')
    limit = 1 << (256 if op == 'MUL' else 19 if op == 'MAT' else 128)
    if any(x < 0 or x >= limit for x in values) or any(x < 0 or x > 0xffffffff for x in cycles):
        raise ValueError('Invalid result/cycle width')
    if any(x not in (0, 1) for x in zeros):
        raise ValueError('Invalid divide-by-zero flag')
    if any(x < 0 or x > 0xffffffff for x in (revision, run_id, status, live)):
        raise ValueError('Invalid board counters/status')
    return BoardState(revision, run_id, status, source, op, size, live, a, b, values, cycles, zeros, matrix_a, matrix_b)


def exchange(link, request):
    start = time.perf_counter()
    link.write((request+'\n').encode('ascii'))
    link.flush()
    raw = link.read_until(b'\n', 2048)
    if not raw.endswith(b'\n'):
        raise TimeoutError('No board reply. Check that load_no_vitis.tcl started the firmware; both ARM cores must not be halted for GUI use.')
    return raw.decode('ascii').strip(), time.perf_counter()-start


def connection_worker(events, commands, stop, generation):
    """The only serial owner. Commands and automatic snapshots never overlap."""
    link = None
    def emit(kind, data):
        events.put((generation, kind, data))
    try:
        link = serial.Serial(detect_board_port(), 115200, bytesize=8, parity='N', stopbits=1,
                             timeout=3, write_timeout=2, exclusive=True)
        link.write(b'\n'); link.flush(); time.sleep(.15); link.reset_input_buffer()
        line, _ = exchange(link, 'PING')
        t = line.split()
        if len(t) != 3 or t[:2] != ['PONG', '2'] or int(t[2]) <= 0:
            raise ValueError('New bitstream and firmware required for button-controlled operation: '+line)
        emit('connected', int(t[2]))
        while not stop.is_set():
            try:
                request, context = commands.get(timeout=.12)
            except queue.Empty:
                request, context = 'STATE', None
            line, rtt = exchange(link, request)
            if request == 'STATE':
                if line == 'ERR snapshot_busy':
                    continue
                if line.startswith('ERR '):
                    raise ValueError('Board: '+line[4:])
                emit('state', (decode_state(line), rtt))
            elif request.startswith('UPLOAD '):
                t = line.split()
                if len(t) != 3 or t[:2] != ['OK', 'UPLOAD']:
                    emit('request_error', line)
                else:
                    int(t[2])
                    emit('uploaded', context)
            elif request == 'CANCEL':
                if line != 'OK CANCEL':
                    emit('request_error', line)
                else:
                    emit('cancelled', None)
    except Exception as exc:
        if not stop.is_set():
            emit('error', str(exc))
    finally:
        if link is not None:
            link.close()
        emit('closed', None)


class App:
    def __init__(self, root):
        self.root = root
        self.events = queue.Queue()
        self.commands = queue.Queue()
        self.stop = threading.Event()
        self.generation = 0
        self.worker = None
        self.reconnect_after = None
        self.connected = False
        self.connecting = False
        self.upload_pending = False
        self.board = None
        self.seen_revision = None
        self.hz = 0
        self.last_completed = None
        root.title('DSD | FPGA Arithmetic Lab')
        root.geometry('1100x880'); root.minsize(900, 700)
        root.configure(bg=BG)
        style = ttk.Style(root); style.theme_use('clam')
        style.configure('.', font=('DejaVu Sans', 10))
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=INK)
        style.configure('Muted.TLabel', foreground=MUTED)
        style.configure('TLabelframe', background=BG)
        style.configure('TLabelframe.Label', background=BG, foreground=INK, font=('DejaVu Sans', 10, 'bold'))
        style.configure('TButton', padding=(12, 8))
        style.configure('Accent.TButton', background=ACCENT, foreground='white', padding=(16, 9))
        style.map('Accent.TButton', background=[('active', '#09514f'), ('disabled', '#a1b4be')])
        style.configure('TNotebook', background=BG, borderwidth=0)
        style.configure('TNotebook.Tab', padding=(22, 10))
        header = tk.Frame(root, bg=INK, padx=22, pady=16); header.pack(fill='x')
        tk.Label(header, text='FPGA Arithmetic Lab', bg=INK, fg='white', font=('DejaVu Sans', 21, 'bold')).pack(side='left')
        self.connect_btn = ttk.Button(header, text='Connect board', command=self.connect, style='Accent.TButton')
        self.connect_btn.pack(side='right')
        self.status = tk.StringVar(value='Connect the ZYBO to see live board inputs and results.')
        ttk.Label(root, textvariable=self.status, style='Muted.TLabel', padding=(20, 10)).pack(fill='x')
        guide = ttk.Frame(root, padding=(20, 0, 20, 10)); guide.pack(fill='x')
        ttk.Label(guide, text='1  Enter inputs     →     2  Upload to FPGA     →     3  Press BTN3 on the board',
                  font=('DejaVu Sans', 11, 'bold')).pack(anchor='w')
        self.phase = tk.StringVar(value='Ready to connect')
        ttk.Label(guide, textvariable=self.phase, style='Muted.TLabel').pack(anchor='w', pady=(5, 0))
        hardware = ttk.LabelFrame(root, text='Live board controls', padding=10); hardware.pack(fill='x', padx=20, pady=(0, 10))
        bits = ttk.Frame(hardware); bits.pack(fill='x', pady=(0, 6))
        self.indicators = {'sw': [], 'led': []}
        for key, label in [('sw', 'Switches'), ('led', 'LED output')]:
            ttk.Label(bits, text=label).pack(side='left', padx=(0 if key == 'sw' else 24, 8))
            for bit in range(3, -1, -1):
                canvas = tk.Canvas(bits, width=28, height=22, bg=BG, highlightthickness=0)
                lamp = canvas.create_oval(5, 2, 21, 18, fill='#c4cfd8', outline='')
                canvas.pack(side='left'); self.indicators[key].append((bit, canvas, lamp))
        self.live_text = tk.StringVar(value='Manual A 0    Manual B 0    Selected operation ×')
        ttk.Label(hardware, textvariable=self.live_text, font=('DejaVu Sans Mono', 11)).pack(anchor='w')
        ttk.Label(hardware, text='BTN0: capture A   ·   BTN1: capture B   ·   BTN2: select manual × / ÷   ·   BTN3: RUN',
                  style='Muted.TLabel').pack(anchor='w', pady=(5, 0))
        self.book = ttk.Notebook(root); self.book.pack(fill='both', expand=True, padx=20)
        self.tabs = {}
        for title, cmd in [('Multiply', 'MUL'), ('Divide', 'DIV'), ('Matrix multiply', 'MAT')]:
            tab = ttk.Frame(self.book, padding=14); self.book.add(tab, text=title)
            s = {'cmd': cmd, 'tab': tab, 'fields': []}; self.tabs[cmd] = s
            line = ttk.Frame(tab); line.pack(fill='x')
            ttk.Label(line, text='Matrix size' if cmd == 'MAT' else 'Unsigned width').pack(side='left', padx=(0, 10))
            size = ttk.Combobox(line, state='readonly', values=(3, 5, 7) if cmd == 'MAT' else (8, 16, 32, 64, 128), width=8)
            size.current(0); size.pack(side='left'); s['size'] = size
            ttk.Label(line, text='8-bit elements · values 0–255' if cmd == 'MAT' else 'Decimal or hexadecimal with 0x', style='Muted.TLabel').pack(side='left', padx=12)
            container = ttk.Frame(tab); container.pack(fill='x', pady=12); s['container'] = container
            size.bind('<<ComboboxSelected>>', lambda e, state=s: self.make_fields(state))
            self.make_fields(s)
            actions = ttk.Frame(tab); actions.pack(fill='x', pady=(0, 12))
            for label, function in [('Load example', self.example), ('Random inputs', self.randomize)]:
                button = ttk.Button(actions, text=label, command=lambda f=function, state=s: f(state))
                button.pack(side='left', padx=(0, 8)); s.setdefault('helpers', []).append(button)
            s['upload'] = ttk.Button(actions, text='Upload to FPGA', style='Accent.TButton', command=lambda state=s: self.upload(state))
            s['upload'].pack(side='right')
            s['source'] = tk.StringVar(value='No FPGA result yet')
            ttk.Label(tab, textvariable=s['source'], font=('DejaVu Sans', 10, 'bold')).pack(anchor='w', pady=(0, 6))
            result_frame = ttk.LabelFrame(tab, text='Latest FPGA result', padding=10); result_frame.pack(fill='both', expand=True)
            output = tk.Text(result_frame, height=11, wrap='word', state='disabled', bg='white', fg=INK,
                             relief='flat', font=('DejaVu Sans Mono', 11), padx=12, pady=10)
            scroll = ttk.Scrollbar(result_frame, orient='vertical', command=output.yview)
            output.configure(yscrollcommand=scroll.set)
            scroll.pack(side='right', fill='y'); output.pack(fill='both', expand=True); s['output'] = output
            self.example(s)
        footer = ttk.Frame(root, padding=(20, 10)); footer.pack(side='bottom', fill='x', before=self.book)
        self.cancel_btn = ttk.Button(footer, text='Cancel waiting job', command=self.cancel)
        self.cancel_btn.pack(side='left')
        ttk.Label(footer, text='Switch operands: 0–15. Upload larger values and matrices.',
                  style='Muted.TLabel').pack(side='right')
        self.set_upload_enabled(False)
        root.protocol('WM_DELETE_WINDOW', self.close)
        root.after(40, self.poll)

    def set_upload_enabled(self, enabled):
        for s in self.tabs.values():
            s['upload'].configure(state='normal' if enabled else 'disabled')
        self.cancel_btn.configure(state='normal' if self.connected and not self.upload_pending and self.board is not None and self.board.armed and not self.board.active else 'disabled')

    def unlock_forms(self):
        for form in self.tabs.values():
            form['size'].configure(state='readonly')
            for widget in form['fields']+form['helpers']:
                widget.configure(state='normal')

    def make_fields(self, s):
        for child in s['container'].winfo_children(): child.destroy()
        s['fields'] = []
        n = int(s['size'].get())
        if s['cmd'] == 'MAT':
            for m in range(2):
                frame = ttk.LabelFrame(s['container'], text='Matrix A' if m == 0 else 'Matrix B', padding=8)
                frame.pack(side='left', padx=(0, 14), expand=True)
                for r in range(n):
                    for c in range(n):
                        entry = ttk.Entry(frame, width=5, justify='center')
                        entry.grid(row=r, column=c, padx=2, pady=2); entry.insert(0, '0'); s['fields'].append(entry)
        else:
            for column, label in enumerate(('Operand A', 'Operand B') if s['cmd'] == 'MUL' else ('Dividend', 'Divisor')):
                frame = ttk.LabelFrame(s['container'], text=label, padding=10)
                frame.pack(side='left', fill='x', expand=True, padx=(0, 10 if column == 0 else 0))
                entry = ttk.Entry(frame, width=42, font=('DejaVu Sans Mono', 12))
                entry.pack(fill='x'); entry.insert(0, '0'); s['fields'].append(entry)

    def fill(self, s, values):
        for entry, value in zip(s['fields'], values):
            entry.delete(0, 'end'); entry.insert(0, str(value))

    def example(self, s):
        n = int(s['size'].get())
        self.fill(s, list(range(1, n*n+1))+list(range(n*n, 0, -1)) if s['cmd'] == 'MAT' else [13, 11 if s['cmd'] == 'MUL' else 3])

    def randomize(self, s):
        limit = 256 if s['cmd'] == 'MAT' else 1 << int(s['size'].get())
        self.fill(s, [random.randrange(limit) for _ in s['fields']])

    def connect(self):
        if self.connected or self.connecting:
            self.stop.set(); self.generation += 1; self.connected = False; self.connecting = False
            self.connect_btn.configure(text='Connect board'); self.status.set('Disconnected')
            self.set_upload_enabled(False); self.unlock_forms(); return
        if self.worker is not None and self.worker.is_alive():
            self.status.set('Closing previous serial connection…')
            if self.reconnect_after is None:
                def retry():
                    self.reconnect_after = None
                    self.connect()
                self.reconnect_after = self.root.after(100, retry)
            return
        self.generation += 1; self.connecting = True
        self.commands = queue.Queue(); self.stop = threading.Event()
        self.board = None; self.seen_revision = None; self.last_completed = None; self.upload_pending = False
        self.connect_btn.configure(text='Cancel connection'); self.status.set('Finding ZYBO and checking firmware…')
        self.worker = threading.Thread(target=connection_worker, args=(self.events, self.commands, self.stop, self.generation), daemon=True)
        self.worker.start()

    def upload(self, s):
        if not self.connected or self.upload_pending: return
        try:
            n = int(s['size'].get())
            values = [operand(e.get(), 8 if s['cmd'] == 'MAT' else n) for e in s['fields']]
        except ValueError as exc:
            messagebox.showerror('Check inputs', str(exc)); return
        context = (s['cmd'], n, tuple(values))
        request = f'UPLOAD {s["cmd"]} {n} '+' '.join(format(v, 'x') for v in values)
        self.upload_pending = True; self.set_upload_enabled(False)
        self.phase.set('Uploading operands to FPGA memory…')
        self.commands.put((request, context))

    def cancel(self):
        if not self.connected or self.upload_pending: return
        self.upload_pending = True; self.set_upload_enabled(False)
        self.commands.put(('CANCEL', None))

    def write_output(self, s, text):
        out = s['output']; out.configure(state='normal'); out.delete('1.0', 'end'); out.insert('end', text); out.configure(state='disabled')

    def show_state(self, board, rtt):
        previous = self.board
        self.board = board
        if previous and previous.armed and previous.source == 'GUI' and board.source == 'SW':
            replaced = self.tabs[previous.operation]
            replaced['source'].set('Upload replaced by physical switch inputs')
            self.write_output(replaced, 'The previous upload was replaced by board controls. No result was calculated for that upload.')
        sw, leds = board.live & 15, (board.live >> 20) & 15
        manual_a, manual_b = (board.live >> 8) & 15, (board.live >> 12) & 15
        operation = '÷' if board.live & (1 << 16) else '×'
        self.live_text.set(f'SW3..0 {sw:04b}    LD3..0 {leds:04b}    Captured A {manual_a}    B {manual_b}    Manual {operation}')
        for key, value in [('sw', sw), ('led', leds)]:
            for bit, canvas, lamp in self.indicators[key]:
                canvas.itemconfigure(lamp, fill='#17a680' if value & (1 << bit) else '#c4cfd8')
        source = 'board switches' if board.source == 'SW' else 'GUI upload'
        if board.active: phase = f'Calculating on FPGA · {source}'
        elif board.armed: phase = f'Inputs ready from {source} — press BTN3 on the board to calculate'
        elif board.complete: phase = f'Calculation complete · {source} · press BTN3 after preparing the next job'
        else: phase = 'No job armed. Capture operands on the board or upload from a tab.'
        if not self.upload_pending: self.phase.set(phase)
        self.set_upload_enabled(self.connected and not self.upload_pending and not board.active and not (board.armed and board.source == 'GUI'))
        for cmd, form in self.tabs.items():
            locked = cmd == board.operation and board.source == 'GUI' and (board.armed or board.active)
            form['size'].configure(state='disabled' if locked else 'readonly')
            for widget in form['fields']+form['helpers']:
                widget.configure(state='disabled' if locked else 'normal')
        if self.seen_revision == board.revision:
            return
        self.seen_revision = board.revision
        s = self.tabs[board.operation]
        # Reflect atomically captured hardware inputs on state changes only.
        # A later poll/page switch must not erase edits to the next GUI job.
        if int(s['size'].get()) != board.size:
            s['size'].set(str(board.size)); self.make_fields(s)
        for entry in s['fields']: entry.configure(state='normal')
        self.fill(s, board.matrix_a+board.matrix_b if board.operation == 'MAT' else [board.a, board.b])
        if board.source == 'GUI' and (board.armed or board.active):
            for entry in s['fields']: entry.configure(state='disabled')
        if board.source == 'SW': self.book.select(s['tab'])
        s['source'].set(f'{"Switch inputs" if board.source == "SW" else "Uploaded inputs"} · '+
                        ('waiting for BTN3' if board.armed else 'FPGA computing' if board.active else 'result captured' if board.complete else 'not armed'))
        if not board.complete:
            self.write_output(s, 'Inputs uploaded / captured.\nPress BTN3 on the FPGA board to start.' if board.armed else
                              'FPGA calculation in progress…' if board.active else 'No new result. Upload inputs or capture them using BTN0 / BTN1.')
            return
        v = board.values
        if board.operation == 'MUL':
            text = f'FPGA run {board.run_id} ({board.size}-bit): {board.a} × {board.b}\n\nShift-add product\n{v[0]}\n\nRadix-4 product\n{v[1]}\n'
            if board.size >= 64: text += f'\nHex (shift-add): 0x{v[0]:064x}\nHex (radix-4):   0x{v[1]:064x}\n'
            names = ('Shift-add', 'Radix-4')
        elif board.operation == 'DIV':
            text = (f'FPGA run {board.run_id} ({board.size}-bit): {board.a} ÷ {board.b}\n\n'
                    f'Restoring: quotient {v[0]}   remainder {v[1]}\n'
                    f'Two-step:  quotient {v[2]}   remainder {v[3]}\n'
                    f'Divide by zero: {"YES" if any(board.zeros) else "No"}\n')
            names = ('Restoring', 'Two-step')
        else:
            n = board.size
            text = f'FPGA run {board.run_id}: {n} × {n}\n\n' + '\n'.join(' '.join(f'{x:7d}' for x in v[r*n:(r+1)*n]) for r in range(n))+'\n'
            names = ('Matrix',)
        text += '\nFPGA compute time\n'
        for name, cycles in zip(names, board.cycles):
            text += f'{name}: {cycles} cycles · {cycles/self.hz*1e6:.3f} µs\n'
        if board.operation != 'MAT':
            equal = v[0] == v[1] if board.operation == 'MUL' else v[:2] == v[2:4] and board.zeros[0] == board.zeros[1]
            text += '\nImplementations agree: '+('YES' if equal else 'NO')+'\n'
        text += f'\nUSB status-read round-trip: {rtt*1000:.2f} ms (communication only)'
        self.write_output(s, text)
        self.last_completed = board.run_id

    def poll(self):
        try:
            while True:
                generation, kind, data = self.events.get_nowait()
                if generation != self.generation: continue
                if kind == 'connected':
                    self.connected = True; self.connecting = False; self.hz = data
                    self.connect_btn.configure(text='Disconnect'); self.status.set(f'Connected · PONG · FPGA clock {data/1e6:g} MHz · automatic board updates')
                    self.set_upload_enabled(True)
                elif kind == 'state': self.show_state(*data)
                elif kind == 'uploaded':
                    self.upload_pending = False; cmd, n, values = data
                    s = self.tabs[cmd]; self.book.select(s['tab'])
                    s['source'].set('Upload accepted · waiting for BTN3')
                    self.write_output(s, 'Upload complete.\nPress BTN3 on the FPGA board to calculate.')
                    self.phase.set('Upload complete — press BTN3 on the FPGA board')
                    self.set_upload_enabled(False)
                elif kind == 'cancelled':
                    self.upload_pending = False; self.phase.set('Waiting job cancelled'); self.set_upload_enabled(True)
                elif kind == 'request_error':
                    self.upload_pending = False; self.set_upload_enabled(True)
                    messagebox.showerror('Board did not accept request', str(data))
                elif kind == 'error':
                    self.connected = False; self.connecting = False; self.upload_pending = False
                    self.connect_btn.configure(text='Connect board'); self.status.set('Disconnected · '+data)
                    self.phase.set('No new FPGA result. Reconnect after checking the board.'); self.set_upload_enabled(False); self.unlock_forms()
                    messagebox.showerror('FPGA connection', data)
                elif kind == 'closed':
                    self.connected = False; self.connecting = False; self.set_upload_enabled(False)
        except queue.Empty:
            pass
        self.root.after(40, self.poll)

    def close(self):
        self.stop.set(); self.root.destroy()


if __name__ == '__main__':
    root = tk.Tk(); App(root); root.mainloop()

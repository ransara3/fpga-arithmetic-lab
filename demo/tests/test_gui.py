"""Headless client tests; UI modules are stubbed because Tk isn't installed here."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
import tempfile
from unittest.mock import patch

# No Tk window, UART, or synthetic FPGA calculation is used by these tests.
for name in ['tkinter', 'tkinter.ttk', 'tkinter.messagebox']:
    sys.modules[name] = types.ModuleType(name)
spec = importlib.util.spec_from_file_location('gui', Path(__file__).parents[1] / 'gui.py')
gui = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = gui
spec.loader.exec_module(gui)

class ClientTests(unittest.TestCase):
    def test_board_detection_uses_uart_identity_after_port_renumbering(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            uart = directory / 'ttyUSB9'; uart.touch()
            jtag = directory / 'ttyUSB8'; jtag.touch()
            (directory / 'usb-Digilent_Digilent_Adept_USB_Device_210279545306-if00-port0').symlink_to(jtag)
            (directory / 'usb-Digilent_Digilent_Adept_USB_Device_210279545306-if01-port0').symlink_to(uart)
            (directory / 'usb-Unrelated_Serial-if01-port0').symlink_to(jtag)
            (directory / 'usb-Digilent_stale-if01-port0').symlink_to(directory / 'missing')
            with patch.object(gui, 'SERIAL_DEVICE_DIR', directory):
                self.assertEqual(gui.detect_board_port(), str(uart))
                (directory / 'usb-Digilent_second-if01-port0').symlink_to(jtag)
                with self.assertRaisesRegex(ConnectionError, 'Multiple'):
                    gui.detect_board_port()

    def test_missing_board_does_not_select_jtag(self):
        with tempfile.TemporaryDirectory() as d:
            directory = Path(d)
            jtag = directory / 'ttyUSB0'; jtag.touch()
            (directory / 'usb-Digilent_device-if00-port0').symlink_to(jtag)
            with patch.object(gui, 'SERIAL_DEVICE_DIR', directory):
                with self.assertRaisesRegex(ConnectionError, 'ZYBO not found'):
                    gui.detect_board_port()

    def test_unsigned_inputs(self):
        self.assertEqual(gui.operand('0x80000000000000000000000000000001',128), 2**127+1)
        self.assertEqual(gui.operand('13',8),13)
        for text in ['-1','256','0x100','garbage','']:
            with self.assertRaises(ValueError): gui.operand(text,8)

    def test_full_width_responses(self):
        h = 'f123456789abcdef' * 4
        values, cycles, _ = gui.decode('OK MUL '+h+' '+h+' 128 64', 'MUL')
        self.assertEqual(values, [int(h,16)]*2)
        self.assertEqual(cycles,[128,64])
        v,c,z = gui.decode('OK DIV 4 1 4 1 8 4 0 0','DIV')
        self.assertEqual((v,c,z),([4,1,4,1],[8,4],[0,0]))
        v,c,z = gui.decode('OK MAT 3 9 1 2 3 4 5 6 7 8 9','MAT',3)
        self.assertEqual(v,list(range(1,10)));self.assertEqual(c,[9])

    def test_bad_responses(self):
        for line in ['ERR fpga_timeout', 'OK DIV 4', 'PONG 1 25000000', 'OK MAT 5 25 1']:
            with self.assertRaises(ValueError): gui.decode(line,'MUL')

    def test_timeout_and_request(self):
        class Link:
            def write(self,b): self.request=b
            def flush(self): pass
            def read_until(self,*args): return b'OK MUL 8f 8f 8 4\n'
        app = gui.App.__new__(gui.App); app.link=Link()
        line,rtt=gui.exchange(app.link, 'MUL 8 d b')
        self.assertEqual(app.link.request,b'MUL 8 d b\n');self.assertGreaterEqual(rtt,0)
        app.link.read_until=lambda *args:b'partial'
        with self.assertRaises(TimeoutError):gui.exchange(app.link, 'PING')

class SnapshotTests(unittest.TestCase):
    def test_switch_capture_wait_and_complete(self):
        header = f'STATE 3 1 1024 SW DIV 8 0 {13:032x} {3:032x}'
        tail = f' {4:032x} {1:032x} {4:032x} {1:032x} 8 4 0 0'
        state = gui.decode_state(header+tail)
        self.assertTrue(state.armed);self.assertFalse(state.complete)
        self.assertEqual((state.a,state.b),(13,3))
        state = gui.decode_state((header+tail).replace(' 1024 SW ', ' 24 SW '))
        self.assertTrue(state.complete);self.assertEqual(state.values,(4,1,4,1))

    def test_full_width_upload_readback_and_matrix_inputs(self):
        value = (1<<255)+123
        line = f'STATE 9 2 4102 GUI MUL 128 0 {1<<127:032x} {3:032x} {value:064x} {value:064x} 128 64'
        s=gui.decode_state(line)
        self.assertTrue(s.complete);self.assertEqual(s.a,1<<127);self.assertEqual(s.values,(value,value))
        inputs=' '.join(f'{i:08x}' for i in range(1,19))
        outputs=' '.join(f'{i:08x}' for i in range(9))
        s=gui.decode_state(f'STATE 4 1 4128 GUI MAT 3 0 {0:032x} {0:032x} '+inputs+' 9 '+outputs)
        self.assertTrue(s.complete);self.assertEqual(s.matrix_a,tuple(range(1,10)))
        self.assertEqual(s.matrix_b,tuple(range(10,19)));self.assertEqual(s.values,tuple(range(9)))

    def test_bad_snapshots(self):
        for line in ['STATE 1','ERR snapshot_busy','STATE 0 0 0 SW MUL 9 0 0 0 0 0 8 4']:
            with self.assertRaises(ValueError):gui.decode_state(line)

class WorkerTests(unittest.TestCase):
    def test_upload_then_poll_uses_single_serial_owner(self):
        import threading
        stop=threading.Event(); received=[]
        class Events:
            def put(self,event):
                received.append(event)
                if event[1]=='state':stop.set()
        class Commands:
            def __init__(self):self.first=True
            def get(self,timeout):
                if self.first:
                    self.first=False
                    return ('UPLOAD MUL 8 d b',('MUL',8,(13,11)))
                raise gui.queue.Empty()
        class Link:
            def __init__(self):self.writes=[];self.closed=False
            def write(self,data):self.writes.append(data)
            def flush(self):pass
            def reset_input_buffer(self):pass
            def close(self):self.closed=True
            def read_until(self,*args):
                if self.writes[-1]==b'PING\n':return b'PONG 2 25000000\n'
                if self.writes[-1].startswith(b'UPLOAD'):return b'OK UPLOAD 17\n'
                return b'STATE 17 0 5120 GUI MUL 8 0 0000000000000000000000000000000d 0000000000000000000000000000000b 0 0 0 0\n'
        link=Link()
        with patch.object(gui,'detect_board_port',return_value='/dev/ttyUSB9'), \
             patch.object(gui.serial,'Serial',return_value=link),patch.object(gui.time,'sleep'):
            gui.connection_worker(Events(),Commands(),stop,7)
        self.assertEqual(link.writes,[b'\n',b'PING\n',b'UPLOAD MUL 8 d b\n',b'STATE\n'])
        self.assertEqual([e[1] for e in received],['connected','uploaded','state','closed'])
        self.assertTrue(link.closed)
        self.assertTrue(received[2][2][0].armed)

if __name__ == '__main__': unittest.main()

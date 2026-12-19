import importlib.util
from pathlib import Path
import tempfile
import unittest
import zipfile
spec = importlib.util.spec_from_file_location('xsa', Path(__file__).parents[1]/'scripts/xsa_address.py')
xsa = importlib.util.module_from_spec(spec);spec.loader.exec_module(xsa)
class AddressTests(unittest.TestCase):
    def test_exported_address_and_missing(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.xsa'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('system.hwh','<SYSTEM><MEMRANGE INSTANCE="demo_axi_0" BASEVALUE="0x43c00000"/></SYSTEM>')
            self.assertEqual(xsa.extract(p),0x43c00000)
            with zipfile.ZipFile(p,'w') as z:z.writestr('system.hwh','<SYSTEM/>')
            with self.assertRaises(ValueError):xsa.extract(p)
if __name__=='__main__':unittest.main()

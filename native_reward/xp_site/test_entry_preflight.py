"""Small executable authentication checks, not a gameplay fixture."""
import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
from entry_preflight import validate_receipt


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'test.exe'
        b=bytearray(0x1000);b[:2]=b'MZ';struct.pack_into('<I',b,0x3c,0x80)
        b[0x80:0x84]=b'PE\0\0';struct.pack_into('<HH',b,0x84,0x8664,1)
        struct.pack_into('<H',b,0x94,240);opt=0x98
        struct.pack_into('<H',b,opt,0x20b);struct.pack_into('<I',b,opt+108,16)
        struct.pack_into('<II',b,opt+136,0x1300,12)
        sec=opt+240;struct.pack_into('<IIII',b,sec+8,0x800,0x1000,0x800,0x200)
        struct.pack_into('<I',b,sec+36,0x60000020)
        self.body=b'\x90'*32;self.meta=b'\x01\x00\x00\x00'
        b[0x200:0x220]=self.body;b[0x400:0x404]=self.meta
        struct.pack_into('<III',b,0x500,0x1000,0x1020,0x1200)
        self.path.write_bytes(b)
        self.receipt={'sha256':hashlib.sha256(b).hexdigest(),'function_begin_rva':0x1000,'function_end_rva':0x1020,
                      'site_rva':0x1010,'unwind_rva':0x1200,'body_hex':self.body.hex(),'unwind_header_and_slots_hex':self.meta.hex()}
    def test_complete_receipt(self):
        self.assertEqual(validate_receipt(self.path,self.receipt),(0x1000,0x1020,self.body,0x1200,self.meta))
    def test_wrong_hash(self):
        self.receipt['sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'hash differs'):validate_receipt(self.path,self.receipt)
    def test_wrong_body_and_unwind(self):
        self.receipt['body_hex']='cc'*32
        with self.assertRaisesRegex(ValueError,'body differs'):validate_receipt(self.path,self.receipt)
        self.receipt['body_hex']=self.body.hex();self.receipt['unwind_header_and_slots_hex']='01010000'
        with self.assertRaisesRegex(ValueError,'unwind bytes differ'):validate_receipt(self.path,self.receipt)
    def test_wrong_runtime_function(self):
        self.receipt['function_end_rva']+=1;self.receipt['body_hex']+='00'
        with self.assertRaisesRegex(ValueError,'runtime function differs'):validate_receipt(self.path,self.receipt)

if __name__=='__main__':unittest.main()

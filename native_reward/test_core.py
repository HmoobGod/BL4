"""Off-game compiled-library ABI checks; never loads the game or a hook."""
import ctypes as C
import pathlib
import random
import subprocess
import tempfile

U32, U64 = C.c_uint32, C.c_uint64
class Config(C.Structure):
    _fields_ = [('abi', U32), ('flags', U32), ('epoch', U64), ('owner', U64), ('thread', U64), ('scale', U32 * 6)]
class Event(C.Structure):
    _fields_ = [('abi', U32), ('lane', U32), ('epoch', U64), ('owner', U64), ('thread', U64), ('original', U64), ('native_cap', U64), ('source', U32), ('flags', U32)]

def run():
    checks = 0
    def check(actual, expected):
        nonlocal checks
        assert actual == expected, (actual, expected)
        checks += 1
    with tempfile.TemporaryDirectory() as tmp:
        path = pathlib.Path(tmp) / 'reward_core.so'
        subprocess.run(['g++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-shared', '-fPIC', '-O2', str(pathlib.Path(__file__).with_name('reward_core.cpp')), '-o', str(path)], check=True)
        lib = C.CDLL(str(path))
        lib.bl4_reward_abi.restype = U32
        fn = lib.bl4_reward_calculate
        fn.argtypes = [C.POINTER(Config), C.POINTER(Event)]
        fn.restype = U64
        check(lib.bl4_reward_abi(), 1)
        check(C.sizeof(Config), 56)
        check(C.sizeof(Event), 56)
        c = Config(1, 63, 9, 11, 13, (20, 30, 40, 50, 20, 30))
        e = Event(1, 0, 9, 11, 13, 100, 1000000, 1, 63)
        def calc(): return fn(C.byref(c), C.byref(e))
        for lane, expected in enumerate((200, 300, 400, 500, 200, 300)):
            e.lane = lane
            e.source = 1 if lane < 4 else lane - 2
            check(calc(), expected)
        e.lane, e.source = 0, 1
        for obj, field, bad in [(c,'abi',2),(e,'abi',2),(c,'flags',0),(e,'flags',31),(e,'owner',12),(e,'epoch',10),(e,'thread',14),(e,'source',2),(e,'lane',6),(e,'native_cap',99)]:
            old = getattr(obj, field)
            setattr(obj, field, bad)
            check(calc(), 100)
            setattr(obj, field, old)
        for factor in (0, 9, 10, 101):
            c.scale[0] = factor
            check(calc(), 100)
        c.scale[0] = 20
        check(fn(None, C.byref(e)), 100)
        check(fn(C.byref(c), None), 0)
        rng = random.Random(6301)
        for lane in range(6):
            e.lane = lane
            e.source = 1 if lane < 4 else lane - 2
            for _ in range(100):
                cap = 1000000 if lane == 5 else rng.randint(1, 100000000)
                v = rng.randint(0, cap)
                factor = rng.randint(10, 100 if lane < 4 else 50)
                e.native_cap, e.original, c.scale[lane] = cap, v, factor
                scaled = (v * factor + 5) // 10
                expected = scaled if scaled <= cap else cap if lane >= 4 else v
                check(calc(), expected)
    print(f'{checks} compiled native ABI checks PASS')

if __name__ == '__main__':
    run()

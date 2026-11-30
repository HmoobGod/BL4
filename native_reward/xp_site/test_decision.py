"""Off-game native decision checks for the actual XP candidate contract."""
import ctypes as C
from pathlib import Path
import subprocess
import tempfile
import threading

here=Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as tmp:
    so=Path(tmp)/'xp.so'
    subprocess.run(['c++','-std=c++17','-O2','-shared','-fPIC','-Wall','-Wextra','-Werror',str(here/'decision.cpp'),str(here.parent/'reward_core.cpp'),'-o',str(so)],check=True)
    lib=C.CDLL(str(so)); U=C.c_uint64; D=C.c_uint32
    lib.bl4_xp_configure.argtypes=[C.c_void_p];lib.bl4_xp_configure.restype=D
    lib.bl4_xp_arm.argtypes=[U,U,U,U,D,D];lib.bl4_xp_arm.restype=D
    lib.bl4_xp_disarm.argtypes=[];lib.bl4_xp_disarm.restype=None
    lib.bl4_xp_decide.argtypes=[U,U,U,U];lib.bl4_xp_decide.restype=U
    configure,arm,decide,disarm=lib.bl4_xp_configure,lib.bl4_xp_arm,lib.bl4_xp_decide,lib.bl4_xp_disarm
    slot=(U*2)(0,1000);other=(U*2)(0,1000);a=C.addressof(slot);b=C.addressof(other)
    checks=0
    def check(actual,expected):
        global checks
        assert actual==expected,(actual,expected,checks)
        checks+=1
    check(configure(None),0);check(arm(1,7,a,1000,0,20),0)
    check(configure(1),1);check(configure(2),0)
    check(decide(7,a,10,2000),10)
    check(arm(1,7,a,1000,0,20),1)
    check(decide(8,a,10,2000),10);check(decide(7,b,10,2000),10)
    result=[]
    t=threading.Thread(target=lambda:result.extend((decide(7,a,10,2000),arm(2,7,a,1000,0,20))))
    t.start();t.join();check(result,[10,0]);check(decide(7,a,10,2000),20)
    check(decide(7,a,10,2000),10);check(slot[1],1000)
    check(arm(1,7,a,1000,0,20),0)
    check(arm(2,7,a,1000,1,15),1);check(decide(7,a,11,2000),17)
    check(arm(3,7,a,1000,0,20),1);check(decide(7,a,10,1015),10)
    check(arm(4,7,a,1000,0,20),1);slot[1]=1001;check(decide(7,a,10,2000),10);slot[1]=1000
    check(arm(5,7,a,1000,0,20),1);disarm();check(decide(7,a,10,2000),10)
    check(arm(6,7,a,1000,0,20),1);check(arm(7,7,a,1000,0,30),0);check(decide(7,a,10,2000),10)
    for owner,track,lane,factor in [(0,a,0,20),(7,0,0,20),(7,a+1,0,20),(7,a,2,20),(7,a,0,10),(7,a,0,101)]:check(arm(8,owner,track,1000,lane,factor),0)
    check(arm(8,7,a,1000,0,20),1);check(decide(7,a,0,2000),0)
    check(arm(9,7,a,1000,0,20),1);check(decide(7,a,10,1000),10)
    check(arm(10,7,a,1000,0,100),1);check(decide(7,a,100000001,2**64-1),100000001)
    check(slot[1],1000);check(other[1],1000)
    print(f'{checks} off-game XP candidate decisions PASS')

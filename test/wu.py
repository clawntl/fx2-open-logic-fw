# SPDX-License-Identifier: AGPL-3.0-only
import ctypes as C, winreg, struct
from ctypes import wintypes as W
k=C.WinDLL("kernel32",use_last_error=True); w=C.WinDLL("winusb",use_last_error=True)
k.CreateFileW.restype=C.c_void_p
k.CreateFileW.argtypes=[W.LPCWSTR,W.DWORD,W.DWORD,C.c_void_p,W.DWORD,W.DWORD,C.c_void_p]
k.CloseHandle.argtypes=[C.c_void_p]
class SP(C.Structure): _pack_=1; _fields_=[("t",C.c_ubyte),("r",C.c_ubyte),("v",C.c_ushort),("i",C.c_ushort),("l",C.c_ushort)]
class PI(C.Structure): _fields_=[("type",C.c_int),("id",C.c_ubyte),("mps",C.c_ushort),("intv",C.c_ubyte)]
w.WinUsb_Initialize.argtypes=[C.c_void_p,C.POINTER(C.c_void_p)]
w.WinUsb_ControlTransfer.argtypes=[C.c_void_p,SP,C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.c_void_p]
w.WinUsb_Free.argtypes=[C.c_void_p]
for n in("WinUsb_ReadPipe","WinUsb_WritePipe"): getattr(w,n).argtypes=[C.c_void_p,C.c_ubyte,C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.c_void_p]
w.WinUsb_SetPipePolicy.argtypes=[C.c_void_p,C.c_ubyte,C.c_ulong,C.c_ulong,C.c_void_p]
w.WinUsb_QueryPipe.argtypes=[C.c_void_p,C.c_ubyte,C.c_ubyte,C.POINTER(PI)]
w.WinUsb_QueryDeviceInformation.argtypes=[C.c_void_p,C.c_ulong,C.POINTER(C.c_ulong),C.c_void_p]
w.WinUsb_AbortPipe.argtypes=w.WinUsb_FlushPipe.argtypes=w.WinUsb_ResetPipe.argtypes=[C.c_void_p,C.c_ubyte]
class Dev:
    def __init__(s,path):
        s.h=k.CreateFileW(path,0xC0000000,3,None,3,0x40000000,None)
        if s.h in(None,C.c_void_p(-1).value): raise OSError("open",C.get_last_error())
        s.u=C.c_void_p()
        if not w.WinUsb_Initialize(s.h,C.byref(s.u)):
            e=C.get_last_error(); k.CloseHandle(s.h); raise OSError("init",e)
    def ctl(s,t,r,v,i,data,timeout=1000):
        s.pol(0,3,timeout); n=C.c_ulong(); isin=t&0x80
        b=C.create_string_buffer(data if isin else bytes(data), data if isin else max(1,len(data)))
        l=data if isin else len(data)
        if not w.WinUsb_ControlTransfer(s.u,SP(t,r,v,i,l),b,l,C.byref(n),None): raise OSError("ctl",C.get_last_error())
        return b.raw[:n.value] if isin else n.value
    def pol(s,p,pid,val):
        v=C.c_ulong(val); return w.WinUsb_SetPipePolicy(s.u,p,pid,4,C.byref(v))
    def wr(s,p,d,timeout=1000):
        s.pol(p,3,timeout); n=C.c_ulong(); b=C.create_string_buffer(bytes(d),len(d))
        if not w.WinUsb_WritePipe(s.u,p,b,len(d),C.byref(n),None): raise OSError("wr",C.get_last_error())
        return n.value
    def rd(s,p,l,timeout=1000):
        s.pol(p,3,timeout); n=C.c_ulong(); b=C.create_string_buffer(l)
        if not w.WinUsb_ReadPipe(s.u,p,b,l,C.byref(n),None): raise OSError("rd",C.get_last_error())
        return b.raw[:n.value]
    def speed(s):
        l=C.c_ulong(1); b=C.c_ubyte(); w.WinUsb_QueryDeviceInformation(s.u,1,C.byref(l),C.byref(b)); return b.value
    def pipes(s):
        o=[]
        for i in range(16):
            p=PI()
            if not w.WinUsb_QueryPipe(s.u,0,i,C.byref(p)): break
            o.append((p.type,hex(p.id),p.mps))
        return o
    def close(s): w.WinUsb_Free(s.u); k.CloseHandle(s.h)
def paths():
    out=[]; base=r"SYSTEM\CurrentControlSet\Enum\USB\VID_0925&PID_3881"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,base) as K:
        for i in range(winreg.QueryInfoKey(K)[0]):
            inst=winreg.EnumKey(K,i)
            try:
                with winreg.OpenKey(K,inst+r"\Device Parameters") as P:
                    for nm in("DeviceInterfaceGUIDs","DeviceInterfaceGUID"):
                        try: g=winreg.QueryValueEx(P,nm)[0]
                        except OSError: continue
                        for x in([g] if isinstance(g,str) else g):
                            if x: out.append(chr(92)*2+"?"+chr(92)+"usb#vid_0925&pid_3881#"+inst.lower()+"#"+x.lower())
            except OSError as e: print("reg",inst,e)
    return out
def opn():
    err=None
    for p in paths():
        try: return Dev(p)
        except OSError as e: err=e
    raise err or OSError("no path")

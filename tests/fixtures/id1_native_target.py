"""Owned, disposable memory fixture for native ID1 integration tests only."""
import ctypes
from ctypes import wintypes
import json
import os
import struct
import sys

OFFSETS = (-0x20, -0x10, -8, 0x30, 0x40, 0x48, 0x50)
WORDS = (0x10011200, 0x10013800, 0x10042100, 0x10060000, 0x10025600, 0x10028400, 0x10086300)


def main():
    count = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    duplicate = len(sys.argv) > 2 and sys.argv[2] == 'duplicate'
    choice = len(sys.argv) > 2 and sys.argv[2] == 'choice'
    context = len(sys.argv) > 2 and sys.argv[2] == 'context'
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    kernel.VirtualAlloc.restype = ctypes.c_void_p
    kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    kernel.VirtualFree.restype = wintypes.BOOL
    kernel.VirtualProtect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.VirtualProtect.restype = wintypes.BOOL
    kernel.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    kernel.GetModuleHandleW.restype = wintypes.HMODULE
    size = max(0x1000, ((count * 0x200 + 0x100 + 0xFFF) // 0x1000) * 0x1000)
    base = kernel.VirtualAlloc(None, size, 0x3000, 4)
    if not base:
        raise ctypes.WinError(ctypes.get_last_error())
    readable = True
    try:
        for index in range(count):
            address = base + 0x80 + index * 0x200
            for offset, word in zip(OFFSETS, WORDS):
                ctypes.c_uint32.from_address(address + offset).value = word if index == 0 or duplicate or context or (choice and index == count - 1) else 0
            ctypes.c_float.from_address(address).value = 100
        selected = base + 0x80 + ((count - 1) * 0x200 if choice or context else 0)
        if choice:
            ctypes.c_uint32.from_address(selected + 0x30).value = 0
        if context:
            ctypes.c_uint32.from_address(selected + 0x20).value = 0x3F800000
        print(json.dumps(dict(pid=os.getpid(), start=base, stop=base + size - 1,
                              address=selected, count=count)), flush=True)
        for line in sys.stdin:
            cmd = json.loads(line)
            action = cmd['action']
            if action == 'exit':
                break
            if action == 'set':
                ctypes.c_float.from_address(selected).value = cmd['value']
            elif action == 'nan':
                ctypes.c_uint32.from_address(selected).value = 0x7FC00000
            elif action in ('noaccess', 'readonly', 'writable'):
                old = wintypes.DWORD()
                protection = {'noaccess': 1, 'readonly': 2, 'writable': 4}[action]
                if not kernel.VirtualProtect(base, size, protection, ctypes.byref(old)):
                    raise ctypes.WinError(ctypes.get_last_error())
                readable = action != 'noaccess'
            value = ctypes.c_uint32.from_address(selected).value if readable else None
            modules = {name: bool(kernel.GetModuleHandleW(name))
                       for name in ('cer_id1.dll', 'cer_injected_host.dll')}
            print(json.dumps(dict(bits=value, modules=modules)), flush=True)
    finally:
        kernel.VirtualFree(base, 0, 0x8000)


if __name__ == '__main__':
    main()

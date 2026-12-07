"""Owned disposable integer fixture. Its stdin keeps allocations alive."""
import ctypes
import json
import os
import struct
import sys
from ctypes import wintypes


def main():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.VirtualAlloc.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
    kernel.VirtualAlloc.restype = ctypes.c_void_p
    kernel.VirtualProtect.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    kernel.VirtualProtect.restype = wintypes.BOOL
    kernel.VirtualFree.argtypes = [ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
    kernel.VirtualFree.restype = wintypes.BOOL
    allocations = []

    def allocate(size, state=0x3000, protection=0x04):
        address = kernel.VirtualAlloc(None, size, state, protection)
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        allocations.append(address)
        return address

    def protect(address, size, protection):
        old = wintypes.DWORD()
        if not kernel.VirtualProtect(address, size, protection, ctypes.byref(old)):
            raise ctypes.WinError(ctypes.get_last_error())

    try:
        span, count = 128 * 1024, 9001
        allocation = allocate(3 * span, protection=0x01)
        base = allocation + span
        protect(base, span, 0x04)
        payload = bytearray(span)
        struct.pack_into("<I", payload, 1, 3)
        struct.pack_into("<f", payload, 512, 3.0)  # Not the integer 3.
        for index in range(count):
            struct.pack_into("<I", payload, 1025 + index * 8, 3)
        struct.pack_into("<I", payload, span - 4, 3)
        ctypes.memmove(base, bytes(payload), span)
        protect(base + span, 4096, 0x104)
        readonly = allocate(4096)
        ctypes.memmove(readonly + 1, struct.pack("<I", 3), 4)
        ctypes.memmove(readonly + 128, struct.pack("<I", 3), 4)
        protect(readonly, 4096, 0x02)
        reserved = allocate(3 * span, state=0x2000, protection=0x01)
        reserved_base = reserved + span
        if kernel.VirtualAlloc(reserved_base, span, 0x1000, 0x04) != reserved_base:
            raise ctypes.WinError(ctypes.get_last_error())
        reserved_truth = reserved_base + span - 4
        ctypes.memmove(reserved_truth, struct.pack("<I", 3), 4)
        info = dict(pid=os.getpid(), count=count, base=base, span=span, allocation=allocation,
                    start=base + 1024, end=base + 1024 + count * 8,
                    first=base + 1025, truth=base + 1025 + 4500 * 8,
                    boundary=base + 1, guard_truth=base + span - 4, float_decoy=base + 512,
                    readonly=readonly, readonly_truth=readonly + 1,
                    reserved_base=reserved_base, reserved_truth=reserved_truth)
        print(json.dumps(info), flush=True)
        for line in sys.stdin:
            if line.strip() == "exit":
                break
            if line.strip() == "get":
                print(json.dumps({key: ctypes.string_at(info[key], 4).hex()
                                  for key in ("truth", "float_decoy", "readonly_truth")}), flush=True)
    finally:
        for address in allocations:
            kernel.VirtualFree(address, 0, 0x8000)


if __name__ == "__main__":
    main()

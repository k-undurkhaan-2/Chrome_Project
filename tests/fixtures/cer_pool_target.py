"""Disposable Windows target for the CER pool collector integration tests."""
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
    span = 128 * 1024
    allocation = kernel.VirtualAlloc(None, 3 * span, 0x3000, 0x01)
    if not allocation:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        base = allocation + span
        old = wintypes.DWORD()
        if not kernel.VirtualProtect(base, span, 0x04, ctypes.byref(old)):
            raise ctypes.WinError(ctypes.get_last_error())
        payload = bytearray(span)
        struct.pack_into("<f", payload, 1, 100.0)  # Window crosses a no-access page.
        count = 9001  # Exceeds the collector's 8192-row page size.
        for index in range(count):
            struct.pack_into("<f", payload, 1025 + index * 8, 100.0)
        ctypes.memmove(base, bytes(payload), len(payload))
        print(json.dumps({
            "pid": os.getpid(), "base": base, "count": count,
            "start": base + 1024, "end": base + 1024 + count * 8,
            "first": base + 1025, "truth": base + 1025 + 4500 * 8,
            "boundary": base + 1,
        }), flush=True)
        # Own the allocation until the harness explicitly ends this target.
        for line in sys.stdin:
            if line.strip() == "exit":
                break
    finally:
        kernel.VirtualFree(allocation, 0, 0x8000)


if __name__ == "__main__":
    main()

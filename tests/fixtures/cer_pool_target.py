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
    reserved_allocation = None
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
        struct.pack_into("<f", payload, span - 4, 100.0)
        ctypes.memmove(base, bytes(payload), len(payload))
        # The right boundary is guarded; the left boundary remains no-access.
        # A metadata query must retain PAGE_GUARD without consuming the guard.
        if not kernel.VirtualProtect(base + span, 4096, 0x104, ctypes.byref(old)):
            raise ctypes.WinError(ctypes.get_last_error())
        reserved_allocation = kernel.VirtualAlloc(None, 3 * span, 0x2000, 0x01)
        if not reserved_allocation:
            raise ctypes.WinError(ctypes.get_last_error())
        reserved_base = reserved_allocation + span
        if kernel.VirtualAlloc(reserved_base, span, 0x1000, 0x04) != reserved_base:
            raise ctypes.WinError(ctypes.get_last_error())
        reserved_truth = reserved_base + span - 4
        ctypes.memmove(reserved_truth, struct.pack("<f", 100.0), 4)
        print(json.dumps({
            "pid": os.getpid(), "base": base, "count": count,
            "allocation": allocation, "span": span,
            "start": base + 1024, "end": base + 1024 + count * 8,
            "first": base + 1025, "truth": base + 1025 + 4500 * 8,
            "boundary": base + 1,
            "guard_truth": base + span - 4,
            "reserved_allocation": reserved_allocation,
            "reserved_base": reserved_base, "reserved_truth": reserved_truth,
        }), flush=True)
        # Own the allocation until the harness explicitly ends this target.
        for line in sys.stdin:
            if line.strip() == "exit":
                break
    finally:
        if reserved_allocation:
            kernel.VirtualFree(reserved_allocation, 0, 0x8000)
        kernel.VirtualFree(allocation, 0, 0x8000)


if __name__ == "__main__":
    main()

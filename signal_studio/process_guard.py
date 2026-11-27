"""App-owned Windows job: interrupted apps cannot leave capture or AI running."""
import atexit
import ctypes
from ctypes import wintypes
import os
import threading

_job=None
_lock=threading.Lock()
_closed=False


def _close_handle(kernel, handle):
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    kernel.CloseHandle.restype=wintypes.BOOL
    kernel.CloseHandle(handle)


@atexit.register
def _close_job():
    global _job,_closed
    with _lock:
        _closed=True
        if _job is not None:
            _close_handle(ctypes.WinDLL('kernel32',use_last_error=True),_job)
            _job=None


def attach(process):
    global _job
    if os.name!='nt':return
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.argtypes=[ctypes.c_void_p,wintypes.LPCWSTR];kernel.CreateJobObjectW.restype=wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes=[wintypes.HANDLE,ctypes.c_int,ctypes.c_void_p,wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes=[wintypes.HANDLE,wintypes.HANDLE]
    class Basic(ctypes.Structure):
        _fields_=[('PerProcessUserTimeLimit',ctypes.c_longlong),('PerJobUserTimeLimit',ctypes.c_longlong),
            ('LimitFlags',wintypes.DWORD),('MinimumWorkingSetSize',ctypes.c_size_t),('MaximumWorkingSetSize',ctypes.c_size_t),
            ('ActiveProcessLimit',wintypes.DWORD),('Affinity',ctypes.c_size_t),('PriorityClass',wintypes.DWORD),('SchedulingClass',wintypes.DWORD)]
    class IO(ctypes.Structure):
        _fields_=[(name,ctypes.c_ulonglong) for name in ('ReadOperationCount','WriteOperationCount','OtherOperationCount','ReadTransferCount','WriteTransferCount','OtherTransferCount')]
    class Extended(ctypes.Structure):
        _fields_=[('BasicLimitInformation',Basic),('IoInfo',IO),('ProcessMemoryLimit',ctypes.c_size_t),('JobMemoryLimit',ctypes.c_size_t),('PeakProcessMemoryUsed',ctypes.c_size_t),('PeakJobMemoryUsed',ctypes.c_size_t)]
    with _lock:
        if _closed:raise RuntimeError('SIGNAL is shutting down; cannot start another worker.')
        if _job is None:
            handle=kernel.CreateJobObjectW(None,None)
            if not handle:raise ctypes.WinError(ctypes.get_last_error())
            limits=Extended();limits.BasicLimitInformation.LimitFlags=0x2000
            if not kernel.SetInformationJobObject(handle,9,ctypes.byref(limits),ctypes.sizeof(limits)):
                error=ctypes.get_last_error()
                _close_handle(kernel,handle)
                raise ctypes.WinError(error)
            _job=handle
        if not kernel.AssignProcessToJobObject(_job,wintypes.HANDLE(int(process._handle))):
            error=ctypes.get_last_error()
            # A very short probe may have already completed before assignment.
            if process.poll() is not None:return
            raise ctypes.WinError(error)

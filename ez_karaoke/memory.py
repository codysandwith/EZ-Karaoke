"""A limit on the memory that the app and every program it starts may take together. Windows enforces it: asking for more fails, so
the work that went wrong ends with an error, instead of the whole computer running out."""
import ctypes, os

GB = 2 ** 30
LEAST = 8           # GB. A computer with less than 16 GB gets this: with half of its memory, splitting the vocals might not work
TOTAL, INFO = 0x200, 9        # what Windows calls JOB_OBJECT_LIMIT_JOB_MEMORY and JobObjectExtendedLimitInformation


class Limits(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION, as Windows wants it."""
    _fields_ = [("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32), ("smallest", ctypes.c_size_t), ("largest", ctypes.c_size_t),
                ("programs", ctypes.c_uint32), ("affinity", ctypes.c_size_t), ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32), ("io", ctypes.c_uint64 * 6),
                ("each", ctypes.c_size_t), ("together", ctypes.c_size_t), ("peak_each", ctypes.c_size_t), ("peak_together", ctypes.c_size_t)]


def windows():
    """The part of Windows that does this. Handles are pointers, which ctypes has to be told."""
    k = ctypes.WinDLL("kernel32", use_last_error=True); k.CreateJobObjectW.restype = k.GetCurrentProcess.restype = ctypes.c_void_p
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]; k.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    k.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    k.QueryInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
    return k


def half():
    """Half of the computer's memory in bytes, but no less than LEAST."""
    class Status(ctypes.Structure):
        """MEMORYSTATUSEX, as Windows wants it."""
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32), ("memory", ctypes.c_uint64), ("others", ctypes.c_uint64 * 6)]
    s = Status(); s.length = ctypes.sizeof(s); windows().GlobalMemoryStatusEx(ctypes.byref(s))
    return max(LEAST * GB, s.memory // 2)


def limit(most=None):
    """Limit this program, and all that it starts from now on, to this many bytes together (None: half()). It cannot be undone.
    Returns the job that Windows keeps it in, for peak(), or None if there is no limit: only Windows can do this."""
    if os.name != "nt": return None
    k = windows(); job = k.CreateJobObjectW(None, None); l = Limits(); l.flags, l.together = TOTAL, most or half()
    done = job and k.SetInformationJobObject(job, INFO, ctypes.byref(l), ctypes.sizeof(l)) and k.AssignProcessToJobObject(job, k.GetCurrentProcess())
    return job if done else None


def peak(job):
    """The most memory they have taken together so far, in bytes."""
    l = Limits(); windows().QueryInformationJobObject(job, INFO, ctypes.byref(l), ctypes.sizeof(l), None); return l.peak_together

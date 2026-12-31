"""EZ Karaoke: turns a song file into an MP3+G and an MP4, on your own computer.

No packages are loaded here: setup.py has to work before they are installed.
"""
import os

# Memory: as soon as numpy is loaded, its math library reserves some for every thread it may use, one per processor core. With 28 cores,
# that was 760 MB for each program of the app instead of 22. The app never needs those threads. This has to be set before numpy is loaded.
THREADS = "OPENBLAS_NUM_THREADS"
OURS = THREADS not in os.environ        # False: the user has set it, and it stays that way
if OURS: os.environ[THREADS] = "1"

# Where the programs and libraries are that the app needs, and which websites are real. For every part of the app, since each may start some or download something
from .programs import fix_certificates, fix_libraries, fix_path
fix_path(); fix_certificates(); fix_libraries()

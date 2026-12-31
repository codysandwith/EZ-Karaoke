"""All the tests together, and every program they start, get this much memory and no more. Beyond that they fail, not the computer."""
from ez_karaoke import memory

MOST = 4 * memory.GB        # they take less than 2
JOB = memory.limit(MOST)


def pytest_terminal_summary(terminalreporter):
    if JOB: terminalreporter.write_line(f"Most memory at any time: {memory.peak(JOB) / memory.GB:.1f} GB of the {MOST // memory.GB} they may take")

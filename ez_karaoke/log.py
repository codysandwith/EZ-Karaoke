"""log.txt, next to settings.yml: what was run, how it ended, and the details of anything that went wrong. Never leaves the computer."""
import time

from .paths import LOG


def write(text):
    """Add a line to the log, with the date and time in front. A log over a million bytes is cut to its last half million characters first.
    If the log cannot be written, nothing happens: it must not stop the work."""
    try:
        LOG.parent.mkdir(parents=True, exist_ok=True)
        old = LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() and LOG.stat().st_size > 1_000_000 else None
        if old:
            LOG.write_text(old[-500_000:], encoding="utf-8")
        with LOG.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {text.rstrip()}\n")
    except OSError:                                     # a log that cannot be written must not stop the work
        pass

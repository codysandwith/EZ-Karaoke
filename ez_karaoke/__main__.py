"""python -m ez_karaoke [SONG]: start the app. The launchers do this, after setup.py."""
import sys

from . import setup


def installed():
    """What the command ez-karaoke does, for who installed this with pip instead of using a launcher: look if everything is there first."""
    code = setup.main(packages=False)
    if code: return code
    from .app import start
    return start()


if __name__ == "__main__":
    from .app import start
    sys.exit(start())

#!/bin/sh
# Used by the Mac and Linux launchers: find Python, check everything else, start the app.
cd "$(dirname "$0")/.." || exit 1
for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
    if "$p" -c 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 14))' 2>/dev/null; then
        # the same rule as in paths.py: next to the launchers if settings.yml is, and else in the home folder
        own="$HOME/EZ Karaoke"; [ -e settings.yml ] && own=.
        "$p" -B -m ez_karaoke.setup && exec "$own/.venv/bin/python" -B -m ez_karaoke "$@"
        exit 1
    fi
done
echo "EZ Karaoke needs Python 3.10 to 3.14."
case "$(uname)" in
    Darwin) echo "Get 3.14 from https://www.python.org/downloads/ or use: brew install python@3.13"
            echo "Newer ones than 3.14 have not been tried with EZ Karaoke yet." ;;
    *) echo "Install it with your package manager, such as: sudo apt install python3 python3-venv" ;;
esac
exit 1

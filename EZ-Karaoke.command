#!/bin/sh
# Starts EZ Karaoke on a Mac: double-click this. To skip the file picker, add a song: ./EZ-Karaoke.command song.flac
#
# It finds Python and starts the app. After an update it swaps the app folder. launcher/EZ-Karaoke.cs does the same on Windows: change them together.
# An update replaces the app folder and never this file. So whatever may change belongs in the app, like the Python versions it runs on (python.txt).
cd "$(dirname "$0")" || exit 1

say() { printf '%s\n\nPress Enter to go on. ' "$1"; read -r _; }

# ---- the swap: app becomes app-old, app-update becomes app. The app itself deletes app-old once it runs, and leaves a file "started" in its folder.

# Is this a new version that has not run yet, with the old one still there?
on_trial() { [ -d app-old ] && [ -d app ] && [ ! -e app/started ]; }

swap() {
    [ -d app-update ] && rm -rf app-old && mv app app-old || return 1
    mv app-update app && return 0
    mv app-old app
    return 1
}

go_back() { rm -rf app-failed && mv app app-failed && mv app-old app && { rm -rf app-failed; return 0; }; }

# Start the app once and wait until it ends. Gives its exit code.
start() {
    code=.; [ -d app ] && code=app          # a copy for development has the code right here
    if [ ! -d "$code/ez_karaoke" ]; then echo "The app folder is missing. Download EZ Karaoke again."; return 1; fi
    PYTHONPATH="$PWD/$code"; PYTHONUTF8=1; export PYTHONPATH PYTHONUTF8
    read -r low high < "$code/ez_karaoke/python.txt"
    for p in python3 python3.14 python3.13 python3.12 python3.11 python3.10 python; do
        if "$p" -c "import sys; sys.exit(not (3, ${low#3.}) <= sys.version_info[:2] <= (3, ${high#3.}))" 2>/dev/null; then
            # the same rule as in paths.py: next to this file if settings.yml is, and else in the home folder
            own="$HOME/EZ Karaoke"; [ -e settings.yml ] && own=.
            "$p" -B -m ez_karaoke.setup || return 1
            "$own/.venv/bin/python" -B -m ez_karaoke "$@"
            return
        fi
    done
    echo "EZ Karaoke needs Python $low to $high."
    case "$(uname)" in
        Darwin) echo "Get $high from https://www.python.org/downloads/ or use: brew install python@$high"
                echo "Newer ones than $high have not been tried with EZ Karaoke yet." ;;
        *) echo "Install it with your package manager, such as: sudo apt install python3 python3-venv" ;;
    esac
    return 1
}

trap : INT          # CTRL+C is for the app: this has to stay, to see how it ends

# the computer may have stopped halfway a swap: then there is no app folder
if [ ! -d app ]; then
    if [ -d app-update ]; then mv app-update app; elif [ -d app-old ]; then mv app-old app; fi
fi

while :; do
    start "$@"; ended=$?
    set --          # the song was for the first time only
    if [ "$ended" = 77 ]; then          # the app's exit code for: app-update is ready, swap it and start again
        swap || say "The update could not be put in place, so you still have the version you had."
    elif [ "$ended" != 0 ] && on_trial; then
        printf '\nThe new version could not start. What went wrong is above.\n'
        if ! go_back; then say "The version you had could not be put back yet. Start EZ Karaoke again to try that again."; exit "$ended"; fi
        say "The version you had is back, and starts now."
    else
        exit "$ended"
    fi
done

#!/bin/sh
# Starts EZ Karaoke on Linux: run this. To skip the file picker, add a song: ./EZ-Karaoke.sh song.flac
exec sh "$(dirname "$0")/ez_karaoke/start.sh" "$@"

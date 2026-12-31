#!/bin/sh
# Starts EZ Karaoke on a Mac: double-click this. To skip the file picker, add a song: ./EZ-Karaoke.command song.flac
exec sh "$(dirname "$0")/ez_karaoke/start.sh" "$@"

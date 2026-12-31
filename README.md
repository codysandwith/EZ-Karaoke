# EZ Karaoke

EZ Karaoke turns a song file into a karaoke track: the music without the lead vocal, and the lyrics lighting up word by word in time with the song. It makes two kinds of file:

- an **MP3+G** (a `.zip` holding an `.mp3` and a `.cdg`), the 4:3 format that karaoke players and hosting programs use;
- a widescreen **MP4** (1280x720), for anything that plays video.

**This is a beta.** It works, but it has only been used on one computer, and never on a Mac. If something goes wrong, please report it under [Issues](https://github.com/codysandwith/EZ-Karaoke/issues).

It costs nothing, and neither do the programs it needs. It runs in a terminal window: text menus that you work with the arrow keys, with no commands to type. Everything happens on your own computer, and your music never leaves it.

## How it works

You start with a song file (FLAC, MP3, or another format that both ffmpeg and Ultimate Vocal Remover can read) and go through these steps.

1. **Split Vocals.** Ultimate Vocal Remover separates the singing from the music. You choose in the Karaoke Editor when to use the music. The vocals are used to time the words.
2. **Import Lyrics.** Look them up in the free [LRCLIB](https://lrclib.net) database, or use a text or `.lrc` file of your own.
3. **Auto-time Lyrics.** A speech model listens to the vocals and finds when every word is sung. The app lays the words out in screens, and adds a title card, an outro card and count-ins.
4. **Select Downbeat.** Optional, for count-ins that count beats: pick a word that is sung on the first beat of a bar.
5. **Download Album Art.** Optional: search for the album's cover, to use as a background on the cards. The Graphics Importer, on the main menu, does the same with pictures of your own.
6. **Karaoke Editor.** The song plays while the words light up. Here you fix what the automatic timing got wrong: words, times, screens, cards, count-ins. You also set the Audio Sequences here: which audio track plays when, such as the music with or without the backing vocals. Every change is saved at once, and can be undone.
7. **Project Settings.** Optional: the song's details, colors, font sizes and file name.
8. **Make Karaoke.** Writes the MP4, the MP3+G, or both.

Any step can be done again later. Only Auto-time Lyrics has a price: doing it again replaces everything you fixed by hand, and the app asks before it does.

Expect to fix some things by hand on every song. The automatic timing gets most words close. It doesn't get everything right.

## What you need

### The computer

**These are estimates.** So far the app has been used on one computer, a Windows desktop better than the recommended column. There, one song took about three minutes of computing from song file to finished karaoke. That was measured once, with an early version of the app.

| | Minimum (estimate) | Recommended (estimate) |
|---|---|---|
| System | Windows 10 or 11, 64-bit | the same |
| Processor | 4 cores, 2.5 GHz | 8 cores or more, 3.5 GHz or faster |
| Memory (RAM) | 8 GB | 16 GB |
| Graphics card | none needed. To be of use: NVIDIA, with 4 GB of its own memory | NVIDIA, with 6 GB of its own memory or more |
| Free disk space | 10 GB without an NVIDIA card, 15 GB with one, and about 0.5 GB per song | 20 GB |

- **Processor, memory and the graphics card's memory** in the table are guesses, not measurements. The speech model used up to 3.3 GB of memory. What Ultimate Vocal Remover uses while it splits wasn't measured. A graphics card with 6 GB was enough for both; 4 GB as the least is a guess.
- **Without an NVIDIA graphics card** it should still work, only slower. That hasn't been tried from start to finish.
  - Timing the words of a four-minute song takes 10 to 15 seconds with the graphics card. On a fast processor alone, the speech model needed 20 to 30 seconds. On an older four-core processor, allow one to three minutes.
  - Splitting the vocals is the slow step. Ultimate Vocal Remover can also split on AMD Radeon and Intel Arc graphics cards, and has installers of its own for them. That hasn't been tried with EZ Karaoke. With no graphics card at all, Ultimate Vocal Remover says splitting is "much slower". How much hasn't been measured: tens of minutes per song is a guess.
- **Disk space** goes to Ultimate Vocal Remover (about 5 GB before you download any models), the Python packages (about 4 GB with an NVIDIA card, far less without), the speech model (1.2 GB) and the vocal models (about 0.6 GB for the two named below). With an NVIDIA card that is about 11 GB in all.
- **Mac:** written with Apple Silicon Macs in mind, but never tried on one. Macs with an Intel processor can't run it, because PyTorch no longer supports them.
- **Why no Linux?** EZ Karaoke can't work without Ultimate Vocal Remover 6's command-line program, and that has no Linux version.

### Software

Install these yourself. The steps are under Installing, below. "On the PATH" means that the computer can find the program from any folder. EZ Karaoke checks for these programs every time it starts, and says what is missing.

- **Python**, 3.10 to 3.14. Newer ones haven't been tried with EZ Karaoke yet, so its launcher doesn't take them.
- **ffmpeg** and **ffprobe**, on the PATH. The build has to include libass, libx264 and libmp3lame. The usual full builds do.
- **[Ultimate Vocal Remover 6](https://github.com/Anjok07/ultimatevocalremovergui)**, with its command-line program `UVR_CLI` on the PATH. It comes with one model of its own. Download the vocal models named below in its Download Center: EZ Karaoke doesn't check for those when it starts.

EZ Karaoke gets these itself, and keeps them outside of its own folder, so a new version can use them too (see Upgrading, below):

- **Python packages:** numpy, Pillow, PyYAML, sounddevice, soundfile, PyTorch and torchaudio. It asks first. With an NVIDIA graphics card that is up to 3 GB to download.
- **The speech model** that times the words (MMS_FA, 1.2 GB), when you select Download Speech Model.

In all, the first setup downloads about 6.5 GB with an NVIDIA card, and about 4 GB without one.

## Installing

### Windows

1. **Python.** Install Python 3.14. Don't take the newest one from python.org: EZ Karaoke hasn't been tried with anything newer than 3.14 yet, and its launcher doesn't take it. The quickest way is winget, Windows' own install command. Right-click the Start button and pick Terminal (on Windows 10: Windows PowerShell), type `winget install Python.Python.3.14` and press Enter. If it asks whether you agree to its terms, type Y.
2. **ffmpeg.** In the same window: `winget install Gyan.FFmpeg`. Close the window when it is done.
3. **Ultimate Vocal Remover 6.** Get it from [its page](https://github.com/Anjok07/ultimatevocalremovergui), which says which of its installers fits your graphics card. In the installer, on the Additional Tasks page, tick "Add UVR to the command line (PATH)". It is off unless you tick it, and EZ Karaoke can't find UVR without it. If UVR is installed already, the same box is in its Settings Guide (the wrench button), on the General page.
4. **The vocal models.** Open Ultimate Vocal Remover. In its Choose Model list, pick Download More Models: that opens the Download Center. Search it for "Deux" and for "Karaoke", and download these two. EZ Karaoke was built and tested with them:
   - **Mel-Band Roformer Deux**, by becruily (`becruily_deux.ckpt`). It gives the vocals and the music.
   - **BS-Roformer Karaoke**, by anvuew (`karaoke_bs_roformer_anvuew.ckpt`). Optional: a second split that leaves the backing vocals in the music.
5. **EZ Karaoke.** Download it from [Releases](https://github.com/codysandwith/EZ-Karaoke/releases) (the `.zip`), and unpack it anywhere you like, except in `C:\Program Files`. That gives a folder `EZ-Karaoke`, which only holds the app. The Python packages and your settings go in a folder `EZ Karaoke` in your home folder, such as `C:\Users\you\EZ Karaoke`. The speech model, your graphics and your projects go there too, unless you pick another Data Directory in the Settings, for example on a drive with more room.
6. Double-click `EZ-Karaoke.exe`. To keep it at hand, right-click its icon on the taskbar while it runs, and pick Pin to taskbar. If Windows warns that it doesn't know this program, click More info, then Run anyway. The first time, it checks for the programs above and offers to install its Python packages. That is a big download, and only needed once.

If it says that ffmpeg can't make MP4 files although you installed the right one: Ultimate Vocal Remover's folder holds an ffmpeg of its own that can't, and Windows uses whichever comes first on the PATH. To put yours first, press the Windows key, type "environment variables", and open "Edit environment variables for your account". Select Path and click Edit. Select the line that ends in "Ultimate Vocal Remover 6" and click Move Down until it is the last one. Click OK, then start EZ Karaoke again.

### Mac

Not tried on a Mac, so take this as a starting point. Apple Silicon only.

- `brew install python@3.13`, then `brew install ffmpeg-full`. Homebrew doesn't put ffmpeg-full on the PATH by itself. When it has finished, it prints a line under "To put ffmpeg-full first in your PATH, run:". Run that line, then open a new Terminal window.
- Install Ultimate Vocal Remover 6. Its `UVR_CLI` is inside the app: add `/Applications/Ultimate Vocal Remover 6.app/Contents/MacOS` to the PATH.
- Download the `.tar.gz` from [Releases](https://github.com/codysandwith/EZ-Karaoke/releases), unpack it, and start it with `EZ-Karaoke.command`. If macOS refuses to open it, go to System Settings, Privacy & Security, and click Open Anyway.

### Upgrading

When there is a new version, the main menu has a yellow option at the top, such as "Update to 1.0.0-beta4". Select it to see what's new and to download it. EZ Karaoke then restarts as the new version. If something goes wrong, you keep the version you had.

1.0.0-beta2 and older can't do that yet. To upgrade by hand:

1. Close EZ Karaoke.
2. Download the new version and unpack it somewhere else than the old one.
3. Start it. It has the same settings, graphics, speech model and projects, and only downloads the Python packages that changed.
4. Delete the folder of the old version. Nothing of yours is in it, unless you put it there: a `settings.yml` next to the launcher, or a Data Directory in that folder.

Going back to an older version isn't supported. If a newer version has changed how the settings are stored, an older one says so and stops, without changing anything.

What is yours is in these places:

- **`EZ Karaoke` in your home folder:** `settings.yml` with your settings, `.venv` with the Python packages, `log.txt`, and on Windows `window.txt` with the size and place of the window. These always stay there.
- **The Data Directory:** `graphics`, `models` (the speech model) and `projects`. It is that same folder until you pick another one, in the Settings under Directories. The app can then move everything there for you.

## Using it

**Press `?` on any screen for help with that screen. Press `?` a second time for global App Help.**
 - Arrow keys move your selection
 - Enter makes a selection
 - Escape goes back, typically saving your work when you do (it will warn you about destructive operations)

Create a new project, then follow the numbered steps in the project's menu. A step shown in gray needs an earlier one first.

Each song gets a folder of its own in `projects`, in the Data Directory. It holds the project's copy of the song, the split audio, the lyrics and their timings. The finished files go into that folder too, unless you set a Finished Karaoke Directory in the Settings. When the files are made, the app shows where they are and offers to open the folder.

### Use wired headphones or speakers for the Karaoke Editor

Bluetooth headphones and speakers play sound late, often by a tenth to half a second, and not always by the same amount. You would time the words to what you hear, and they would be off in the finished file. When you work on the timing, listen through something wired: USB, a headphone jack, line-out, or integrated speakers.

## What goes over the internet

Splitting, timing, previewing and making the files all happen on your computer. EZ Karaoke goes online only for these. All but the first happen only when you ask:

- **Looking for a new version** on github.com, every time it starts: sends nothing about you or your songs. A copy for development or one installed with pip doesn't look.
- **Looking up lyrics** on lrclib.net: sends the song's title and artist.
- **Look up Meta Info Online**, on musicbrainz.org: sends the title, artist, album and length.
- **Search Album Art**, on musicbrainz.org and coverartarchive.org: sends the artist and album you type.
- **Downloads:** the Python packages on the first start, and the speech model.

Ultimate Vocal Remover is a separate program. When you open its window, it checks for updates and news by itself. Its page lists everything it does. It doesn't send your audio either.

## Free and open-source software

EZ Karaoke is FOSS: free and open-source software. Its source code is public, and its license lets anyone use it, read it, change it and pass it on, changed or not. "Free" is about that freedom first. It also costs nothing.

The license is the [MIT License](LICENSE), one of the shortest there is: do what you like with the code, as long as the copyright notice and the license text stay with it. It comes with no warranty.

That goes for EZ Karaoke's own code. The programs and AI models it works with have licenses of their own.

## Not for commercial use

EZ Karaoke's own code may be used for anything. Some of what it relies on may not:

- The speech model that times the words (Meta's MMS_FA) is licensed CC BY-NC 4.0: non-commercial use only. It is the only speech model the app can use.
- The main vocal model the app was tested with (Mel-Band Roformer Deux) is CC BY-NC 4.0 too. The optional second one (BS-Roformer Karaoke) is listed as GPL-3.0, which doesn't limit commercial use. Any other model you pick in Ultimate Vocal Remover has a license of its own.
- Looking up song details on MusicBrainz is free for non-commercial use only.

So as it comes, **EZ Karaoke is for non-commercial use.** None of these models are included with it. You download them yourself, and their licenses are between you and their makers. Whether those licenses also cover the files you make with the models is a legal question this project can't answer for you.

Songs and lyrics belong to their owners. This program doesn't change that: what you may do with a karaoke version of someone else's song depends on the law where you live. 

Wide distribution of any files produced by this code or any of its forks is expressly prohibited. 

## AI was used to make this

Most of this program's code and tests, and much of this page, were written by an AI assistant (Claude, by Anthropic). A human (a senior developer) designed the app, directed the work, and tested the results by eye and by ear, and generally flogged the bot into doing the right thing.

The app also uses AI models when it runs: one or two to separate the vocals, and one to time the words. They all run on your own computer.

If you feel a type of way about the use of AI in application development or for splitting vocal stems or doing speech-to-text, I'd strongly suggest you simply not use this app.

## Known limits

- **The automatic timing has only been tried on a few songs,** sung in English, with vocals split by Mel-Band Roformer Deux.
- **The automatic timing only reads the letters a to z.** It leaves out words in (round brackets) and words with none of those letters, such as numbers. Add them in the Karaoke Editor. Lyrics in another script, such as Cyrillic, Greek or Japanese, can't be timed at all, and without timing there is nothing to preview or make.
- **Lyrics from the database can be wrong for your version of the song:** a missing verse, or a different recording.
- **A lyrics file of your own without line times has to spell out every repeat of the chorus.** Lines that look like website clutter are skipped: a line in [square brackets], and a line that ends in the word "Lyrics".
- **Count-ins counted in beats only work for songs in 4/4.** For other songs, count in seconds.
- **The MP4 is always 1280x720.**

## Credits

- [Ultimate Vocal Remover](https://github.com/Anjok07/ultimatevocalremovergui) splits the vocals from the music.
- The vocal models: Mel-Band Roformer Deux by becruily, and the BS-Roformer karaoke model by anvuew.
- The speech model: MMS_FA, from Meta's Massively Multilingual Speech project, by way of torchaudio.
- [LRCLIB](https://lrclib.net) for lyrics, [MusicBrainz](https://musicbrainz.org) for song details, and the [Cover Art Archive](https://coverartarchive.org) for album art.
- [FFmpeg](https://ffmpeg.org) makes the MP4 and the MP3, and reads every kind of audio file. Inside it, libass draws the MP4's words, x264 makes its video and LAME makes the MP3.
- Python, PyTorch, torchaudio, NumPy, Pillow, PyYAML, sounddevice (with PortAudio) and soundfile (with libsndfile).
- The Stick count-in sound is one hit of [Drumsticks #2](https://bigsoundbank.com/drumsticks-2-s1489.html) by Joseph Sardin, BigSoundBank.com (CC0).
- The Pitch Pipe is a Hohner Super 64 harmonica from the [Versilian Community Sample Library](https://github.com/sgossner/VCSL) (CC0).
- The icon is made of two free ones: a hammer from [Material Design Icons](https://pictogrammers.com/library/mdi/) (Apache 2.0) and a microphone from [Tabler Icons](https://tabler.io/icons) (MIT). Their licenses are in [icon licenses.txt](launcher/icon%20licenses.txt).
- Twelve songs that were timed by hand, long before this program existed. That was careful, tedious work, and only roughly exact. The automatic timing was scored against them: as a guide, not as perfect truth. The ear has the final say.

## For developers

- The code is a Python package, `ez_karaoke/`, and the tests are in `tests/`. Install the tools once, with the Python in `.venv`: `python -m pip install -r requirements-dev.txt`. After a change, run `python tools/check.py`: it runs the tests ([pytest](https://pytest.org)) and the linter ([ruff](https://docs.astral.sh/ruff/)).
- One test file, or the tests with a word in their name: `python -m pytest tests/test_ui.py`, `python -m pytest -k count_in`.
- It can be installed with pip too: `pip install .` in this folder gives a command `ez-karaoke`. For an NVIDIA graphics card, install PyTorch for it first: the launchers do that by themselves, pip doesn't.
- To keep a copy for development apart from the app you use: put a `settings.yml` next to the launcher, which may be empty except for `schema_version: 1`. Then everything stays in that folder: the settings, `.venv`, the graphics, the speech model and the projects.
- `EZ-Karaoke.exe`, the Windows launcher, is made of `launcher/EZ-Karaoke.cs` and the icon next to it. After changing those, run `python tools/launcher.py` on Windows: it uses the compiler that Windows comes with.
- An update replaces the folder `app` and nothing else, so everything that belongs to a version is in there. In this folder there is no `app`: the code is next to the launcher, and it starts the same way.
- To see if it works with another Python, such as one that just came out: run `tools/try_python.py` with that Python, for example `py -3.15 tools/try_python.py`. It installs everything in a temporary folder (up to 3 GB), runs the tests and the linter, and times the words and beats of a song from one of your projects with the real speech model. When it all works, it says which files to change.
- To make the files for a release: `python tools/package.py`. It reads the last commit and writes them to `dist/`.

## License

[MIT](LICENSE). See "Not for commercial use" above for what that does and doesn't cover.

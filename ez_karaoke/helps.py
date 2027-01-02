"""The help text of every screen, shown with "?". The Karaoke Editor has its own, in editor.py.

Each text says what the screen itself doesn't: what a setting is for, what happens to work that exists, and what cannot be undone.
The keys that work the same everywhere are in "Main", which "?" on any other help page opens. A text can be longer than the window: then it scrolls."""
import os

# a Mac terminal sends the same for CTRL+Z with and without SHIFT, see ui.Keys
REDO = "CTRL+Y or CTRL+SHIFT+Z" if os.name == "nt" else "CTRL+Y"

HELP = {
    "Main": f"""\
Welcome to EZ Karaoke - this app aims to help you assemble a karaoke track.

NAVIGATION
Arrows: Move selection
Enter: Make selection
ESC: Go back/Exit
?: Help

EDITING
CTRL+Z: Undo (in the Karaoke Editor)
{REDO}: Redo (in the Karaoke Editor)
DELETE: Deletes the selection""",

    "Update EZ Karaoke": """\
A new version of EZ Karaoke is available.

 - What's new: Press Enter to see what has changed since your version.
 - Download Now: Downloads the new version and restarts EZ Karaoke. Your projects, settings and graphics stay as they are. If something goes wrong, you keep the version you have.""",

    "App Settings": """\
Allows you to configure default settings for your projects - most of these settings can be updated on a per-project basis.

Directories
 - Data Directory: Where your projects, graphics and speech model are kept
 - Finished Karaoke Directory: Where finished karaoke files go

Audio
 - Audio Device: What the app plays sound through
 - Master Volume: How loud the app plays. Finished files are not affected

Default Project Settings
 - Colors: The colors of the background, the unsung words and the sung words
 - Edit Title Card: The text and graphics shown at the beginning of a song, and how long they stay up, at least
 - Edit Outro Card: The text and graphics shown at the end of a song, and how long they stay up, at least
 - Title Format: How finished files are named. / can be used to make folders
 - Default DiscID: The DiscID that new projects start with
 - Default Build Format: The Build Format used by new projects
 - Default Pitch Pipe Volume: How loud the pitch pipe is

Default Models
 - Full Vocal Split Model: Splits all of the vocals from the music
 - Backing Vocal Split Model: Splits the lead vocals from the backing vocals
 - Speech Model: Finds when each word is sung""",

    "Title Card and Outro Card": """\
These two cards begin and end your karaoke song. Changing these settings does not affect cards in existing projects directly - to update an existing project, select "Reset to default" in the Karaoke Editor.

- Text: The words in {curly brackets} are filled in from each project's own settings. Empty lines at the start or the end are kept: they move the text down or up. There is no undo: ESC keeps what you typed.
  Available: {title}, {artist}, {writers}, {label}, {album} and {released}
- Graphics: Select an optional background graphic that has been imported from the main menu - different formats have different size and color requirements for the graphics. Left and right switch between the graphics, in the order that the list is sorted in. p shows the card with an example song on it, in your image viewer.
- Minimum Time: How long the card stays up, at least. This one does affect existing projects, the next time you make their karaoke.""",

    "Graphics Importer": """\
Imports a photo to be used as a karaoke graphic - typically a background - on your Title, Outro, or Interlude Cards. PNG is recommended. Transparency is respected.

Each graphic is for one format, MP4 or MP3+G. Every project can use it, on any card. "Most recent" puts the one you imported last first.

- TAB changes how the list is sorted, which is remembered. / searches all pages: the words can be in any order, and ESC clears the search. The lists that a card gets its graphic from are sorted the same way.
- Enter opens the converted picture in your computer's image viewer.
- DELETE removes it for good, after asking. The file it was imported from is never touched.
- Projects that use a deleted graphic are not changed. Their cards show without it, and Make Karaoke says that it is gone. A default Title Card or Outro Card that used it goes back to <None>.""",

    "Import New Graphic": """\
The app keeps its own copy of the picture, so your file can be moved or deleted afterwards. Importing the same image again will offer to replace the image.

- Source: File uses a picture from your computer. Web searches for album art by artist and album
- MP4 wants an image that is 16:9, 1280x720. MP3+G wants an image that is 4:3, 288x192 - the selected image will be resized to fit these criteria. Karaoke players hide the outer edge of an MP3+G, so the image is kept inside the part they show
- Bars and borders added to an image to affect its aspect ratio use the project's Background color
- Any cropping done to the image to affect the aspect ratio is done from the outsides of the image. The middle of the image is kept.
- MP3+G background images are limited to 13 colors - an attempt will be made to auto-convert your image to fit this criteria""",

    "Colors": """\
Each color is three numbers from 0 to 15: red, green and blue. Those 16 levels are all an MP3+G has. The MP4 gets the same colors.

Every change is saved at once, and there is no undo. The app came with Background 0 0 0, Unsung 15 15 15 and Sung 4 7 12.

- Default colors are specified in the App Settings
- Projects can override the defaults and give a project its own colors - DELETE them to revert to the default

Pictures on cards keep their own colors.""",

    "New Project": """\
In order to begin a new project, you must first select a song - this should be a normal recording of a song, such as what you would find on an album (Naturally, this should be a digital copy of a song you legally own). Supported formats are: FLAC, MP3, WAV, M4A, OGG, OPUS, AAC, WMA and AIFF

You can look up meta info online so that it can be used in the Title and Outro cards which appear at the beginning and end of your karaoke song

We always need an original of the song in the project directory - "Bring file into project" allows you to choose if the app should copy the song file, or move it.""",

    "Project Selector": """\
These are the projects in your Data Directory. "Most recent" puts the one you worked on last first.

- TAB changes how the list is sorted, which is remembered. / searches all pages: the words can be in any order, and ESC clears the search.
- DELETE removes the project's whole folder for good, not to a recycle bin: the song in it, the split audio, the lyrics and every timing. A song that was moved in has no other copy. It asks first. Finished karaoke files go with it, unless the App Settings send them to a Finished Karaoke Directory.
- Press 'i' to import an existing project from a different directory""",

    "Project Importer": """\
This brings a project from another folder into your Data Directory.

- Copy leaves the original folder as it is. Move deletes it once everything has been copied.
- A title or artist that you change here is saved in the project that is brought in, and its folder is named after them. With Copy, the original keeps the old ones.

Nothing is copied until you select Continue.""",

    "Project": """\
This is the main project view. Steps should generally be executed in order - grayed out steps are dependent on a previous step being completed. Everything is saved as you go.

- Split Vocals: Uses Ultimate Vocal Remover to split your full song into its constituent parts - the music, the vocals, and (optionally) the backing vocals.
- Import Lyrics: Import the lyrics to the song from the internet or from a file
- Auto-time Lyrics: Use a Speech-to-text model to make a best guess at word highlight timing
- Select Downbeat (Optional): Pick a word that is sung on the first beat of a bar, for count-ins that count beats
- Download Album Art (Optional): Search for the album's cover art online
- Karaoke Editor: The main editor for the karaoke, including screens and lyric timing
- Project Settings: Allows you to adjust project-specific settings
- Make Karaoke: Once your lyrics and screens are timed correctly, builds and exports the karaoke track to a usable format""",

    "Vocal Splitter": """\
Ultimate Vocal Remover splits the song in two: the vocals, which are used to time the words, and the music, which you can use in the karaoke: press u in the Karaoke Editor.

- Include Backing Vocal Split runs a second model as well. With a model that only removes the lead singer, the backing vocals stay in its music.
- Multiple model results can be kept, under Existing Splits
- CTRL+C interrupts the splitting process""",

    "Lyric Importer": """\
- Web looks the song up in the database you pick, by the project's title and artist. Nothing else is sent.
- lrc.red has the time of every word for many songs. Those lyrics are timed as soon as you import them, so you can skip Auto-time Lyrics.
- lrclib.net has times for the lines at most. Try it if lrc.red doesn't have your song, or has the wrong lyrics.
- File copies a .txt or .lrc file into the project.

Importing multiple times is safe, as all copies of lyrics are kept in the project, each with its own lyric timings. Importing a second time will automatically select this newest import as the one to use - this can be adjusted via the Raw Lyric File setting in Project Settings""",

    "Lyrics in the Database": """\
- A match that is much longer or shorter than your song is probably another version, and may not fit.
- With word times, the lyrics are timed as soon as you use them.
- Line times say when each line starts. They help the Auto-timer, which also works without them.
- "downloaded" means that these lyrics are already in the project.
- An accuracy shows for the matches you have tested.
- TAB changes how the matches are sorted, which is remembered. "Closest match" goes by the title, the artist and the length.
- / only searches the matches in this list, and ESC clears it. "Search for something else" asks the database again, for another title and artist.

Opening a match imports nothing yet.""",

    "Lyrics Found": """\
The first lines of these lyrics are displayed at the top, to ensure basic accuracy - adjustments to the lyrics can be done later. The speech model, which is used for this accuracy test, as well as the auto-lyrical timing, is over a gigabyte in size and needs to be downloaded upon first use - the accuracy test is optional

- Test Accuracy uses the speech model to compare the lyrics to what it detects in your split vocals - so long as the match is anywhere close (e.g. above 50%), you're probably ok.
- Leaving this screen stops a test or a download. A stopped download starts over the next time.

"Use these lyrics" brings them into the project. If they came with word times, the app moves those to fit your split vocals, and adds the screens, cards and count-ins. It tells you if it isn't sure that they fit. You can still run Auto-time Lyrics to time them again.""",

    "Lyric Auto-timer": """\
The speech model listens to the split vocals and finds when every word is sung. The app then makes screens of up to four lines, and adds the cards and count-ins. Check the result in the Karaoke Editor.

- Split Vocals: a change here is for this time only.
- Words in (round brackets) are left out. So are words without any letter from a to z, such as 24 or &. Add them in the Karaoke Editor.
- Timing the same lyrics again replaces all work on them: words, timings, every screens file, cards and the undo history.
- CTRL+C stops it, and nothing is changed.""",

    "Project Builder": """\
Builds your karaoke in the selected format(s), giving you a final look at the Project Settings which will affect the naming of the file (updating them here will update them in Project Settings as well), as well as warning you about any potential foreseen problems.

- Worth a look: what the app noticed, such as too many lines on a screen or card. You can go ahead anyway, but it may go wrong.
- Added silence: the song starts too soon for the Title Card, the Pitch Pipe, the count-in or the drawing of the first lyrics in the MP3+G, or ends too soon for the Outro Card.
- A File name that you type takes the place of the Title Format, DiscID and all. / can be used to make folders. Enter a blank value to revert to the default.

Files that exist are only replaced once the new ones are finished.""",

    "Project Settings": """\
Song Info:
 - Title: The name of the song
 - Artist: The artist who performed the song
 - Album: The album the song was released on
 - Released: The year the song was released
 - Writers: The writers of the song
 - Label: The song's publishing label
 - Look up Meta Info Online: Looks up the Song Info online. Fills in empty fields automatically, and offers to overwrite any existing fields that do not match

Karaoke Settings:
 - Colors: The colors to use
 - Split Vocals: The vocal track to use
 - Raw Lyric File: The raw lyric file, containing the words and timings
 - MP4 Screens: The screen splits to use for the lyrics (for MP4)
 - MP3+G Screens: The screen splits to use for the lyrics (for MP3+G)
 - Full-song Shift: The amount of time to shift the song forwards or backwards - typically used to cause all words to highlight slightly before they should be sung (Optional)
 - BPM: The beats per minute of the song, for count-ins that count beats. The app finds it by itself - correct it here if it's wrong

Build Settings:
 - DiscID: The DiscID of this song, which can be used in the file name
 - File name: The name of the karaoke files. / can be used to make folders
 - Build Format: Whether to make the MP4, the MP3+G or both
 - MP4 font size: The font size to use for MP4 - generally should be left on "automatic"
 - MP3+G font size: The font size to use for MP3+G - generally should be left on "automatic\"""",
}

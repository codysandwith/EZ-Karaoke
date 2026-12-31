"""Pictures for the cards: make them fit the MP4 or the MP3+G, and pick the colors for the MP3+G.

They live together in one folder:
    logo.jpg            the picture as it was imported
    logo (mp4).png      made from it for the MP4
    logo (mp3g).png     and for the MP3+G

Bars, borders and see-through parts are see-through in what is made. Every project fills them with its own background color.
"""
import re, shutil, tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from . import paths
from .work import Stopped

SIZE = {"mp4": (1280, 720), "mp3g": (300, 216)}
AREA = {"mp4": (1280, 720), "mp3g": (288, 192)}         # the part a picture may fill: karaoke players hide the outermost ring of an MP3+G
SHAPE = {"mp4": "16:9", "mp3g": "4:3"}
SHAPES = {"mp4": (16 / 9, 16 / 9), "mp3g": (4 / 3, 300 / 216)}     # from, to: what is accepted. The first is what bars and cropping make
NEAR = {"mp4": .01, "mp3g": .045}                       # what nobody sees
COLORS = 13                                             # of 16: the background and 2 for the card's words are taken


# --------------------------------------------------------------------- fitting

def load(path):
    """Open a picture file, turned the way the file says is up, with its see-through parts kept. Stopped if it cannot be read as a picture."""
    try:
        with Image.open(path) as p: return ImageOps.exif_transpose(p).convert("RGBA")
    except Exception: raise Stopped(f"That isn't a picture the app can read:\n{path}")


def centered(art, size):
    """Cut off what is too much and add what is missing, the same on both sides."""
    out = Image.new("RGBA", size); out.paste(art, ((size[0] - art.width) // 2, (size[1] - art.height) // 2))
    return out


def fit(art, kind, ask):
    """The picture at the right size, or None. One that is too large is made smaller without asking.
    For the MP3+G it stays inside the part that players show, with nothing around it.
    ask(what is wrong, [what can be done], seen) gives a number, or None to stop. seen(number) is what the picture would look like after that, at the right size."""
    (w, h), size = art.size, AREA[kind]; name = {"mp4": "MP4", "mp3g": "MP3+G"}[kind]; low, high = SHAPES[kind]
    placed = lambda a: a if size == SIZE[kind] else centered(a, SIZE[kind])
    whole = lambda a: placed(a if a.size == size else a.resize(size, Image.LANCZOS))
    if art.size == size: return placed(art)             # 288x192 is right for the MP3+G, though it is not 4:3 when counted in pixels
    # the shape may be 1% off for both versions; the MP3+G may also be anywhere between its two shapes
    wide, tall = w / h > high * (1 + NEAR["mp4"]), w / h < low * (1 - NEAR["mp4"])
    if wide or tall:
        shape = low
        # bars on a wide picture and cropping a tall one both keep the width and change the height; the other two keep the height
        shaped = lambda i: centered(art, (w, max(1, round(w / shape))) if wide == (i == 0) else (max(1, round(h * shape)), h))
        i = ask(f"This picture has the wrong aspect ratio for the {name}.\nIt's {w}x{h}, which is too {'wide' if wide else 'tall'}. It should be {SHAPE[kind]}.", ["Add bars", "Crop the sides" if wide else "Crop the top and bottom"], lambda i: whole(shaped(i)))
        if i is None: return None
        art = shaped(i)
    if art.width >= size[0] or all(abs(a / b - 1) <= NEAR[kind] for a, b in zip(art.size, size)): return whole(art)
    sized = lambda i: whole(art) if i == 0 else placed(centered(art, size))
    i = ask(f"This picture is too small for the {name}.\nIt's {art.width}x{art.height}{'' if art.size == (w, h) else ' now'}. It should be {size[0]}x{size[1]}.", ["Stretch it", "Add a border"], sized)
    return None if i is None else sized(i)


# ---------------------------------------------------------------------- colors

def seen(colors):
    """0 to 15 for red, green and blue -> numbers that are as far apart as the colors look (Oklab)."""
    c = (np.asarray(colors, float) / 15) ** 2.2
    lms = np.cbrt(c @ np.array([[.4122, .2119, .0883], [.5363, .6807, .2817], [.0514, .1074, .6300]]))
    return lms @ np.array([[.2105, 1.9780, .0259], [.7936, -2.4286, .7828], [-.0041, .4506, -.8087]])


def nearest(colors, chosen):
    """For each of colors, the number of the one in chosen that looks most like it."""
    return ((seen(colors)[:, None] - seen(chosen)[None]) ** 2).sum(-1).argmin(1)


def choose(colors, counts, most):
    """The colors that stand in best for all of these."""
    if len(colors) <= most: return colors
    look, weight = seen(colors), counts ** .7           # small bright details count for more than their size
    picked = [int(weight.argmax())]                     # start with the most common, then what is worst off each time
    while len(picked) < most:
        off = ((look[:, None] - look[picked][None]) ** 2).sum(-1).min(1); picked.append(int((off * weight).argmax()))
    chosen = colors[picked]
    for _ in range(40):
        mine = nearest(colors, chosen)
        new = np.array([np.rint(np.average(colors[mine == n].astype(float) ** 2.2, axis=0, weights=weight[mine == n]) ** (1 / 2.2)) if (mine == n).any() else chosen[n] for n in range(len(chosen))]).astype(int)
        if (new == chosen).all(): break
        chosen = new
    chosen = np.unique(chosen, axis=0)
    while len(chosen) < most:                           # two became one: spend it on what is worst off
        off = ((look[:, None] - seen(chosen)[None]) ** 2).sum(-1).min(1); chosen = np.vstack([chosen, colors[(off * weight).argmax()]])
    return chosen


def reduce(art, most=COLORS):
    """-> (for every pixel which color, or -1: see-through, [the colors, 0 to 15 for red, green and blue])"""
    a = np.array(art.convert("RGBA")).astype(int); solid = a[..., 3] >= 128; out = np.full(solid.shape, -1)
    if not solid.any(): return out, np.zeros((0, 3), int)
    colors, which, counts = np.unique(np.rint(a[solid][:, :3] / 17).astype(int), axis=0, return_inverse=True, return_counts=True)
    chosen = choose(colors, counts.astype(float), most)
    out[solid] = nearest(colors, chosen)[which.reshape(-1)]
    used = np.unique(out[solid]); out[solid] = np.searchsorted(used, out[solid])
    return out, chosen[used]


def recolored(art):
    """The picture as an MP3+G shows it."""
    which, colors = reduce(art); out = np.zeros((*which.shape, 4), np.uint8)
    out[which >= 0] = np.append(colors * 17, np.full((len(colors), 1), 255), 1)[which[which >= 0]]
    return Image.fromarray(out)


def example(art, kind, background):
    """What an import will look like, on this background color (red, green and blue, 0 to 15), as a file to view. art: at the right size.
    The MP3+G is shown 4 times as large, as in the other previews."""
    if kind == "mp3g": art = recolored(art); art = art.resize((art.width * 4, art.height * 4), Image.NEAREST)
    out = Path(tempfile.gettempdir()) / f"EZ Karaoke preview ({kind}).png"
    Image.alpha_composite(Image.new("RGBA", art.size, (*(17 * c for c in background), 255)), art).convert("RGB").save(out); return out


# ----------------------------------------------------------------------- files

def base(name):
    """logo (mp4).png -> logo"""
    return re.sub(r" \((mp4|mp3g)\)$", "", Path(name).stem)


def made(kind):
    """The names of all graphics for the MP4 or the MP3+G."""
    folder = paths.GRAPHICS
    return sorted((f.name for f in folder.glob("*.png") if f.stem.endswith(f" ({kind})")), key=str.lower) if folder.exists() else []


def originals(name):
    """The imported pictures with this name, whatever kind of file they are. Capitals don't matter."""
    return [f for f in paths.GRAPHICS.glob("*") if f.is_file() and f.stem.lower() == name.lower()]


def name_for(source, kind):
    """What the graphic made from this file will be called: after the file. A graphic that is there already by that name keeps its own capitals,
    so that cards still find it once it has been replaced."""
    name = re.sub(r"[@|\]\[]", "_", base(Path(source).name)).strip() or "picture"
    name = next((base(m) for kd in SIZE for m in made(kd) if base(m).lower() == name.lower()), name)
    return f"{name} ({kind}).png"


def save(source, name, art):
    """Put a made graphic in the graphics folder under this name, with a copy of the picture it was made from. Both replace what was there by that name.
    source: that picture's file."""
    folder = paths.GRAPHICS; folder.mkdir(parents=True, exist_ok=True); source = Path(source); copy = folder / (base(name) + source.suffix)
    if not (copy.exists() and copy.samefile(source)): shutil.copy2(source, copy)      # it can be picked from the graphics folder itself
    for f in originals(base(name)):
        if not f.samefile(copy): f.unlink()             # the one before was another kind of file, such as a .jpg
    art.save(folder / name)


def delete(name):
    """And the picture it was made from, if nothing else is."""
    (paths.GRAPHICS / name).unlink()
    if not any(base(m).lower() == base(name).lower() for kd in SIZE for m in made(kd)):
        for f in originals(base(name)): f.unlink()

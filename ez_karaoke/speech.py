"""The speech models that hear when every word is sung. The user downloads them; torchaudio looks for them in the same place."""
import os, urllib.request

from . import paths
from .paths import AGENT
from .work import Stopped

SPEECH_MODELS = {"MMS_FA": dict(url="https://dl.fbaipublicfiles.com/mms/torchaudio/ctc_alignment_mling_uroman/model.pt", file="model.pt", size="1.2 GB")}


def folder():
    """Where the speech models are: in the Data Directory, the way torchaudio wants it."""
    return paths.MODELS / "hub" / "checkpoints"


def downloaded(name):
    """Is this speech model on this computer? A download that broke off doesn't count: the file only gets its name once all of it is there."""
    return (folder() / SPEECH_MODELS[name]["file"]).exists()


def download(name, tell, stop):
    """tell(percent) is called as it goes. stop: an Event that ends it early. Nothing is kept until all of it is there."""
    model = SPEECH_MODELS[name]; file = folder() / model["file"]; part = file.with_name(file.name + ".part"); file.parent.mkdir(parents=True, exist_ok=True)
    try:
        with urllib.request.urlopen(urllib.request.Request(model["url"], headers={"User-Agent": AGENT}), timeout=30) as r, open(part, "wb") as f:
            whole, got = int(r.headers["Content-Length"]), 0
            while piece := r.read(1 << 20):
                if stop.is_set(): raise KeyboardInterrupt
                f.write(piece); got += len(piece); tell(100 * got // whole)
        if got != whole: raise Stopped("The download broke off. Try again.")
        os.replace(part, file)
    except OSError as e: raise Stopped(f"The speech model cannot be downloaded: {e}")
    finally: part.unlink(missing_ok=True)

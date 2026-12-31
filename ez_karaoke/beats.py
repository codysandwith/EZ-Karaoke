"""Find the beats in a song. Usage: beats.py AUDIO OUT.json   (runs in the word-timing .venv)"""
import json, sys
import numpy as np, soundfile as sf, torch, torchaudio

RATE, HOP = 22050, 256
x, sr = sf.read(sys.argv[1], dtype="float32", always_2d=True)
x = torchaudio.functional.resample(torch.from_numpy(x.mean(1)), sr, RATE)
mel = torchaudio.transforms.MelSpectrogram(RATE, 1024, hop_length=HOP, n_mels=64, power=1.0)(x)
db = torch.log1p(100 * mel / mel.max()).numpy()
fps = RATE / HOP
hit = np.maximum(np.diff(db, axis=1, prepend=db[:, :1]), 0).mean(0)         # how much new sound starts, per frame
w = int(fps) | 1
# only what stands out above the average of the second around it counts as a hit
hit = np.maximum(hit - np.convolve(hit, np.ones(w) / w, "same"), 0)
hit = np.convolve(hit, np.hanning(7) / np.hanning(7).sum(), "same"); hit /= hit.std()

# Tempo: the spacing at which hits best line up with later hits, also 2 and 4 beats on; mild preference for ~110 bpm
n = len(hit); f = np.fft.rfft(hit - hit.mean(), 2 * n)
# how well the hits match themselves each number of frames later (autocorrelation), divided by the frames there are to compare
ac = np.fft.irfft(abs(f) ** 2)[:n] / np.arange(n, 0, -1)
bpm = np.arange(60, 180, 0.1); lag = 60 * fps / bpm
at = lambda k: np.interp(lag * k, np.arange(n), ac)
strength = (at(1) + at(2) + at(4)) * np.exp(-0.5 * (np.log2(bpm / 110) / 0.8) ** 2)
i = int(strength.argmax()); period = lag[i]

# Beats: the evenly spaced path through the strongest hits; it can follow small drifts
score, prev = hit.copy(), np.full(n, -1)
gaps = np.arange(round(period * 0.7), round(period * 1.4) + 1)
cost = -400 * np.log(gaps / period) ** 2
for t in range(gaps[0], n):
    ok = gaps <= t
    c = score[t - gaps[ok]] + cost[ok]; k = int(c.argmax())
    if c[k] > 0:
        score[t] += c[k]; prev[t] = t - gaps[ok][k]
t = int(n - period + score[-int(period):].argmax()); beats = []
while t >= 0:
    beats.append(t / fps); t = int(prev[t])
beats = beats[::-1]

# Most recorded music keeps one steady tempo. If this song does, use an even grid: the path above can slip
# half a beat in quiet stretches. Steady means the hits keep the same place in the beat all through the song.
sec = np.arange(n) / fps
around = period / fps * np.linspace(0.985, 1.015, 1201)
# each hit is an arrow that turns once a beat: at the right beat length they point the same way and their sum is longest
even = float(around[np.argmax([abs((hit * np.exp(-2j * np.pi * sec / q)).sum()) for q in around])])
turn = hit * np.exp(-2j * np.pi * sec / even)
phase = -np.angle(turn.sum()) / (2 * np.pi)
parts = [-np.angle(turn[(sec >= a) & (sec < a + 20)].sum()) / (2 * np.pi) for a in np.arange(0, sec[-1] - 10, 20)]
# how far each 20 s part is from the whole song in where its hits fall in the beat, counted the short way around: 0.9 of a beat off is 0.1
off = [abs((q - phase + 0.5) % 1 - 0.5) for q in parts]
steady = np.mean(np.array(off) < 0.1) >= 0.7
if steady:
    beats = [float(b) for b in np.arange(phase % 1, sec[-1] / even) * even]
top = [j for j in range(1, len(bpm) - 1) if strength[j] > strength[j - 1] and strength[j] >= strength[j + 1]]
top.sort(key=lambda j: -strength[j])
json.dump({"bpm": 60 / even if steady else float(bpm[i]), "steady": bool(steady), "beats": beats}, open(sys.argv[2], "w"))
print(f"   {60 / even:.1f} bpm, steady" if steady else f"   about {bpm[i]:.1f} bpm, but it drifts; following the beats one by one",
      f"({np.mean(np.array(off) < 0.1):.0%} of the song agrees)")

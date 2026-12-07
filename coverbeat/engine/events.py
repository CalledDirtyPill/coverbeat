"""Festival-EDM event detection: kicks, build-ups, drops, vocal chops and tongue-roll density.

Everything is derived from the audio only (no lyric data), cached by audio hash, and exposed
as pure functions of time so a preview rendered from any start matches a full render.
"""
import bisect
import json
import math
import subprocess
from pathlib import Path
import numpy as np
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.signal import butter, find_peaks, sosfiltfilt

EVENTS_VERSION = 3
SR = 16000

def _decode(path):
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(SR), '-f', 'f32le', 'pipe:1'])
    return np.frombuffer(data, dtype='<f4')

def _band(power, freqs, lo, hi):
    index = np.flatnonzero((freqs >= lo) & (freqs < hi))
    return np.sqrt(np.mean(power[:, index] ** 2, axis=1))

def _norm(x, percentile=96):
    return np.clip(x / max(float(np.percentile(x, percentile)), 1e-6), 0, 1.5)

def _peaks(signal, fps, height, distance, prominence):
    flux = np.maximum(np.diff(np.log1p(signal * 8), prepend=np.log1p(signal[:1] * 8)), 0)
    base = median_filter(flux, size=max(3, int(fps * .7) // 2 * 2 + 1))
    novelty = np.maximum(flux - base * 1.1, 0)
    novelty /= max(float(np.percentile(novelty, 98)), 1e-6)
    idx, _ = find_peaks(novelty, height=height, distance=max(1, int(fps * distance)), prominence=prominence)
    return idx, np.clip(novelty[idx], 0, 1.4)

def detect(path, fps, cache_dir, file_hash):
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f'events_v{EVENTS_VERSION}_{fps}_{file_hash[:24]}.json'
    if target.exists():
        record = json.loads(target.read_text(encoding='utf-8'))
        if record.get('audio_sha256') == file_hash:
            print('events: cached', flush=True)
            return record
    samples = _decode(path)
    total = len(samples) / SR
    count = int(math.ceil(total * fps)) + 1
    win = 1024
    centers = (np.arange(count) * SR / fps).astype(np.int64)
    padded = np.pad(samples, (win // 2, win))
    frames = np.stack([padded[c:c + win] for c in centers])
    power = np.abs(np.fft.rfft(frames * np.hanning(win), axis=1)).astype(np.float32)
    freqs = np.fft.rfftfreq(win, 1 / SR)

    low = _norm(_band(power, freqs, 40, 140))
    vocal = _norm(_band(power, freqs, 900, 3800))
    envelope = uniform_filter1d(low, size=max(3, int(fps * .25)))

    kick_i, kick_s = _peaks(low, fps, .22, .2, .12)
    kick_i, kick_s = zip(*[(i, s) for i, s in zip(kick_i, kick_s) if envelope[i] > .22]) if len(kick_i) else ((), ())

    # Drops: the first kick after a bass-poor passage that then sustains a kick pattern.
    # The bass-poor passage before it is the build-up.
    drops, builds = [], []
    quiet = int(fps * 2.2)
    for ki, kt in zip(kick_i, kick_s):
        if drops and ki - drops[-1] < fps * 6:
            continue
        if ki < quiet:
            continue
        before = envelope[max(0, ki - quiet - int(fps * .3)):ki - int(fps * .2)].mean()
        follow = sum(1 for k in kick_i if ki <= k <= ki + fps * 1.6)
        if before < .2 and follow >= 4:
            drops.append(int(ki))
    for d in drops:
        # The smoothed envelope rises a few frames before the kick: find the quiet floor first, then walk back through it.
        start = d
        for _ in range(int(fps * .6)):
            if start > 0 and envelope[start] >= .25:
                start -= 1
        while start > 0 and envelope[start - 1] < .25 and d - start < fps * 18:
            start -= 1
        builds.append(start if (d - start) / fps >= 1.2 else d)

    # Vocal-band attacks that are not kick transients: shouts, chops and scat starts.
    chop_i, chop_s = _peaks(vocal, fps, .8, .4, .3)
    kick_set = set(kick_i)
    keep = [(i, s) for i, s in zip(chop_i, chop_s)
            if not any(abs(i - k) <= 1 for k in kick_set) and vocal[i] > .35]
    chops = [(int(i), float(s)) for i, s in keep]

    # Tongue-roll: 18-45 Hz amplitude modulation of voiced mid-band energy.
    sos = butter(4, [350, 3200], btype='band', fs=SR, output='sos')
    voiced = np.abs(sosfiltfilt(sos, samples))
    step = SR // 400
    env400 = voiced[:len(voiced) // step * step].reshape(-1, step).mean(axis=1)
    lp = butter(3, 70, btype='low', fs=400, output='sos')
    env400 = sosfiltfilt(lp, env400)
    win_e = 128  # 0.32 s
    trill = np.zeros(count, np.float32)
    hann = np.hanning(win_e)
    fe = np.fft.rfftfreq(win_e, 1 / 400)
    mod_band = (fe >= 20) & (fe <= 38)
    slow_band = (fe >= 1.5) & (fe < 14)
    level_ref = max(float(np.percentile(env400, 90)), 1e-6)
    for f in range(count):
        c = int(f / fps * 400)
        seg = env400[max(0, c - win_e // 2):c + win_e // 2]
        if len(seg) < win_e:
            continue
        mean = seg.mean()
        if mean < .22 * level_ref:
            continue
        spec = np.abs(np.fft.rfft((seg - mean) * hann))
        mod, slow = spec[mod_band].sum(), spec[slow_band].sum() + 1e-9
        trill[f] = (mod / (mod + slow)) * (mean / (mean + .25 * level_ref))
    trill = uniform_filter1d(trill, size=3)
    lo_t, hi_t = np.percentile(trill[trill > 0], [88, 99]) if (trill > 0).any() else (0, 1)
    trill = np.clip((trill - lo_t) / max(hi_t - lo_t, 1e-6), 0, 1).astype(np.float32)

    record = {
        'audio_sha256': file_hash, 'version': EVENTS_VERSION, 'fps': fps, 'duration': total,
        'kicks': [[round(i / fps, 4), round(float(s), 3)] for i, s in zip(kick_i, kick_s)],
        'drops': [round(d / fps, 4) for d in drops],
        'builds': [round(b / fps, 4) for b in builds],
        'chops': [[round(i / fps, 4), round(s, 3)] for i, s in chops],
        'trill': [round(float(v), 3) for v in trill],
        'bass_envelope': [round(float(v), 3) for v in envelope],
    }
    target.write_text(json.dumps(record), encoding='utf-8')
    print(f'events: {len(kick_i)} kicks, {len(drops)} drops, {len(chops)} vocal accents', flush=True)
    return record

class Timeline:
    """Pure-function view of the detected events at any time."""
    def __init__(self, record):
        self.fps = record['fps']
        self.kick_t = [k[0] for k in record['kicks']]
        self.kick_s = [k[1] for k in record['kicks']]
        self.drops, self.builds = record['drops'], record['builds']
        self.chop_t = [c[0] for c in record['chops']]
        self.chop_s = [c[1] for c in record['chops']]
        self.trill = np.asarray(record['trill'], np.float32)
        self.bass = np.asarray(record['bass_envelope'], np.float32)

    def _recent(self, times, strengths, t, count, horizon):
        hi = bisect.bisect_right(times, t)
        picked = [(t - times[i], strengths[i], i) for i in range(max(0, hi - count), hi) if t - times[i] <= horizon]
        picked.reverse()
        return picked

    def at(self, t):
        frame = min(max(int(round(t * self.fps)), 0), len(self.trill) - 1)
        di = bisect.bisect_right(self.drops, t) - 1
        drop_age = t - self.drops[di] if di >= 0 else 99.0
        drop_index = di
        # Build-up progress toward the next drop, 0 outside a build.
        build, countdown = 0.0, 99.0
        ni = bisect.bisect_right(self.drops, t)
        if ni < len(self.drops):
            start = self.builds[ni]
            if start < self.drops[ni] and start <= t:
                build = (t - start) / (self.drops[ni] - start)
                countdown = self.drops[ni] - t
        return {
            'kicks': self._recent(self.kick_t, self.kick_s, t, 8, 1.2),
            'chops': self._recent(self.chop_t, self.chop_s, t, 5, .5),
            'drop_age': drop_age, 'drop_index': drop_index, 'build': build, 'countdown': countdown,
            'trill': float(self.trill[frame]), 'bass_env': float(self.bass[frame]),
        }

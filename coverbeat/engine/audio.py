"""Content-addressed audio features, shared by every visual template."""
import hashlib
import json
import math
import subprocess
from pathlib import Path
import numpy as np
from scipy.ndimage import median_filter
from scipy.signal import find_peaks

ANALYSIS_VERSION = 1

def file_hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()

def probe(path):
    return json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json',
        str(path)], text=True, encoding='utf-8'))

def windows(samples, centers, size):
    """One analysis window around each centre. The last ones may reach past the end of the song: pad with silence."""
    after = max(size, int(centers[-1]) + size - size // 2 - len(samples))
    padded = np.pad(samples, (size // 2, after))
    return np.stack([padded[c:c + size] for c in centers])

def analyze(path, fps, cache_dir):
    fingerprint = file_hash(path)
    key = f'v{ANALYSIS_VERSION}_{fps}_{fingerprint[:24]}'
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / (key + '.npz')
    if target.exists():
        with np.load(target, allow_pickle=False) as cached:
            result = {k: cached[k] for k in cached.files}
        if str(result['audio_sha256']) == fingerprint:
            print('audio analysis: cached', flush=True)
            return result
    info = probe(path)
    total = float(info['format']['duration'])
    data = subprocess.check_output([
        'ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', '16000',
        '-f', 'f32le', 'pipe:1'])
    samples = np.frombuffer(data, dtype='<f4')
    window_size = 2048
    count = int(math.ceil(total * fps)) + 1
    centers = (np.arange(count) * 16000 / fps).astype(np.int64)
    frames = windows(samples, centers, window_size)
    powers = np.abs(np.fft.rfft(frames * np.hanning(window_size), axis=1)).astype(np.float32)
    frequencies = np.fft.rfftfreq(window_size, 1 / 16000)
    edges = np.geomspace(45, 7600, 73)
    bands = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        selected = np.flatnonzero((frequencies >= lo) & (frequencies < hi))
        if not len(selected):
            selected = np.array([np.argmin(abs(frequencies - (lo + hi) / 2))])
        bands.append(np.sqrt(np.mean(powers[:, selected] ** 2, axis=1)))
    bands = np.stack(bands, axis=1)
    normalized = np.clip(bands / np.maximum(np.percentile(bands, 98, axis=0), 1e-5), 0, 1) ** .65
    spectrum = np.empty_like(normalized)
    previous = np.zeros(72)
    for i, current in enumerate(normalized):
        previous = np.where(current > previous, .7 * current + .3 * previous, .24 * current + .76 * previous)
        spectrum[i] = previous
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    rms = np.clip(rms / max(float(np.percentile(rms, 97)), 1e-5), 0, 1)
    # Spectral flux emphasizes new attacks, rather than triggering continuously on loud notes.
    compressed = np.log1p(powers)
    positive_flux = np.maximum(np.diff(compressed, axis=0, prepend=compressed[:1]), 0)
    low = (frequencies >= 45) & (frequencies <= 240)
    all_music = (frequencies >= 45) & (frequencies <= 7000)
    flux = .7 * positive_flux[:, low].mean(axis=1) + .3 * positive_flux[:, all_music].mean(axis=1)
    baseline = median_filter(flux, size=max(3, int(fps * .8) // 2 * 2 + 1))
    novelty = np.maximum(flux - baseline * 1.15, 0)
    novelty /= max(float(np.percentile(novelty, 97)), 1e-5)
    peak_indices, _ = find_peaks(novelty, height=.26, distance=max(1, int(fps * .14)), prominence=.15)
    attack = np.zeros(count, dtype=np.float32)
    attack[peak_indices] = np.clip(novelty[peak_indices], 0, 1)
    hit = np.zeros(count, dtype=np.float32)
    for i in range(count):
        hit[i] = max(attack[i], hit[i - 1] * math.exp(-1 / (fps * .13)) if i else 0)
    result = {
        'spectrum': spectrum.astype(np.float32), 'rms': rms.astype(np.float32),
        'bass': spectrum[:, :18].mean(axis=1).astype(np.float32),
        'mid': spectrum[:, 18:49].mean(axis=1).astype(np.float32),
        'high': spectrum[:, 49:].mean(axis=1).astype(np.float32),
        'attack': attack, 'hit': hit, 'duration': np.array(total),
        'audio_sha256': np.array(fingerprint), 'analysis_version': np.array(ANALYSIS_VERSION)
    }
    temporary = target.with_suffix('.tmp.npz')
    np.savez_compressed(temporary, **result)
    temporary.replace(target)
    print(f'audio analysis: {len(peak_indices)} onsets', flush=True)
    return result

def features_at(data, time, fps):
    index = min(max(int(round(time * fps)), 0), len(data['rms']) - 1)
    return {key: data[key][index] for key in ['spectrum', 'rms', 'bass', 'mid', 'high', 'attack', 'hit']}

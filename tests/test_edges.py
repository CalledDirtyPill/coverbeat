"""Quick checks that need no GPU:  python tests/test_edges.py"""
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from coverbeat.engine.audio import analyze, file_hash  # noqa: E402
from coverbeat.engine.events import detect  # noqa: E402
from coverbeat.engine.gpu import fit_backdrop  # noqa: E402


def test_any_song_length():
    """The last analysis window may reach past the end of the song; that once crashed for some lengths."""
    with tempfile.TemporaryDirectory() as tmp:
        song = Path(tmp) / 'song.wav'
        for fps in (24, 25, 30, 60):
            for extra in (0, 1, 10, 300, 660):
                n = 16000 * 4 + extra
                beat = np.sin(np.arange(n) * .0314) * (np.arange(n) % 8000 < 1600)
                with wave.open(str(song), 'wb') as w:
                    w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
                    w.writeframes((beat * 20000).astype('<i2').tobytes())
                detect(song, fps, tmp, file_hash(song))
                analyze(song, fps, tmp)


def test_background_whole():
    """fit=whole keeps every corner of the picture; crop fills the frame."""
    picture = Image.new('RGB', (1500, 1000), (200, 200, 200))
    for x, y in ((0, 0), (1400, 0), (0, 900), (1400, 900)):
        picture.paste((255, 0, 0), (x, y, x + 100, y + 100))
    red = lambda im: int(((np.asarray(im)[..., 0] > 200) & (np.asarray(im)[..., 1] < 60)).sum())
    for size in ((1920, 1080), (1080, 1920)):
        whole, crop = (fit_backdrop(picture, size, {'fit': f}) for f in ('whole', 'crop'))
        assert whole.size == crop.size == size
        scale = min(size[0] * .92 / 1500, size[1] * .92 / 1000)
        assert abs(red(whole) / (4 * 100 * 100 * scale * scale) - 1) < .06, 'a corner is missing'
        assert red(crop) < red(whole) or size[0] > size[1]


if __name__ == '__main__':
    test_any_song_length()
    test_background_whole()
    print('passed')

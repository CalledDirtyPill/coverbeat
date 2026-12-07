"""Check a finished render against its source: length, frames, decodability and that the music is untouched."""
import json
import subprocess
from pathlib import Path
import numpy as np
from .engine.audio import probe


def _decode(path, rate=48000):
    data = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path), '-ac', '1', '-ar', str(rate), '-f', 'f32le', 'pipe:1'])
    return np.frombuffer(data, dtype='<f4')


def check(video, audio, sheet=None, frames=8, offset=0.0):
    info = probe(video)
    streams = {s['codec_type']: s for s in info['streams']}
    result = {'video': str(video), 'duration': float(info['format']['duration']),
              'source_duration': float(probe(audio)['format']['duration']),
              'width': streams['video']['width'], 'height': streams['video']['height'],
              'fps': streams['video']['r_frame_rate'], 'video_codec': streams['video']['codec_name'],
              'audio_codec': streams.get('audio', {}).get('codec_name')}
    a, b = _decode(audio), _decode(video)
    a = a[int(round(offset * 48000)):]
    n = min(len(a), len(b))
    result['rms_ratio'] = round(float(np.sqrt((b[:n] ** 2).mean() / max((a[:n] ** 2).mean(), 1e-12))), 4)
    windows = []
    step = max(1, n // 6)
    span = min(48000 * 8, n // 2)
    for start in range(0, max(1, n - span), step):
        x, y = a[start:start + span], b[start:start + span]
        if x.std() > 1e-4 and y.std() > 1e-4:
            windows.append(round(float(np.corrcoef(x, y)[0, 1]), 4))
    result['audio_correlation_min'] = min(windows) if windows else None
    result['duration_delta'] = round(result['duration'] - result['source_duration'], 3) if not offset and result['duration'] > 30 else 0.0
    result['ok'] = bool(result['audio_correlation_min'] and result['audio_correlation_min'] > .98
                        and abs(result['duration_delta']) < .1 and .97 < result['rms_ratio'] < 1.03)
    if sheet:
        times = np.linspace(result['duration'] * .04, result['duration'] * .96, frames)
        tiles = []
        folder = Path(sheet).parent
        folder.mkdir(parents=True, exist_ok=True)
        for k, t in enumerate(times):
            tile = folder / f'.frame_{k}.png'
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(video), '-frames:v', '1',
                            '-vf', 'scale=480:-1' if result['width'] > result['height'] else 'scale=240:-2', str(tile)], check=True)
            tiles.append(tile)
        half = (len(tiles) + 1) // 2
        args = []
        for tile in tiles:
            args += ['-i', str(tile)]
        graph = (f"{''.join(f'[{i}]' for i in range(half))}hstack={half}[a];"
                 f"{''.join(f'[{i}]' for i in range(half, len(tiles)))}hstack={len(tiles) - half}[b];[a][b]vstack")
        subprocess.run(['ffmpeg', '-v', 'error', '-y', *args, '-filter_complex', graph, str(sheet)], check=True)
        for tile in tiles:
            tile.unlink()
        result['contact_sheet'] = str(sheet)
        result['sheet_times'] = [round(float(t), 2) for t in times]
    return result


def main_check(video, project_file, sheet):
    project = json.loads(Path(project_file).read_text(encoding='utf-8-sig'))
    audio = (Path(project_file).parent / project['audio']).resolve()
    return check(video, audio, sheet)

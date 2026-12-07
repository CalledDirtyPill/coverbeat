"""Export the same lyric timing used in the video, relative to its clip start."""
from pathlib import Path


def timestamp(seconds, lrc=False):
    if lrc:
        ticks = round(seconds * 100)
        minutes, remainder = divmod(ticks, 6000)
        secs, centis = divmod(remainder, 100)
        return f'{minutes:02}:{secs:02}.{centis:02}'
    ticks = round(seconds * 1000)
    hours, remainder = divmod(ticks, 3600000)
    minutes, remainder = divmod(remainder, 60000)
    secs, millis = divmod(remainder, 1000)
    return f'{hours:02}:{minutes:02}:{secs:02},{millis:03}'


def write_subtitles(segments, prefix, start, duration):
    rows = []
    for seg in segments:
        left = max(seg['start'], start) - start
        right = min(seg['end'], start + duration) - start
        if right > left:
            rows.append((left, right, seg['text']))
    srt = '\n\n'.join(f'{i}\n{timestamp(a)} --> {timestamp(b)}\n{text}'
                       for i, (a, b, text) in enumerate(rows, 1)) + '\n'
    # Blank entries clear the line during instrumental gaps and after the last line.
    events = []
    for i, (a, b, text) in enumerate(rows):
        events.append(f'[{timestamp(a, True)}]{text}')
        if i == len(rows) - 1 or rows[i + 1][0] > b + .05:
            events.append(f'[{timestamp(b, True)}]')
    result = {}
    for extension, content in [('srt', srt), ('lrc', '\n'.join(events) + '\n')]:
        path = Path(prefix).with_name(Path(prefix).name + '.' + extension)
        path.write_text(content, encoding='utf-8-sig')
        result[extension] = str(path)
    return result

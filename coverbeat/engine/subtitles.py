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


def lrc_text(segments):
    """LRC of segments with start, end and text. Blank entries clear the line during gaps and after the last line."""
    events = []
    for i, seg in enumerate(segments):
        events.append(f'[{timestamp(seg["start"], True)}]{seg["text"]}')
        if i == len(segments) - 1 or segments[i + 1]['start'] > seg['end'] + .05:
            events.append(f'[{timestamp(seg["end"], True)}]')
    return '\n'.join(events) + '\n'


def write_subtitles(segments, prefix, start, duration):
    rows = []
    for seg in segments:
        left = max(seg['start'], start) - start
        right = min(seg['end'], start + duration) - start
        if right > left:
            rows.append((left, right, seg['text']))
    srt = '\n\n'.join(f'{i}\n{timestamp(a)} --> {timestamp(b)}\n{text}'
                       for i, (a, b, text) in enumerate(rows, 1)) + '\n'
    lrc = lrc_text([{'start': a, 'end': b, 'text': text} for a, b, text in rows])
    result = {}
    for extension, content in [('srt', srt), ('lrc', lrc)]:
        path = Path(prefix).with_name(Path(prefix).name + '.' + extension)
        path.write_text(content, encoding='utf-8-sig')
        result[extension] = str(path)
    return result

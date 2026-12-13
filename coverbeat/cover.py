"""Every template shows the cover as a square. A cover of another shape is made square in the way the person chose:
whole (the rest filled with a blurred enlargement of it), cropped, or squashed. The cover file itself is never changed."""
import hashlib
from pathlib import Path
from PIL import Image, ImageFilter, ImageOps

FITS = ('whole', 'crop', 'squash')
LABELS = {'zh': {'whole': '完整显示（空出的地方用模糊的封面补上）', 'crop': '裁成正方形（切掉一部分）', 'squash': '压成正方形（会变形）'},
          'en': {'whole': 'whole (the gaps filled with a blurred copy)', 'crop': 'cropped to a square', 'squash': 'squashed into a square (distorted)'}}
LARGEST = 2048


def is_square(width, height):
    return abs(width - height) <= .03 * max(width, height)


def make_square(image, fit='whole', position=(.5, .5)):
    image = ImageOps.exif_transpose(image).convert('RGB')
    w, h = image.size
    if fit not in FITS:
        raise ValueError(f'cover fit must be one of {", ".join(FITS)}, not {fit!r}')
    if fit == 'crop':
        side = min(w, h, LARGEST)
        return ImageOps.fit(image, (side, side), Image.LANCZOS, centering=tuple(position))
    side = min(max(w, h), LARGEST)
    if fit == 'squash':
        return image.resize((side, side), Image.LANCZOS)
    fill = ImageOps.fit(image, (side, side), Image.LANCZOS).filter(ImageFilter.GaussianBlur(side / 28))
    fill = fill.point(lambda v: round(v * .65))
    whole = ImageOps.contain(image, (side, side), Image.LANCZOS)
    x, y = position
    fill.paste(whole, (round((side - whole.width) * x), round((side - whole.height) * y)))
    return fill


def prepared(cover, choice, folder):
    """The square picture the templates get: the cover itself when it is square, otherwise a file made once in `folder`."""
    cover = Path(cover)
    choice = choice or {}
    with Image.open(cover) as image:
        w, h = image.size
        turned = image.getexif().get(0x0112, 1) not in (1, None)
    fit = choice.get('fit', 'whole')
    if is_square(w, h) and not turned:
        return cover
    if is_square(w, h):
        fit = 'squash'                                # only turned the right way up
    stat = cover.stat()
    key = hashlib.sha256(f'{cover.resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{fit}|{choice.get("position")}'.encode()).hexdigest()[:12]
    target = Path(folder) / f'cover_{fit}_{key}.png'
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        for old in target.parent.glob('cover_*.png'):
            old.unlink()
        with Image.open(cover) as image:
            make_square(image, fit, choice.get('position', (.5, .5))).save(target)
    return target


def question(project_id, width, height, language='en'):
    """What to ask when the cover is not square: the agent must not decide this, nor change the picture itself."""
    zh = language.startswith('zh')
    labels = LABELS['zh' if zh else 'en']
    text = (f'你的封面是 {width}×{height}，不是正方形，但视频里封面是方的。想怎么处理？我先给你看三种效果的对比图。' if zh else
            f'Your cover is {width}x{height}, not square, but the video shows it as a square. How should it be made square? Here is a picture of the three ways.')
    return {'when': 'now, before choosing a template', 'first': f'coverbeat cover {project_id} --preview --json  (send the person the picture it makes)',
            'question': text, 'answers': {labels[f]: f'coverbeat cover {project_id} --fit {f}' for f in FITS},
            'until_then': 'whole', 'never': 'do not resize, crop or edit the cover file yourself'}

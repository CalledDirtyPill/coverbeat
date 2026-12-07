"""coverbeat: music videos from one cover image, a song and its lyrics."""
__version__ = "0.3.0"
PAGE = 'https://github.com/CalledDirtyPill/coverbeat'


def pip_command(extra=''):
    return f'pip install "coverbeat[{extra}]"' if extra else 'pip install coverbeat'

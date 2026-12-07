"""coverbeat: music videos from one cover image, a song and its lyrics."""
__version__ = "0.3.0"
PAGE = 'https://github.com/CalledDirtyPill/coverbeat'
SOURCE = PAGE + '/archive/refs/heads/main.zip'          # pip installs this without git


def pip_command(extra=''):
    return f'pip install "coverbeat[{extra}] @ {SOURCE}"' if extra else f'pip install {SOURCE}'

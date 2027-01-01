"""Claude Code and Codex review each other's GitHub issues and pull requests."""


class Stop(Exception):
    """Something the user has to sort out. The message says what."""

"""Shared interactive-prompt primitives for ``framework`` subcommands.

Two responsibilities:

1. Decide whether to prompt at all — only when stdin is a TTY *and* the
   caller hasn't passed ``--non-interactive`` / ``-y``. CI runs, piped
   input, and explicitly-flagged calls all skip prompts and fall back
   to the caller's default behaviour.

2. Run the collision prompt — list the colliding files, ask for a
   choice (keep / overwrite / abort), and re-prompt on invalid input.

Application modules call ``decide_collision_action()`` and react to the
returned :class:`CollisionAction`. They never call ``input()`` directly,
so unit tests can drive the decision via the ``read_input`` parameter.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from enum import StrEnum


class CollisionAction(StrEnum):
    KEEP = "keep"
    OVERWRITE = "overwrite"
    ABORT = "abort"


def is_interactive_session(non_interactive: bool) -> bool:
    """True iff prompts should be shown.

    Returns False when:
    - The caller passed ``--non-interactive`` / ``-y``
    - stdin is not a TTY (CI, piped input, redirected file)
    """
    if non_interactive:
        return False
    try:
        return sys.stdin.isatty()
    except (AttributeError, ValueError):
        # Some sandboxed environments raise on isatty(); treat as non-TTY.
        return False


def decide_collision_action(
    *,
    collisions: list[str],
    non_interactive: bool,
    force: bool,
    write: Callable[[str], None] = print,
    read_input: Callable[[str], str] | None = None,
) -> CollisionAction:
    """Choose how to handle pre-existing files.

    The caller passes the list of relative paths that would collide, the
    flag values, and (for tests) a substitute ``read_input``. Behaviour:

    - ``force=True`` always returns OVERWRITE (no prompt; flag is the
      explicit user intent)
    - non-interactive session returns KEEP (the legacy silent-skip
      default; preserves backward compatibility for CI callers)
    - interactive session prompts; default on bare-Enter is KEEP so a
      user who panics and just hits return doesn't overwrite anything
    """
    if force:
        return CollisionAction.OVERWRITE
    if not is_interactive_session(non_interactive):
        return CollisionAction.KEEP

    reader = read_input if read_input is not None else input

    write(f"  {len(collisions)} file(s) already exist and would be skipped:")
    # Show the first 10 to avoid drowning the prompt; users can re-run
    # with --dry-run if they want the full list.
    for path in collisions[:10]:
        write(f"    - {path}")
    if len(collisions) > 10:
        write(f"    ... and {len(collisions) - 10} more")

    while True:
        raw = reader("  [k]eep existing (default) / [o]verwrite all / [a]bort: ").strip().lower()
        if raw in ("", "k", "keep"):
            return CollisionAction.KEEP
        if raw in ("o", "overwrite"):
            return CollisionAction.OVERWRITE
        if raw in ("a", "abort"):
            return CollisionAction.ABORT
        write(f"  Unrecognised choice {raw!r}; please answer k, o, or a.")

"""Tsun Language Decks Manager – Tools > Tsun Language Decks Manager…

Cleans the contents of the Chinese CC-CEDICT notes into one simple structure and
installs a new card layout (same fields, same card types, so no full sync).
Review history, due dates and your own notes are never touched.
"""

try:
    from aqt import mw
except ImportError:  # imported outside Anki (tests)
    mw = None

if mw is not None:
    from . import ui  # noqa: F401  (adds the Tools menu entry)
    from aqt import gui_hooks

    def _ensure_hint_mask() -> None:
        """Hints never show the answer, also in notes made before that rule (card template only)."""
        try:
            import os
            from . import runner
            runner.ensure_layout(mw.col, os.path.join(os.path.dirname(__file__), "user_files"))
            runner.ensure_hint_mask(mw.col)
        except Exception:
            pass

    gui_hooks.profile_did_open.append(_ensure_hint_mask)

#!/usr/bin/env python3
# -----------------------------------------------------------------------------
# Project : GK-995W Studio
# Author  : Daniyal Tariq
# Year    : 2026
# Desc    : Control software for the Xtrike Me GK-995W (Wired / 2.4GHz / BT)
# -----------------------------------------------------------------------------

"""Entry point for GK-995W Studio."""

from __future__ import annotations

import sys
import traceback

from app import GK995WStudioApp, setup_logger


def main() -> None:
    logger = setup_logger()

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.error(
            "Uncaught exception:\n%s",
            "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
        )

    sys.excepthook = _handle_exception

    start_minimized = "--minimized" in sys.argv
    app = GK995WStudioApp(
        auto_refresh=True,
        enable_tray=True,
        enable_hooks=True,
        start_minimized=start_minimized,
    )
    app.mainloop()


if __name__ == "__main__":
    main()

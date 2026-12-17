"""Carbon Chain entry point shared by desktop (`python main.py`) and web (pygbag).

Keep this file ASCII-only: pygbag reads it with the system locale encoding.
The PEP 723 block below tells pygbag to pip-install pygame-ce in the browser.
"""

# /// script
# requires-python = ">=3.12"
# dependencies = ["pygame-ce"]
# ///

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.modules.app import App  # noqa: E402


async def main() -> int:
    app = App()
    try:
        await app.run_async()
    finally:
        app.close()
    return 0


asyncio.run(main())

"""Single STDIO entry for the independent offline review module."""

import sys

sys.dont_write_bytecode = True
import asyncio  # noqa: E402
from src.service import main  # noqa: E402

if __name__ == "__main__":
    asyncio.run(main())

"""Allow running Typspeed with ``python -m typspeed``."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

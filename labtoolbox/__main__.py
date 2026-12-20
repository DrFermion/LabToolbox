"""Use the same parser for ``python -m labtoolbox`` and the installed script."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

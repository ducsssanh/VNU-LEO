"""Allow `python -m vnu_leo` invocation."""

from vnu_leo.cli import main
import sys

if __name__ == "__main__":
    sys.exit(main())

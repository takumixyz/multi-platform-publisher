"""Entry point: `fama` / `multi-platform-publisher` / `python -m publisher`.

The full agent-friendly CLI lives in publisher.cli (see docs/cli.md);
`serve` remains the default when no subcommand is given.
"""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())

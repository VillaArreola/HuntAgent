"""Lanzador grafico del agente de caza, sin ventana de terminal."""

from __future__ import annotations

import sys

from hunt_agent import main


if __name__ == "__main__":
    if len(sys.argv) == 1:
        sys.argv.extend(["--live", "--fast"])
    raise SystemExit(main())

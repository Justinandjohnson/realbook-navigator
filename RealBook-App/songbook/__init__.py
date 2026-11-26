"""Songbook - a bar-gridded chart model and the `irealb://` codec.

`model`   the frozen chart/bar/cell shape
`irealcodec`  read and write the iReal Pro chart format
`store`   the per-user chart store (app data directory, never inside Library/)
`grid`    the on-demand bar grid for the app's own scanned tunes
"""
from . import model, irealcodec, store, grid  # noqa: F401

__all__ = ["model", "irealcodec", "store", "grid"]

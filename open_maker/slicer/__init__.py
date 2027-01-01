"""Anycubic Slicer Next, when it is on this computer: its printers and profiles, and beds that it prepares from a design.

``profiles.py`` reads what the slicer keeps in its folder and never writes there. ``project.py`` puts the
pieces of a design on beds, and ``prepare.py`` lets the slicer slice them, without its window and with a folder of ours for its data,
so that the one that is open is left alone. Nothing here starts a print.
"""

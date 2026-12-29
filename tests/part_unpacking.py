"""Packages with a wrong bit, and every kind of block: see part_damaged.py, which runs at the same time."""
import random

from part_damaged import unpacking


def run(certs):
    unpacking(certs, random.Random(7))

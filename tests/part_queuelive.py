"""The same as part_queue, where the unit's app manager takes the apps: no restart."""
import part_queue


def run(certs):
    part_queue.run(certs, True)

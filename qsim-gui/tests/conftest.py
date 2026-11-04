"""Keep cyclic Qt object cleanup on the GUI test thread."""

import gc
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True)
def collect_gui_cycles_on_test_thread() -> Iterator[None]:
    # Aer executes jobs on a worker. Automatic collection there can destroy
    # unreachable Qt widgets on that worker while the GUI thread waits for Aer.
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        gc.collect()
        if was_enabled:
            gc.enable()

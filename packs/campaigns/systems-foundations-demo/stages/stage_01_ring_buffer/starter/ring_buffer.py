"""Fixed-capacity ring buffer.

Implement the pointer logic described in the stage prompt. Indices must wrap
with modulo arithmetic; do not shift elements or use collections.deque.
"""


class RingBuffer:
    """A fixed-capacity FIFO buffer backed by a preallocated list."""

    def __init__(self, capacity: int):
        """Initialize an empty buffer.

        Raises:
            ValueError: if capacity is not a positive integer.
        """
        raise NotImplementedError

    def push(self, item):
        """Add item at the tail.

        Raises:
            OverflowError: if the buffer is full.
        """
        raise NotImplementedError

    def pop(self):
        """Remove and return the oldest item.

        Raises:
            IndexError: if the buffer is empty.
        """
        raise NotImplementedError

    def is_empty(self) -> bool:
        """Return True if no items are stored."""
        raise NotImplementedError

    def is_full(self) -> bool:
        """Return True if the buffer holds capacity items."""
        raise NotImplementedError

    def __len__(self) -> int:
        """Return the number of items currently stored."""
        raise NotImplementedError
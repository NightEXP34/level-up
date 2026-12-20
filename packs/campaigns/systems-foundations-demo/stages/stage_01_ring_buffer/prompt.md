# Task: Implement a Ring Buffer

Implement a fixed-capacity ring buffer in `ring_buffer.py`.

## Requirements

`RingBuffer(capacity)`:

- `capacity` must be a positive integer. Raise `ValueError` otherwise
  (including 0, negative values, and non-integers such as floats or strings).
- `push(item)`: append `item` at the tail. Raise `OverflowError` if the buffer
  is full.
- `pop()`: remove and return the oldest item (FIFO). Raise `IndexError` if the
  buffer is empty.
- `is_empty()`: return `True` when no items are stored.
- `is_full()`: return `True` when `capacity` items are stored.
- `__len__`: return the number of items currently stored, so `len(buf)` works.

## Rules

- Indices must wrap with modulo arithmetic; never shift list elements.
- The buffer must work correctly across multiple full cycles of wrap-around.
- Do not use `collections.deque` or any other ready-made buffer; implement the
  pointer logic yourself.

Run the tests in `tests/test_ring_buffer.py` to check your work.
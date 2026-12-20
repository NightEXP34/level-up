# Concept Card: Ring Buffers

A ring buffer (circular buffer) is a fixed-size array with two pointers:

- head: index of the oldest item, the next item to read.
- tail: index of the next free slot, where the next item is written.

Both pointers advance with modulo arithmetic: `tail = (tail + 1) % capacity`.
When tail reaches the end of the array it wraps back to index 0, so the array
behaves like a loop even though memory is contiguous.

## Why it matters

- Enqueue and dequeue are O(1): no shifting, no reallocation, no copying.
- Memory is bounded and allocated once at construction. This is why ring
  buffers appear in audio pipelines, network drivers, embedded systems, and
  log recorders, anywhere allocation latency or unbounded growth is a problem.

## The mental model

Picture a clock face with 8 hours. You write at the tail hand and read at the
head hand. After 12 you are back at 1. The buffer is "full" when the next
write would land on head; it is "empty" when head equals tail and no items
are stored.

## Cost comparison

Popping from index 0 of a Python list is O(n) because every remaining element
shifts down by one. A ring buffer never moves data; it only moves indices.
# Ground Truth: Ring Buffer Boss Gate

## Core Concepts Required

The learner's explanation must convey, in their own words, these ideas:

- A ring buffer allocates its backing storage once, at construction, at a fixed
  size. Push and pop move indices, not data, so there is no per-item heap
  allocation.
- Popping from index 0 of a dynamic array (e.g., `list.pop(0)`) is O(n) because
  every remaining element must shift down one position. The ring buffer avoids
  this shifting entirely: reads and writes are O(1) index updates.
- Valid analogies are acceptable (clock face, conveyor loop, rotating carousel)
  as long as the two mechanisms above come through: no repeated allocation, no
  element shifting.

## Red Flags / Common Misconceptions

- Claiming the ring buffer is faster because it uses "less memory" or "a smaller
  data structure". Memory size is not the point; allocation and shifting are.
- Claiming `list.pop(0)` is O(1) in Python. It is O(n).
- Claiming the ring buffer grows or resizes. It is fixed-capacity by definition.
- Confusing head and tail roles (e.g., saying items are written at head).
- Saying modulo arithmetic makes operations O(n) or "slower because of the %
  operator". Modulo is a constant-time index computation.

## Follow-Up Probe

If the answer is correct but shallow, ask: "What happens if the producer is
faster than the consumer and the buffer fills up? What are two ways a real
system can handle that?" (Expected: block the producer, or drop/shed items;
either answer shows understanding of backpressure.)
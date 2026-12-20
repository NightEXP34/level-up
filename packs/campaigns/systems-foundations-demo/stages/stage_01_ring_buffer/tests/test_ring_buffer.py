"""Tests for the RingBuffer implementation."""
import pytest

from ring_buffer import RingBuffer


def test_init_rejects_bad_capacity():
    for bad in (0, -1, -100, 2.5, "8", None):
        with pytest.raises(ValueError):
            RingBuffer(bad)


def test_new_buffer_is_empty_and_len_zero():
    buf = RingBuffer(4)
    assert buf.is_empty()
    assert not buf.is_full()
    assert len(buf) == 0


def test_push_pop_fifo_order():
    buf = RingBuffer(4)
    buf.push("a")
    buf.push("b")
    buf.push("c")
    assert buf.pop() == "a"
    assert buf.pop() == "b"
    assert buf.pop() == "c"
    assert buf.is_empty()


def test_len_tracks_items():
    buf = RingBuffer(3)
    buf.push(1)
    assert len(buf) == 1
    buf.push(2)
    buf.push(3)
    assert len(buf) == 3
    assert buf.is_full()
    buf.pop()
    assert len(buf) == 2
    assert not buf.is_full()


def test_full_raises_overflow():
    buf = RingBuffer(2)
    buf.push(1)
    buf.push(2)
    with pytest.raises(OverflowError):
        buf.push(3)


def test_empty_raises_index_error():
    buf = RingBuffer(2)
    with pytest.raises(IndexError):
        buf.pop()
    buf.push(1)
    buf.pop()
    with pytest.raises(IndexError):
        buf.pop()


def test_wraparound_multiple_cycles():
    buf = RingBuffer(4)
    for cycle in range(5):
        for value in range(cycle * 4, cycle * 4 + 4):
            buf.push(value)
        assert buf.is_full()
        for expected in range(cycle * 4, cycle * 4 + 4):
            assert buf.pop() == expected
        assert buf.is_empty()


def test_wraparound_interleaved_push_pop():
    buf = RingBuffer(3)
    buf.push(1)
    buf.push(2)
    assert buf.pop() == 1
    buf.push(3)
    buf.push(4)
    assert buf.is_full()
    assert buf.pop() == 2
    assert buf.pop() == 3
    assert buf.pop() == 4
    assert buf.is_empty()


def test_capacity_one():
    buf = RingBuffer(1)
    buf.push("x")
    assert buf.is_full()
    with pytest.raises(OverflowError):
        buf.push("y")
    assert buf.pop() == "x"
    assert buf.is_empty()
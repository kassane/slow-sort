#!/usr/bin/env python3
"""Generate the sort inputs into the data/ directory.

Writes three files (run with `make data` or `python3 generate.py`):

  data/evil-libstdc++-16.txt  quadratic-time input for libstdc++ std::sort (g++)
  data/evil-libc++-23.txt     quadratic-time input for libc++ 23 std::sort (clang++)
  data/random.txt             a random baseline

Each adversarial input makes the pinned standard-library std::sort run in
O(n^2) time while the comparator stays an honest strict weak order over
concrete strings; only the input is adversarial. See the per-generator notes
below for how each construction works.
"""
import os
import random
import string

DATA_DIR = "data"


# ===========================================================================
# Common
# ===========================================================================

def write_lines(name, lines):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, name), "w") as f:
        f.write("\n".join(lines))
        f.write("\n")


def steer(rank):
    """Two-char steering strings "ea", "eb", ...; monotonic in `rank` and all
    greater than "b", so they sort above the payload. Shared by both adversaries
    as their large steering / batch values."""
    i = rank - 1                           # larger rank -> lexicographically larger
    return chr(ord("e") + i // 26) + chr(ord("a") + i % 26)


def main():
    write_lines("evil-libstdc++-16.txt", gen_libstdcxx())
    write_lines("evil-libc++-23.txt", gen_libcxx())
    write_lines("random.txt", gen_random())


# ---------------------------------------------------------------------------
# libstdc++-16 : median-of-3 introsort adversary
# ---------------------------------------------------------------------------
# libstdc++ std::sort is introsort: median-of-3 quicksort that falls back to
# heapsort once the recursion depth exceeds depth_limit = 2*floor(log2(n)).
# Introsort caps the comparison *count* at O(n log n), so the only lever for
# time is comparison *cost* -- hence long strings. The plan (verified against a
# faithful simulation of libstdc++'s partition logic and against the real sort):
#
# Drive quicksort to its depth limit while leaving a clean heapsort payload, by
# peeling the two largest elements every partition:
#
#   * The pivot is the median of {a[first+1], a[mid], a[last-1]}. We keep first
#     pinned at 0 (the big block is always the left one, carried by the loop)
#     and shrink last by 2 each level. Two large "steering" elements sit at the
#     front (a[0], a[1]) and a run of R sorted large elements sits at the tail,
#     ordered so a[n-1] is the largest of the run, a[n-2] next, and so on.
#   * At every level the median-of-3 picks the current 3rd-largest value, and
#     the partition moves exactly the two largest to the right -- a clean peel
#     of 2. After depth_limit levels the depth hits 0 and introsort heapsorts
#     the surviving low block [0, n - 2*depth_limit).
#   * R is sized exactly: R = 2*depth_limit, so every steering element is peeled
#     and none is left loitering in the heap except the pivot slot (a large
#     value, which lands harmlessly at the root). Crucially NO element smaller
#     than the payload survives into the heap.
#
# The surviving block is the heapsort-slow payload: a bulk of "b" with two
# identical long "aaa...a" strings as its last two entries (the right-most
# leaves of the heap). They are the unique minimum, so sort_heap's down-sifts
# compare them against each other ~n times, each comparison costing O(LENGTH).
# Ordering: "aaa...a" (LENGTH) < "b" < "ea" < "eb" < ...
LIBSTDCXX_LINES = 2_499_000
LIBSTDCXX_LENGTH = 2_499_000   # length of the two identical long strings
LIBSTDCXX_LOG2 = 21            # floor(log2(LINES))


def gen_libstdcxx():
    n = LIBSTDCXX_LINES
    length = LIBSTDCXX_LENGTH

    depth_limit = 2 * LIBSTDCXX_LOG2
    R = 2 * depth_limit                    # exact peel budget: 2 per level
    T = R + 2                              # number of distinct steering values
    if n < R + 4:
        raise SystemExit("LIBSTDCXX_LINES too small for this construction")

    long_string = "a" * length
    a = [None] * n
    # Two largest at the front.
    a[0] = steer(T)
    a[1] = steer(T - 1)
    # Tail run: a[n-1] largest of the run, descending as the index decreases.
    for j in range(R):
        a[n - 1 - j] = steer(T - 2 - j)
    # Payload in the middle: bulk "b", with the two long strings as its last
    # two entries (right-most leaves of the surviving heap).
    mid_end = n - R
    for i in range(2, mid_end):
        a[i] = "b"
    a[mid_end - 2] = long_string
    a[mid_end - 1] = long_string
    return a


# ---------------------------------------------------------------------------
# libc++-23 : ninther introsort adversary (reverse construction)
# ---------------------------------------------------------------------------
# libc++'s std::sort is a pdqsort-flavored introsort: median-of-3 (len <= 128)
# or Tukey's ninther (len > 128) pivot, Hoare partition with equal elements on
# the right, an insertion-sort cutoff at 24, an "already partitioned" fast path,
# and a heapsort fallback once the recursion depth exceeds 2*floor(log2(n)).
# Again the comparison count is O(n log n), so the lever is comparison cost.
#
# Strategy: force the depth limit, then let the heapsort fallback run on the
# same bulk-"b"-plus-two-longs payload. Driving the ninther to the depth limit
# is the hard part, so we build the input *in reverse*, inverting one partition
# per level:
#
#   * Each batch is 9 EQUAL strings, all larger than everything added so far
#     (batches increase outward: payload < batch 1 < batch 2 < ...).
#   * Placed on the 9 ninther positions {0,1,2, h-1,h,h+1, L-3,L-2,L-1}, nine
#     equal values make every ninther sort3 a no-op, so the pivot is exactly the
#     batch value, and the partition peels all 9 to the right (1 pivot + 8),
#     leaving the smaller survivor on the left -- which libc++ recurses into.
#   * Because every batch element is equal and larger than the rest, Hoare
#     partitioning only compares elements to the pivot, never two payload
#     elements to each other. So the partition's permutation depends solely on
#     the batch-vs-smaller pattern, independent of the payload's values. We
#     compute that permutation once per level with markers and invert it, so the
#     forward partition reproduces the previous survivor exactly, and every
#     partition stays "not already partitioned" so the fast path never fires.
#
# After 2*floor(log2(n)) batches the depth hits 0 and the fallback heapsorts the
# payload. Ordering: "aaa...a" (LENGTH) < "b" < "ea" < "eb" < ...
LIBCXX_LINES = 2_499_000
LIBCXX_LENGTH = 2_499_000      # length of the two identical long strings
LIBCXX_LOG2 = 21               # floor(log2(LINES))

_LONG = -2                     # payload tokens: _LONG < _BULK < any batch (k >= 1)
_BULK = -1


def _ninther_positions(length):
    half = length // 2
    return [0, 1, 2, half - 1, half, half + 1, length - 3, length - 2, length - 1]


def _partition_equals_on_right(a, first, last):
    """libc++'s __partition_with_equals_on_right; returns the pivot position."""
    begin = first
    pivot = a[first]
    while True:
        first += 1
        if not a[first] < pivot:
            break
    if begin == first - 1:
        while first < last:
            last -= 1
            if a[last] < pivot:
                break
    else:
        while True:
            last -= 1
            if a[last] < pivot:
                break
    while first < last:
        a[first], a[last] = a[last], a[first]
        while True:
            first += 1
            if not a[first] < pivot:
                break
        while True:
            last -= 1
            if a[last] < pivot:
                break
    pivot_pos = first - 1
    if begin != pivot_pos:
        a[begin] = a[pivot_pos]
    a[pivot_pos] = pivot
    return pivot_pos


def _build(m, depth):
    # Payload: bulk "b" with the two long strings as the last two entries.
    survivors = [_BULK] * m
    survivors[m - 2] = _LONG
    survivors[m - 1] = _LONG
    for k in range(1, depth + 1):
        length = len(survivors) + 9
        positions = _ninther_positions(length)
        # Compute the partition's permutation with markers: the 9 batch slots
        # hold the largest marker, every other slot carries its own index.
        markers = list(range(length))
        for p in positions:
            markers[p] = length               # largest -> the pivot/batch value
        pivot_pos = _partition_equals_on_right(markers, 0, length)
        assert pivot_pos == length - 9, (k, length, pivot_pos)
        left_ids = markers[0:pivot_pos]        # ids landing left, in final order
        # Pre-partition array for this level: batch value on the ninther slots,
        # the previous survivor placed so the partition reproduces it on the left.
        a = [None] * length
        for p in positions:
            a[p] = k                           # batch k (increases outward)
        for j in range(pivot_pos):
            a[left_ids[j]] = survivors[j]
        survivors = a
    return survivors


def gen_libcxx():
    depth = 2 * LIBCXX_LOG2
    m = LIBCXX_LINES - 9 * depth
    if m < 24:
        raise SystemExit("LIBCXX_LINES too small for %d batches" % depth)
    tokens = _build(m, depth)

    long_string = "a" * LIBCXX_LENGTH

    def text(t):
        if t == _LONG:
            return long_string
        if t == _BULK:
            return "b"
        return steer(t)                        # batch k -> "ea", "eb", ... > "b"

    return [text(t) for t in tokens]


# ---------------------------------------------------------------------------
# random baseline : 1,666,666 lines of 5 random letters a-z (10 MB)
# ---------------------------------------------------------------------------
RANDOM_SEED = 12345
RANDOM_LINES = 1_666_666
RANDOM_LENGTH = 5


def gen_random():
    rng = random.Random(RANDOM_SEED)
    letters = string.ascii_lowercase
    return ["".join(rng.choices(letters, k=RANDOM_LENGTH)) for _ in range(RANDOM_LINES)]


# ===========================================================================
# Entry point
# ===========================================================================

if __name__ == "__main__":
    main()

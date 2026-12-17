#!/usr/bin/env python3
"""Generate the sort inputs into the data/ directory.

Writes three files, each exactly FILE_SIZE bytes (run with `make data`):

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
FILE_SIZE = 10_000_000          # bytes; exact size of every generated file (divisible by 8)
LOG2_N = 21                     # floor(log2(line count)); both adversaries land ~FILE_SIZE/4 lines


# ===========================================================================
# Common
# ===========================================================================

def write_lines(name, lines):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, name), "w") as f:
        f.write("\n".join(lines) + "\n")


def short_string(i):
    """Two-char strings "ea", "eb", ...; monotonic in `i` (0-based) and all
    greater than "b", so they sort above the payload. Shared by both adversaries
    as their large steering / batch values."""
    return chr(ord("e") + i // 26) + chr(ord("a") + i % 26)


def anti_heapsort(nbytes):
    """Return `nbytes` bytes of heapsort-slow payload: a bulk of "b" followed by
    two identical long "a...a" strings as the last two entries. The two longs are
    the unique minimum and start as the last two array slots (leaves); within the
    first couple of sort_heap pops they settle into adjacent sibling leaves -- at
    the left or right edge depending on whether the implementation's down-sift
    favors the left or right child among equal elements -- after which each
    down-sift compares the two longs against each other, ~(bulk size) times at
    O(length) per comparison. The byte budget is split evenly between the bulk
    (which sets the number of expensive comparisons) and the long length (their
    cost), maximizing the product. `nbytes` must be even."""
    assert nbytes % 2 == 0, "nbytes must be even"
    n_bulk = nbytes // 4
    rest = nbytes - 2 * n_bulk              # bytes for the two longs (even)
    long_string = "a" * (rest // 2 - 1)     # each long occupies len+1 bytes (newline)
    assert len(long_string) >= 1, "nbytes too small"
    return ["b"] * n_bulk + [long_string, long_string]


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
#     and shrink last by 2 each level. Two large "steering" values sit at the
#     front (a[0], a[1]) and a run of R sorted large values sits at the tail,
#     ordered so a[n-1] is the largest of the run, a[n-2] next, and so on.
#   * At every level the median-of-3 picks the current 3rd-largest value, and
#     the partition moves exactly the two largest to the right -- a clean peel
#     of 2. After depth_limit levels the depth hits 0 and introsort heapsorts
#     the surviving low block, which is the anti_heapsort payload.
#   * R is sized exactly: R = 2*depth_limit, so every steering value is peeled
#     and none is left loitering in the heap except the pivot slot (a large
#     value, which lands harmlessly at the root). Crucially NO value smaller
#     than the payload survives into the heap.
#
# Ordering: "aaa...a" < "b" < "ea" < "eb" < ...
def gen_libstdcxx():
    depth_limit = 2 * LOG2_N
    R = 2 * depth_limit                    # exact peel budget: 2 per level

    # The two largest steering values (R, R+1 are the top two of R+2 values).
    front = [short_string(R + 1), short_string(R)]
    # Tail run of R large steering values: short_string(0) .. short_string(R-1),
    # so a[n-1] is the largest and they descend inward -- peeling two per level.
    tail = [short_string(i) for i in range(R)]

    steering_bytes = sum(len(s) + 1 for s in front + tail)
    lines = front + anti_heapsort(FILE_SIZE - steering_bytes) + tail

    assert len(lines).bit_length() - 1 == LOG2_N, "line count outside LOG2_N range"
    return lines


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
# anti_heapsort payload. Driving the ninther to the depth limit is the hard
# part, so we build the input *in reverse*, inverting one partition per level:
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
# payload. Ordering: "aaa...a" < "b" < "ea" < "eb" < ...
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


def _build(payload, depth):
    """Reverse construction: starting from `payload` (the heapsort survivor),
    prepend `depth` batches of 9 equal strings, each batch larger and inverting
    one forward partition, so forward introsort peels them 9-at-a-time."""
    survivors = list(payload)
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
        batch = short_string(k - 1)            # batch k: increases outward, > "b"
        a = [None] * length
        for p in positions:
            a[p] = batch
        for j in range(pivot_pos):
            a[left_ids[j]] = survivors[j]
        survivors = a
    return survivors


def gen_libcxx():
    depth = 2 * LOG2_N
    steering_bytes = 9 * sum(len(short_string(i)) + 1 for i in range(depth))
    lines = _build(anti_heapsort(FILE_SIZE - steering_bytes), depth)

    assert len(lines).bit_length() - 1 == LOG2_N, "line count outside LOG2_N range"
    return lines


# ---------------------------------------------------------------------------
# random baseline : FILE_SIZE/8 lines of 7 random letters a-z
# ---------------------------------------------------------------------------
RANDOM_SEED = 12345
RANDOM_LENGTH = 7               # 7 letters + newline = 8 bytes/line, so FILE_SIZE/8 lines


def gen_random():
    n = FILE_SIZE // (RANDOM_LENGTH + 1)
    rng = random.Random(RANDOM_SEED)
    letters = string.ascii_lowercase
    return ["".join(rng.choices(letters, k=RANDOM_LENGTH)) for _ in range(n)]


# ===========================================================================
# Entry point
# ===========================================================================

if __name__ == "__main__":
    main()

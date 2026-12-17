#!/usr/bin/env python3
"""Generate a slow input for libc++ 23 std::sort (../c++/sort.cpp).

libc++'s std::sort is a pdqsort-flavored introsort: median-of-3 (len <= 128)
or Tukey's ninther (len > 128) pivot, Hoare partition with equal elements on
the right, an insertion-sort cutoff at 24, an "already partitioned" fast path,
and a heapsort fallback once the recursion depth exceeds 2*floor(log2(n)).
Introsort caps the comparison *count* at O(n log n), so the only lever for
time is comparison *cost* -- hence long strings.

Strategy: force the depth limit, then let the heapsort fallback run on a
payload that is expensive to compare. The payload is a bulk of "b" with two
identical long "aaa...a" strings as its last two entries (the right-most
leaves of the heap the fallback builds); they are the unique minimum, so
sort_heap's down-sifts compare them against each other ~m times, each
comparison costing O(LENGTH).

Driving the ninther to the depth limit is the hard part. We build the input
*in reverse*, inverting one partition per level (idea: start from the payload,
then repeatedly prepend a batch that un-does a partition step):

  * Each batch is 9 EQUAL strings, all larger than everything added so far
    (the batches increase outward: payload < batch 1 < batch 2 < ...).
  * Placed on the 9 ninther positions {0,1,2, h-1,h,h+1, L-3,L-2,L-1}, nine
    equal values make every ninther sort3 a no-op, so the pivot is exactly the
    batch value, and the partition peels all 9 to the right (1 pivot + 8),
    leaving the smaller survivor on the left -- which libc++ then recurses into.
  * Because every batch element is equal and larger than the rest, Hoare
    partitioning only ever compares elements to the pivot, never two payload
    elements to each other. So the partition's permutation depends solely on
    the batch-vs-smaller *pattern*, independent of the payload's values. We
    compute that permutation once per level with markers and invert it, so the
    forward partition reproduces the previous survivor exactly. This also keeps
    every partition "not already partitioned", so the fast path never fires.

After 2*floor(log2(n)) batches the depth hits 0 and the fallback heapsorts the
payload. Verified against a faithful simulation and the real libc++ 23 sort.

Ordering is a genuine strict weak order over concrete strings:
    "aaa...a" (LENGTH) < "b" < "c001" < "c002" < ...
so the sort is honest; only the input is adversarial.
"""

PATH = "input.txt"
LINES = 1_000_000
LENGTH = 1_000_000   # length of the two identical long strings
LOG2 = 19            # floor(log2(LINES)): 2**19 = 524288 <= 1_000_000 < 2**20

_LONG = -2           # payload tokens: _LONG < _BULK < any batch (k >= 1)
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


def main():
    depth = 2 * LOG2
    m = LINES - 9 * depth
    if m < 24:
        raise SystemExit("LINES too small for %d batches" % depth)
    tokens = _build(m, depth)

    long_string = "a" * LENGTH

    def text(t):
        if t == _LONG:
            return long_string
        if t == _BULK:
            return "b"
        return "c%03d" % t                     # batch k -> "c001", "c002", ... > "b"

    with open(PATH, "w") as f:
        f.write("\n".join(text(t) for t in tokens))
        f.write("\n")


if __name__ == "__main__":
    main()

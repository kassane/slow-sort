#!/usr/bin/env python3
"""Generate a slow input for libstdc++-16 std::sort (c++/sort.cpp).

libstdc++ std::sort is introsort: median-of-3 quicksort that falls back to
heapsort once the recursion depth exceeds depth_limit = 2*floor(log2(n)).
Introsort caps the comparison *count* at O(n log n), so the only lever for
time is comparison *cost* -- hence long strings. The plan (verified against a
faithful simulation of libstdc++'s partition logic and against the real sort):

Drive quicksort to its depth limit while leaving a clean heapsort payload, by
peeling the two largest elements every partition:

  * The pivot is the median of {a[first+1], a[mid], a[last-1]}. We keep first
    pinned at 0 (the big block is always the left one, carried by the loop)
    and shrink last by 2 each level. Two large "steering" elements sit at the
    front (a[0], a[1]) and a run of R sorted large elements sits at the tail,
    ordered so a[n-1] is the largest of the run, a[n-2] next, and so on.
  * At every level the median-of-3 picks the current 3rd-largest value, and
    the partition moves exactly the two largest to the right -- a clean peel
    of 2. After depth_limit levels the depth hits 0 and introsort heapsorts
    the surviving low block [0, n - 2*depth_limit).
  * R is sized exactly: R = 2*depth_limit, so every steering element is peeled
    and none is left loitering in the heap except the pivot slot (a large
    value, which lands harmlessly at the root). Crucially NO element smaller
    than the payload survives into the heap.

The surviving block is the heapsort-slow payload: a bulk of "b" with two
identical long "aaa...a" strings as its last two entries (the right-most
leaves of the heap). They are the unique minimum, so sort_heap's down-sifts
compare them against each other ~n times, each comparison costing O(LENGTH).
(See generate_slow.py for the heapsort-only version.)

Ordering is a genuine strict weak order over concrete strings:
    "aaa...a" (LENGTH) < "b" < "c000001" < "c000002" < ...
so the sort is honest; only the input is adversarial.
"""
import math
import sys

LINES = 1_000_000
LENGTH = 1_000_000   # length of the two identical long strings


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "input.txt"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else LINES
    length = int(sys.argv[3]) if len(sys.argv) > 3 else LENGTH

    depth_limit = 2 * int(math.floor(math.log2(n)))
    R = 2 * depth_limit                    # exact peel budget: 2 per level
    T = R + 2                              # number of distinct steering values
    if n < R + 4:
        raise SystemExit("n too small for this construction")

    def steer(rank):                       # 'c...' > "b" > long; ordered by rank
        return "c%06d" % rank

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

    with open(path, "w") as f:
        f.write("\n".join(a))
        f.write("\n")


if __name__ == "__main__":
    main()

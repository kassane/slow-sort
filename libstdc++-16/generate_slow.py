#!/usr/bin/env python3
"""Generate a slow input for the libstdc++-16 heapsort demo (c++/sort.cpp).

The file is mostly single-character lines "b", with two identical long
"aaa...a" strings on the last two lines. The sort program reads the lines
into a vector in file order, so those two long strings land in the final two
array slots -- the two right-most leaves of the binary heap that
std::make_heap builds (for a heap of size n, node i has children 2i+1 and
2i+2, so the leaves are the high-index entries and the right-most two are
indices n-2 and n-1).

Because "aaa...a" < "b" (they differ at the first character), the long
strings are the smallest elements, so in the max-heap they stay down at the
leaves instead of being sifted up toward the root.

A comparison of "b" against a long string resolves at the first character,
so it is cheap; a comparison of the two *identical* long strings must scan
all LENGTH characters, so it is expensive. Steering the heap so those two
strings are repeatedly compared with each other makes the O(n log n)
comparison count carry an O(LENGTH) cost per relevant compare.
"""
import sys

LINES = 1_000_000
LENGTH = 1_000_000


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "input.txt"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else LINES
    length = int(sys.argv[3]) if len(sys.argv) > 3 else LENGTH

    if n < 2:
        raise SystemExit("need at least 2 lines for the two long strings")

    long_string = "a" * length
    with open(path, "w") as f:
        for _ in range(n - 2):
            f.write("b\n")
        # Last two lines -> array indices n-2 and n-1: the right-most leaves.
        f.write(long_string + "\n")
        f.write(long_string + "\n")


if __name__ == "__main__":
    main()

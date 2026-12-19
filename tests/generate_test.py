#!/usr/bin/env python3
"""Tests for src/generate.py.

The adversarial files have to do three things: fit the byte budget exactly,
come out correctly ordered, and actually hit the sort's quadratic fallback.
The last part is checked here against faithful Python ports of the two sorts
added for this repo, Phobos std.algorithm.sorting (LDC 1.43) and
std.sort.pdq (Zig 0.17); these are the same ports the generators were designed
with, and both were cross-checked against the real toolchains. The C++ and
Rust generators carry their own asserts inside generate.py.

Run: make test   (or: python3 tests/generate_test.py)
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "src"))
import generate


# Payload lines are the two long strings and the short fillers; the steering
# lines the constructions prepend all start at 'c' or later.
def payload_of(lines):
    return [s for s in lines if s[0] < "c"]


class Key:
    """A line wrapper that counts comparisons between two long lines."""

    __slots__ = ("s", "long", "hits")

    def __init__(self, s, hits):
        self.s = s
        self.long = len(s) > 64  # steering lines are 2 chars, fillers 1
        self.hits = hits

    def __lt__(self, other):
        if self.long and other.long:
            self.hits[0] += 1
        return self.s < other.s


# --------------------------------------------------------------------------
# Phobos std.algorithm.sorting: quickSortImpl + HeapOps.heapSort (LDC 1.43)
# --------------------------------------------------------------------------
D_STATS = {}


def d_median3(a, i, j, k):
    if a[k] < a[i]:
        a[i], a[k] = a[k], a[i]
        if a[j] < a[i]:
            a[i], a[j] = a[j], a[i]
    else:
        if a[j] < a[i]:
            a[i], a[j] = a[j], a[i]
        if a[k] < a[j]:
            a[j], a[k] = a[k], a[j]


def d_get_pivot(a, lo, hi):
    n = hi - lo
    mid = n // 2
    if n < 512:
        if n >= 32:
            d_median3(a, lo, lo + mid, hi - 1)
        return mid
    q = n // 4
    p = [lo, lo + mid - q, lo + mid, lo + mid + q, hi - 1]
    aa, b, c, d, e = p
    if a[c] < a[aa]:
        a[aa], a[c] = a[c], a[aa]
    if a[d] < a[b]:
        a[b], a[d] = a[d], a[b]
    if a[d] < a[c]:
        a[c], a[d] = a[d], a[c]
        a[aa], a[b] = a[b], a[aa]
    if a[e] < a[b]:
        a[b], a[e] = a[e], a[b]
    if a[e] < a[c]:
        a[c], a[e] = a[e], a[c]
        if a[c] < a[aa]:
            a[aa], a[c] = a[c], a[aa]
    else:
        if a[c] < a[b]:
            a[b], a[c] = a[c], a[b]
    return mid


def d_sift_down(a, parent, end):
    while True:
        child = (parent + 1) * 2
        if child >= end:
            if child == end:
                child -= 1
                a[parent], a[child] = a[child], a[parent]
                parent = child
            break
        left = child - 1
        if a[child] < a[left]:
            child = left
        if not (a[parent] < a[child]):
            break
        a[parent], a[child] = a[child], a[parent]
        parent = child


def d_percolate(a, parent, end):
    root = parent
    while True:
        child = (parent + 1) * 2
        if child >= end:
            if child == end:
                child -= 1
                a[parent], a[child] = a[child], a[parent]
                parent = child
            break
        left = child - 1
        if a[child] < a[left]:
            child = left
        a[parent], a[child] = a[child], a[parent]
        parent = child
    child = parent
    while child > root:
        parent = (child - 1) // 2
        if not (a[parent] < a[child]):
            break
        a[parent], a[child] = a[child], a[parent]
        child = parent


def d_heapsort(a, lo, hi):
    n = hi - lo
    if n < 2:
        return
    D_STATS["heapsort"] += 1
    D_STATS["hs_len"].append(hi - lo)
    for i in range(lo + n // 2 - 1, lo - 1, -1):
        d_sift_down(a, i, hi)
    for i in range(hi - 1, lo, -1):
        a[lo], a[i] = a[i], a[lo]
        d_percolate(a, lo, i)


def d_quicksort(a, lo, hi, depth):
    while hi - lo > 64:
        if depth == 0:
            d_heapsort(a, lo, hi)
            return
        depth = (depth * 2) // 3
        D_STATS["part"] += 1
        pidx = d_get_pivot(a, lo, hi)
        a[lo + pidx], a[hi - 1] = a[hi - 1], a[lo + pidx]
        pivot = a[hi - 1]
        less_i = -1
        greater_i = (hi - lo) - 1
        while True:
            less_i += 1
            while a[lo + less_i] < pivot:
                less_i += 1
            done = False
            while True:
                if greater_i == less_i:
                    done = True
                    break
                greater_i -= 1
                if not (pivot < a[lo + greater_i]):
                    break
            if done:
                break
            if less_i == greater_i:
                break
            a[lo + less_i], a[lo + greater_i] = a[lo + greater_i], a[lo + less_i]
        a[hi - 1], a[lo + less_i] = a[lo + less_i], a[hi - 1]
        left = (lo, lo + less_i)
        right = (lo + less_i + 1, hi)
        if right[1] - right[0] > left[1] - left[0]:
            left, right = right, left
        d_quicksort(a, right[0], right[1], depth)
        lo, hi = left
    for i in range(lo + 1, hi):
        v = a[i]
        j = i
        while j > lo and v < a[j - 1]:
            a[j] = a[j - 1]
            j -= 1
        a[j] = v


def sort_with_phobos(lines):
    hits = [0]
    D_STATS.clear()
    D_STATS.update(heapsort=0, hs_len=[], part=0)
    a = [Key(s, hits) for s in lines]
    # std.sort seeds the depth budget from the whole input length.
    d_quicksort(a, 0, len(a), 2 * (len(a).bit_length() - 1))
    return [k.s for k in a], hits, D_STATS


# --------------------------------------------------------------------------
# std.sort.pdq + sort.heapContext (Zig 0.17)
# --------------------------------------------------------------------------
M64 = (1 << 64) - 1
Z_STATS = {}


def z_insertion(a, lo, hi):
    for i in range(lo + 1, hi):
        v = a[i]
        j = i
        while j > lo and v < a[j - 1]:
            a[j] = a[j - 1]
            j -= 1
        a[j] = v


def z_unguarded_insertion(a, lo, hi):
    for i in range(lo + 1, hi):
        j = i
        while a[j] < a[j - 1]:
            a[j], a[j - 1] = a[j - 1], a[j]
            j -= 1


def z_sort3(a, i, j, k, sw):
    if a[j] < a[i]:
        a[i], a[j] = a[j], a[i]
        sw.append(1)
    if a[k] < a[j]:
        a[j], a[k] = a[k], a[j]
        sw.append(1)
    if a[j] < a[i]:
        a[i], a[j] = a[j], a[i]
        sw.append(1)


def z_chose_pivot(a, lo, hi, sw):
    ln = hi - lo
    i = lo + (ln // 4) * 1
    j = lo + (ln // 4) * 2
    k = lo + (ln // 4) * 3
    if ln >= 8:
        if ln >= 50:
            z_sort3(a, i - 1, i, i + 1, sw)
            z_sort3(a, j - 1, j, j + 1, sw)
            z_sort3(a, k - 1, k, k + 1, sw)
        z_sort3(a, i, j, k, sw)
    hint = "increasing" if not sw else ("decreasing" if len(sw) == 12 else "unknown")
    return j, hint


def z_partition(a, lo, hi, pivot):
    """Returns (mid, was_partitioned)."""
    a[lo], a[pivot] = a[pivot], a[lo]
    i, j = lo + 1, hi - 1
    while i <= j and a[i] < a[lo]:
        i += 1
    while i <= j and not (a[j] < a[lo]):
        j -= 1
    if i > j:
        a[j], a[lo] = a[lo], a[j]
        return j, True
    a[i], a[j] = a[j], a[i]
    i += 1
    j -= 1
    off_l = [0] * 64
    off_r = [0] * 64
    l_base, r_base = i, j
    nl = nr = sl = sr = 0
    while i <= j:
        unknown = j + 1 - i
        left_split = 0
        if nl == 0:
            left_split = min(64, unknown // 2 if nr == 0 else unknown)
        right_split = 0
        if nr == 0:
            right_split = min(64, unknown - left_split)
        for t in range(left_split):
            off_l[nl] = t
            nl += 0 if a[i + t] < a[lo] else 1
        i += left_split
        for t in range(right_split):
            off_r[nr] = t
            nr += 1 if a[j - t] < a[lo] else 0
        j -= right_split
        num = min(nl, nr)
        for m in range(num):
            x = l_base + off_l[sl + m]
            y = r_base - off_r[sr + m]
            a[x], a[y] = a[y], a[x]
        nl -= num
        nr -= num
        sl += num
        sr += num
        if nl == 0:
            sl = 0
            l_base = i
        if nr == 0:
            sr = 0
            r_base = j
    if nl > 0:
        while nl > 0:
            nl -= 1
            a[l_base + off_l[sl + nl]], a[j] = a[j], a[l_base + off_l[sl + nl]]
            j -= 1
        i = j + 1
    if nr > 0:
        while nr > 0:
            nr -= 1
            a[r_base - off_r[sr + nr]], a[i] = a[i], a[r_base - off_r[sr + nr]]
            i += 1
        j = i - 1
    a[j], a[lo] = a[lo], a[j]
    return j, False


def z_partition_equal(a, lo, hi, pivot):
    """Returns the new start of the range."""
    a[lo], a[pivot] = a[pivot], a[lo]
    i, j = lo + 1, hi - 1
    while True:
        while i <= j and not (a[lo] < a[i]):
            i += 1
        while i <= j and a[lo] < a[j]:
            j -= 1
        if i > j:
            break
        a[i], a[j] = a[j], a[i]
        i += 1
        j -= 1
    return i


def z_break_swaps(lo, hi):
    """The three xorshift64 swaps breakPatterns performs (position-only)."""
    ln = hi - lo
    if ln < 8:
        return []
    rand = ln & M64
    modulus = 1 << (ln - 1).bit_length()
    out = []
    i = lo + (ln // 4) * 2 - 1
    while i <= lo + (ln // 4) * 2 + 1:
        rand ^= (rand << 13) & M64
        rand ^= rand >> 7
        rand ^= (rand << 17) & M64
        other = rand & (modulus - 1)
        if other >= ln:
            other -= ln
        out.append((i, lo + other))
        i += 1
    return out


def z_partial_insertion_sort(a, lo, hi):
    Z_STATS["pis"] += 1
    i = lo + 1
    for _ in range(5):
        while i < hi and not (a[i] < a[i - 1]):
            i += 1
        if i == hi:
            return True
        if hi - lo < 50:
            return False
        a[i], a[i - 1] = a[i - 1], a[i]
        if i - lo >= 2:
            j = i - 1
            while j > lo:
                if not (a[j] < a[j - 1]):
                    break
                a[j], a[j - 1] = a[j - 1], a[j]
                j -= 1
        if hi - i >= 2:
            j = i + 1
            while j < hi:
                if not (a[j] < a[j - 1]):
                    break
                a[j], a[j - 1] = a[j - 1], a[j]
                j += 1
    return False


def z_sift_down(a, base, cur, end):
    """sort.heapContext's siftDown: top-down, descends to the greater child."""
    while True:
        child = 2 * (cur - base) + 1 + base
        if child >= end:
            break
        nxt = child + 1
        if nxt < end and a[child] < a[nxt]:
            child = nxt
        if a[child] < a[cur]:
            break
        a[cur], a[child] = a[child], a[cur]
        cur = child


def z_heap_context(a, lo, hi):
    Z_STATS["heap"] += 1
    Z_STATS["hs_len"].append(hi - lo)
    n = hi - lo
    i = lo + n // 2
    while i > lo:
        i -= 1
        z_sift_down(a, lo, i, hi)
    i = hi
    while i > lo:
        i -= 1
        a[lo], a[i] = a[i], a[lo]
        z_sift_down(a, lo, lo, i)


def z_pdq_sort(a):
    n = len(a)
    limit = n.bit_length() - 1 if n > 0 else 0  # math.log2_int is floor(log2)
    stack = []
    lo, hi, leftmost, balanced, partitioned = 0, n, True, True, True
    while True:
        while True:
            ln = hi - lo
            if ln <= 24:
                if leftmost:
                    z_insertion(a, lo, hi)
                else:
                    z_unguarded_insertion(a, lo, hi)
                break
            if limit == 0:
                z_heap_context(a, lo, hi)
                break
            if not balanced:
                for x, y in z_break_swaps(lo, hi):
                    a[x], a[y] = a[y], a[x]
                Z_STATS["bp"] += 1
                limit -= 1
            sw = []
            pivot, hint = z_chose_pivot(a, lo, hi, sw)
            if hint == "decreasing":
                i, j = lo, hi - 1
                while i < j:
                    a[i], a[j] = a[j], a[i]
                    i += 1
                    j -= 1
                Z_STATS["rev"] += 1
                pivot = (hi - 1) - (pivot - lo)
                hint = "increasing"
            if balanced and partitioned and hint == "increasing":
                if z_partial_insertion_sort(a, lo, hi):
                    break
            if lo > 0 and not (a[lo - 1] < a[pivot]):
                Z_STATS["peq"] += 1
                lo = z_partition_equal(a, lo, hi, pivot)
                continue
            mid, was_part = z_partition(a, lo, hi, pivot)
            Z_STATS["part"] += 1
            left_len = mid - lo
            right_len = hi - (mid + 1)
            left_smaller = left_len < right_len
            smaller_len = left_len if left_smaller else right_len
            was_balanced = smaller_len >= ln // 8
            s_lo = lo if left_smaller else mid + 1
            l_lo = mid + 1 if left_smaller else lo
            s_hi = mid if left_smaller else hi
            l_hi = hi if left_smaller else mid
            stack.append(
                (
                    l_lo,
                    l_hi,
                    limit,
                    False if left_smaller else leftmost,
                    was_balanced,
                    was_part,
                )
            )
            lo, hi, leftmost, balanced, partitioned = (
                s_lo,
                s_hi,
                leftmost if left_smaller else False,
                True,
                was_part,
            )
        if not stack:
            return
        lo, hi, limit, leftmost, balanced, partitioned = stack.pop()


def sort_with_pdq(lines):
    hits = [0]
    Z_STATS.clear()
    Z_STATS.update(heap=0, hs_len=[], part=0, pis=0, bp=0, peq=0, rev=0)
    a = [Key(s, hits) for s in lines]
    z_pdq_sort(a)
    return [k.s for k in a], hits, Z_STATS


class _FilesizeCase(unittest.TestCase):
    """Generator tests run at reduced sizes; restore the module default."""

    def setUp(self):
        self._saved = generate.FILE_SIZE

    def tearDown(self):
        generate.FILE_SIZE = self._saved


class GeneratorsFitTheirBudget(_FilesizeCase):
    def test_byte_exact(self):
        for fs in (1 << 16, 1 << 19, 1 << 22):
            generate.FILE_SIZE = fs
            for gen in (
                generate.gen_random,
                generate.gen_libstdcxx,
                generate.gen_libcxx,
                generate.gen_rust,
                generate.gen_d,
                generate.gen_zig,
            ):
                lines = gen()
                self.assertEqual(sum(len(s) + 1 for s in lines), fs, gen.__name__)
                self.assertTrue(all(s for s in lines), gen.__name__)


class PhobosAdversary(_FilesizeCase):
    def test_forces_heapsort_and_crawls(self):
        generate.FILE_SIZE = 1 << 19
        lines = generate.gen_d()
        payload = payload_of(lines)
        out, hits, stats = sort_with_phobos(lines)
        self.assertEqual(out, sorted(lines))
        self.assertEqual(stats["heapsort"], 1)
        self.assertGreaterEqual(stats["hs_len"][0], len(payload))
        # The Floyd payload makes percolate compare the two long keys again on
        # almost every extraction step: linear in the payload, so the heapsort
        # pass is quadratic. Measured about one long-long comparison per
        # payload element at every size tried.
        self.assertGreaterEqual(hits[0], len(payload) // 2)


class ZigAdversary(_FilesizeCase):
    def test_forces_heapsort_and_crawls(self):
        generate.FILE_SIZE = 1 << 19
        lines = generate.gen_zig()
        payload = payload_of(lines)
        out, hits, stats = sort_with_pdq(lines)
        self.assertEqual(out, sorted(lines))
        # The steering chain peels its nine batch lines per level and never
        # touches the payload, so exactly one heapsort runs, on the payload.
        self.assertEqual(stats["heap"], 1)
        self.assertEqual(stats["hs_len"], [len(payload)])
        self.assertEqual(stats["pis"], 0)
        self.assertEqual(stats["rev"], 0)
        self.assertEqual(stats["peq"], 0)
        # heapContext's descent re-compares the two sibling long keys once per
        # extraction: about one long-long comparison per payload element, so
        # the heapsort pass is quadratic.
        self.assertGreaterEqual(hits[0], len(payload) // 2)


if __name__ == "__main__":
    unittest.main()

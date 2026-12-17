#!/usr/bin/env python3
"""Generate the sort inputs into the data/ directory.

Writes four files, each exactly FILE_SIZE bytes (run with `make data`):

  data/evil-libstdc++-16.txt  quadratic-time input for libstdc++ std::sort (g++)
  data/evil-libc++-23.txt     quadratic-time input for libc++ 23 std::sort (clang++)
  data/evil-rust-1.100.txt    worst-case input for Rust 1.100 sort_unstable (ipnsort)
  data/random.txt             a random baseline

Each adversarial input forces the pinned standard-library sort into its
introsort depth-limit's heapsort fallback, while the comparator stays an
honest strict weak order over concrete strings; only the input is
adversarial. For libstdc++ and libc++ this also makes the fallback itself
run in O(n^2) time, via two equal long strings placed as adjacent heap
leaves. That specific trick does not carry over to Rust's ipnsort -- its
heapsort fallback uses a different (non-"Floyd") sift-down that bounds any
fixed pair's comparisons to O(log n), not O(n) -- so evil-rust-1.100.txt
only reaches the fallback deterministically; it is not quadratic. See the
per-generator notes below for how each construction works.
"""
import os
import random
import string

DATA_DIR = "data"
FILE_SIZE = 10_000_000          # bytes; exact size of every generated file (divisible by 8)
LOG2_N = 21                     # floor(log2(line count)); anti_heapsort_floyd yields ~FILE_SIZE/4 lines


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


def anti_heapsort_floyd(nbytes):
    """Return `nbytes` bytes of heapsort-slow payload: a bulk of "b" followed by
    two identical long "a...a" strings as the last two entries. The two longs are
    the unique minimum and start as the last two array slots (leaves); within the
    first couple of sort_heap pops they settle into adjacent sibling leaves -- at
    the left or right edge depending on whether the implementation's down-sift
    favors the left or right child among equal elements -- after which each
    down-sift compares the two longs against each other, ~(bulk size) times at
    O(length) per comparison. The byte budget is split evenly between the bulk
    (which sets the number of expensive comparisons) and the long length (their
    cost), maximizing the product. `nbytes` must be even.

    This specifically exploits the "Floyd" bottom-up heap-adjust used by
    libstdc++ and libc++ (unconditional sift to a leaf, then fix up on the
    way back), which lets the same pair of leaves be re-compared ~n times.
    See `anti_heapsort_topdown` for the other kind of sift-down."""
    assert nbytes % 2 == 0, "nbytes must be even"
    n_bulk = nbytes // 4
    rest = nbytes - 2 * n_bulk              # bytes for the two longs (even)
    long_string = "a" * (rest // 2 - 1)     # each long occupies len+1 bytes (newline)
    assert len(long_string) >= 1, "nbytes too small"
    return ["b"] * n_bulk + [long_string, long_string]


def anti_heapsort_topdown(nbytes):
    """Placeholder for a heapsort-slow payload targeting a plain top-down
    sift-down (one that stops as soon as the local heap invariant holds,
    e.g. Rust ipnsort's `unstable::heapsort`), as opposed to the "Floyd"
    bottom-up adjust `anti_heapsort_floyd` targets. No such construction is
    known yet -- the Floyd trick doesn't transfer (empirically bounded to
    O(log n) expensive comparisons regardless of placement). For now this
    just delegates, so callers get a merely-correct (not quadratic) payload
    rather than nothing."""
    return anti_heapsort_floyd(nbytes)


def main():
    write_lines("evil-libstdc++-16.txt", gen_libstdcxx())
    write_lines("evil-libc++-23.txt", gen_libcxx())
    write_lines("evil-rust-1.100.txt", gen_rust())
    write_lines("random.txt", gen_random())


# ---------------------------------------------------------------------------
# libstdc++-16 : median-of-3 introsort adversary
# ---------------------------------------------------------------------------
# libstdc++ std::sort is introsort: median-of-3 quicksort that falls back to
# heapsort once the recursion depth exceeds depth_limit = 2*floor(log2(n)).
#
# Drive quicksort to its depth limit while leaving a clean anti-heapsort
# payload, plus two large elements.
#
# One quicksort iteration:
#
# Z Y payload A B C D
# Median of 3 (Y, payload, D) is D. Pivot is put first:
# D Y payload A B C Z
# Hoare partition:
# D C payload A B | Y Z
# We peel two elements Y Z.
def gen_libstdcxx():
    depth_limit = 2 * LOG2_N
    R = 2 * depth_limit                    # exact peel budget: 2 per level

    # The two largest steering values (R, R+1 are the top two of R+2 values).
    front = [short_string(R + 1), short_string(R)]
    # Tail run of R large steering values: short_string(0) .. short_string(R-1),
    # so a[n-1] is the largest and they descend inward -- peeling two per level.
    tail = [short_string(i) for i in range(R)]

    steering_bytes = sum(len(s) + 1 for s in front + tail)
    lines = front + anti_heapsort_floyd(FILE_SIZE - steering_bytes) + tail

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
# anti_heapsort_floyd payload. Driving the ninther to the depth limit is the hard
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
    lines = _build(anti_heapsort_floyd(FILE_SIZE - steering_bytes), depth)

    assert len(lines).bit_length() - 1 == LOG2_N, "line count outside LOG2_N range"
    return lines


# ---------------------------------------------------------------------------
# rust-1.100 : ipnsort pseudomedian introsort adversary (reverse construction)
# ---------------------------------------------------------------------------
# Rust's `[T]::sort_unstable` is ipnsort (Bergdoll/Peters): median-of-3-ish
# introsort with a heapsort fallback once the recursion depth exceeds
# 2*floor(log2(n)), same as the two C++ libraries above. The pivot is chosen
# by `choose_pivot`, a *deterministic*, un-shuffled pseudomedian sample:
# starting from 3 points at relative offsets 0, 4/8, 7/8 of the slice, each
# point is recursively refined by taking the pseudomedian of 3 points at the
# same 0, 4/8, 7/8 offsets within a window 1/8th the size, bottoming out once
# the window drops below 64 elements (`PSEUDO_MEDIAN_REC_THRESHOLD`). This
# samples ~n^0.528 elements total, but -- crucially for us -- always from a
# small, fixed set of *absolute positions*, computable from the slice length
# alone, with no data dependence. Partitioning is `partition_lomuto_branchless_cyclic`,
# a Lomuto partition with equal elements going to the pivot/right side.
#
# Strategy: exactly the libc++ one above, generalized. Each level's "batch" is
# not 9 copies of one value (a ninther's positions) but ~n^0.528 copies of one
# value, placed at exactly the positions `choose_pivot` samples: every sampled
# point then reads this one value, so the whole pseudomedian computation
# degenerates to it, deterministically, however its internal tie-breaks fall.
# Because every batch element is equal and larger than the rest, partitioning
# only compares elements to the pivot, so -- just as with the ninther -- we
# can compute the resulting permutation once per level with markers and invert
# it, reproducing the previous survivor exactly on the "less-than" side.
#
# One further simplification specific to ipnsort: unlike libc++'s explicit
# recursion into the *smaller* side, ipnsort's quicksort loop always recurses
# (by a real function call, consuming the depth budget) into the *left* ("less
# than pivot") side and loops over the right in place; the ancestor-pivot
# dedup fast path is never armed along that left-recursion chain, because the
# `ancestor_pivot` passed into each recursive call is whatever the *top-level*
# caller passed in (`None`, for the very first call) -- it is never replaced
# by the current level's own pivot along that path. So forcing the "less than
# pivot" side to be our survivors, at every level, is all that's needed; we
# can ignore the equal-to-pivot side's (slow but irrelevant) fate entirely.
#
# After 2*floor(log2(n)) levels the depth limit hits 0 and the fallback
# heapsorts the payload, exactly as above. Ordering: "aaa...a" < "b" < "ea" <
# "eb" < ...
#
# Caveat -- this is NOT quadratic, unlike the two generators above: forcing
# the heapsort fallback is only half the attack; the `anti_heapsort_floyd`
# payload itself (bulk of "b" plus two identical long strings as the last
# two leaves) is what makes libstdc++'s and libc++'s fallback quadratic, and
# it does not transfer to ipnsort's `unstable::heapsort` (`anti_heapsort_topdown`
# is just a placeholder delegating to it for now). Their fallbacks use the classic
# "Floyd" bottom-up heap-adjust, which unconditionally walks every sift to a
# leaf and fixes up on the way back; that lets a fixed pair of equal leaves
# get re-compared on the order of n separate pops. ipnsort's `sift_down` is a
# plain top-down sift that stops the instant the local heap invariant holds,
# so the same pair of leaves (wherever placed -- leaves, depth 1, scattered,
# all tried) interacts only O(log n) times total, confirmed empirically by
# instrumenting a standalone copy of `sift_down`: doubling the input adds
# exactly one more such comparison, not a constant fraction of n more. Total
# work is bounded by O(n log n) comparisons times the cost of the single most
# expensive one, and that product cannot exceed the input's own byte budget
# by more than a log factor -- so this file is only mildly slower than random
# data for ipnsort (observed ~2-3x, vs. 600x+ for the two C++ generators at
# the same size), not asymptotically. It is included anyway because forcing
# the fallback deterministically is itself the hard, reusable part, and
# because it is still a genuine (if modest) worst case to measure against. A
# true quadratic attack on ipnsort's heapsort fallback, if one exists, needs
# a different mechanism than "a few expensive leaves".
PSEUDO_MEDIAN_REC_THRESHOLD = 64


def _median3_rec_leaves(start, n):
    """Absolute positions `median3_rec` ultimately dereferences when sampling a
    window of `n` elements starting at `start`: a single position once the
    window is too small to subdivide further, else the union of the same
    recursive sample taken from 3 sub-windows of size n/8."""
    if n * 8 < PSEUDO_MEDIAN_REC_THRESHOLD:
        return [start]
    n8 = n // 8
    return (
        _median3_rec_leaves(start, n8)
        + _median3_rec_leaves(start + 4 * n8, n8)
        + _median3_rec_leaves(start + 7 * n8, n8)
    )


def _pivot_sample_positions(length):
    """All absolute positions `choose_pivot` reads from a slice of this length."""
    len_div_8 = length // 8
    a, b, c = 0, 4 * len_div_8, 7 * len_div_8
    if length < PSEUDO_MEDIAN_REC_THRESHOLD:
        return [a, b, c]
    return (
        _median3_rec_leaves(a, len_div_8)
        + _median3_rec_leaves(b, len_div_8)
        + _median3_rec_leaves(c, len_div_8)
    )


def _rust_partition(a, pivot_idx):
    """`partition` + `partition_lomuto_branchless_cyclic` from
    unstable/quicksort.rs (String is 24 bytes, so the branchless-cyclic path
    is used, with unroll_len == 1 since 24 > 16), ported line-for-line.
    Mutates `a` in place; returns the pivot's final index (num_lt)."""
    n = len(a)
    a[0], a[pivot_idx] = a[pivot_idx], a[0]
    pivot = a[0]
    m = n - 1
    if m == 0:
        return 0
    off = 1  # a[off + i] is the Rust code's v_without_pivot[i]
    gap_value = a[off + 0]
    gap_pos = 0
    num_lt = 0
    right = 1
    while right < m:
        right_is_lt = a[off + right] < pivot
        left = num_lt
        a[off + gap_pos] = a[off + left]
        a[off + left] = a[off + right]
        gap_pos = right
        num_lt += 1 if right_is_lt else 0
        right += 1
    # Cleanup: one final step standing in for v_without_pivot[0], saved above.
    right_is_lt = gap_value < pivot
    left = num_lt
    a[off + gap_pos] = a[off + left]
    a[off + left] = gap_value
    num_lt += 1 if right_is_lt else 0

    a[0], a[num_lt] = a[num_lt], a[0]
    return num_lt


def _rust_level_length(prev_len):
    """Solve length = prev_len + |_pivot_sample_positions(length)| by fixed
    point (the sample count changes far slower than `length`, so this
    converges in a couple of steps). Returns (length, batch_size)."""
    length = prev_len
    for _ in range(20):
        m = len(_pivot_sample_positions(length))
        new_length = prev_len + m
        if new_length == length:
            return length, m
        length = new_length
    raise RuntimeError("pivot sample size did not converge")


def _build_rust(payload, depth):
    """Reverse construction: starting from `payload` (the heapsort survivor),
    prepend `depth` batches of `_pivot_sample_positions`-many equal strings,
    each batch larger and inverting one forward partition, so forward ipnsort
    peels them off (plus the equal-to-pivot leftovers, which end up on the
    irrelevant side -- see the module comment above) one level at a time."""
    survivors = list(payload)
    for k in range(1, depth + 1):
        prev_len = len(survivors)
        length, m = _rust_level_length(prev_len)
        positions = _pivot_sample_positions(length)
        assert len(positions) == m and len(set(positions)) == m

        markers = list(range(length))
        for p in positions:
            markers[p] = length               # largest -> the pivot/batch value
        num_lt = _rust_partition(markers, positions[0])
        assert num_lt == prev_len, (k, length, num_lt, prev_len)
        left_ids = markers[0:num_lt]           # ids landing left, in final order

        batch = short_string(k - 1)            # batch k: increases outward, > "b"
        a = [None] * length
        for p in positions:
            a[p] = batch
        for j in range(num_lt):
            a[left_ids[j]] = survivors[j]
        survivors = a
    return survivors


def gen_rust():
    depth = 2 * LOG2_N

    # The batch size per level depends on the (slowly growing) slice length,
    # which itself depends on how many steering bytes came before it, so
    # solve for the payload budget by fixed point too.
    steering_bytes = 0
    for _ in range(10):
        length = len(anti_heapsort_topdown(FILE_SIZE - steering_bytes))
        new_steering_bytes = 0
        for k in range(1, depth + 1):
            length, m = _rust_level_length(length)
            new_steering_bytes += m * (len(short_string(k - 1)) + 1)
        if new_steering_bytes == steering_bytes:
            break
        steering_bytes = new_steering_bytes
    else:
        raise RuntimeError("steering byte budget did not converge")

    lines = _build_rust(anti_heapsort_topdown(FILE_SIZE - steering_bytes), depth)

    assert len(lines).bit_length() - 1 == LOG2_N, "line count outside LOG2_N range"
    return lines


# ---------------------------------------------------------------------------
# random baseline : FILE_SIZE/4 lines of 3 random letters a-z
# ---------------------------------------------------------------------------
RANDOM_SEED = 12345
RANDOM_LENGTH = 3               # 3 letters + newline = 4 bytes/line, so FILE_SIZE/4 lines,
                                 # matching the line count of the other generators above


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

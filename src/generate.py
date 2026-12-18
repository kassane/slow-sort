#!/usr/bin/env python3
"""Generate the sort inputs into the data/ directory.

Writes four files, each exactly FILE_SIZE bytes (run with `make data`):

  data/slow-libstdc++-16.txt  quadratic-time input for libstdc++ std::sort (g++)
  data/slow-libc++-23.txt     quadratic-time input for libc++ 23 std::sort (clang++)
  data/slow-rust-1.100.txt    quadratic-time input for Rust 1.100 sort_unstable (ipnsort)
  data/random.txt             a random baseline

Each adversarial input forces the pinned standard-library sort into its
introsort depth-limit's heapsort fallback and then makes that fallback run
in O(n^2) time, while the comparator stays an honest strict weak order over
concrete strings; only the input is adversarial. libstdc++ and libc++ use a
"Floyd" bottom-up heapsort, defeated by two equal long strings placed as
adjacent heap leaves. Rust's ipnsort uses a top-down sift-down for which that
trick only costs O(log n); it is instead defeated by a heap built backwards
(by inverting pops) so a constant fraction of pops compare two long strings.
See the per-generator notes below for how each construction works.
"""
import os
import random
import string

DATA_DIR = "data"
FILE_SIZE = 100_000_000         # bytes; exact size of every generated file (divisible by 8)


# ===========================================================================
# Common
# ===========================================================================

def write_lines(name, lines):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(os.path.join(DATA_DIR, name), "w") as f:
        f.write("\n".join(lines) + "\n")


def short_string(idx, length, min_first, max_first):
    """The `idx`-th (0-based) distinct lowercase string of `length` characters
    whose first character lies in [min_first, max_first], ordered so that
    idx < idx' iff short_string(idx, ...) sorts before short_string(idx', ...).

    The first character is the most significant position (it ranges over
    [min_first, max_first]); the remaining length-1 characters run over the
    full "a".."z". Capacity is (max_first - min_first + 1) * 26**(length-1);
    an idx beyond it trips the assert. Picking disjoint [min_first, max_first]
    ranges for two uses makes every string of the higher range sort above every
    string of the lower one, regardless of the trailing characters."""
    nf = ord(max_first) - ord(min_first) + 1
    rest = idx
    chars = []
    for _ in range(length - 1):
        rest, r = divmod(rest, 26)
        chars.append(chr(ord("a") + r))
    assert rest < nf, "idx exceeds capacity for this length / first-char range"
    chars.append(chr(ord(min_first) + rest))
    return "".join(reversed(chars))


def _min_length(count, nf):
    """Smallest string length whose first-char range of width `nf` holds at
    least `count` distinct strings (see short_string capacity)."""
    length = 1
    while nf * (26 ** (length - 1)) < count:
        length += 1
    return length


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
    Rust's ipnsort uses a plain top-down sift-down instead, for which this
    trick only yields O(log n) comparisons; `gen_rust` attacks that heapsort
    with an entirely different (reverse-pop) construction."""
    assert nbytes % 2 == 0, "nbytes must be even"
    n_bulk = nbytes // 4
    rest = nbytes - 2 * n_bulk              # bytes for the two longs (even)
    long_string = "a" * (rest // 2 - 1)     # each long occupies len+1 bytes (newline)
    assert len(long_string) >= 1, "nbytes too small"
    return ["b"] * n_bulk + [long_string, long_string]


def _solve_cxx_log2n(total_lines):
    """Fixed point for floor(log2(line count)) of a C++ generator. The line
    count depends on the forcing depth (deeper forcing adds steering) and the
    depth is 2*floor(log2(line count)), so the two are mutually dependent.
    `total_lines(lg)` returns the exact line count the generator produces at a
    trial lg; iterate until lg == floor(log2(total_lines(lg)))."""
    lg = (FILE_SIZE // 4).bit_length() - 1      # initial guess: ~FILE_SIZE/4 lines
    for _ in range(100):
        new_lg = total_lines(lg).bit_length() - 1
        if new_lg == lg:
            return lg
        lg = new_lg
    raise RuntimeError("C++ log2(line count) did not converge")


def main():
    write_lines("random.txt", gen_random())
    write_lines("slow-libstdc++-16.txt", gen_libstdcxx())
    write_lines("slow-libc++-23.txt", gen_libcxx())
    write_lines("slow-rust-1.100.txt", gen_rust())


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
    def total_lines(lg):
        steering = 2 + 4 * lg              # front(2) + tail(R=2*depth_limit=4*lg)
        payload = (FILE_SIZE - 3 * steering) // 4 + 2   # 3 bytes/steering line
        return steering + payload
    lg = _solve_cxx_log2n(total_lines)
    depth_limit = 2 * lg
    R = 2 * depth_limit                    # exact peel budget: 2 per level

    # The two largest steering values (R, R+1 are the top two of R+2 values).
    front = [short_string(R + 1, 2, "c", "z"), short_string(R, 2, "c", "z")]
    # Tail run of R large steering values: short_string(0) .. short_string(R-1),
    # so a[n-1] is the largest and they descend inward -- peeling two per level.
    tail = [short_string(i, 2, "c", "z") for i in range(R)]

    steering_bytes = sum(len(s) + 1 for s in front + tail)
    lines = front + anti_heapsort_floyd(FILE_SIZE - steering_bytes) + tail

    assert len(lines).bit_length() - 1 == lg, "line count disagrees with solved lg"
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
        batch = short_string(k - 1, 2, "c", "z")   # batch k: increases outward, > "b"
        a = [None] * length
        for p in positions:
            a[p] = batch
        for j in range(pivot_pos):
            a[left_ids[j]] = survivors[j]
        survivors = a
    return survivors


def gen_libcxx():
    def total_lines(lg):
        depth = 2 * lg
        steering_bytes = 27 * depth        # 9 lines/level * 3 bytes * depth levels
        payload = (FILE_SIZE - steering_bytes) // 4 + 2
        return payload + 9 * depth         # _build prepends 9 lines per level
    lg = _solve_cxx_log2n(total_lines)
    depth = 2 * lg
    steering_bytes = 9 * sum(len(short_string(i, 2, "c", "z")) + 1 for i in range(depth))
    lines = _build(anti_heapsort_floyd(FILE_SIZE - steering_bytes), depth)

    assert len(lines).bit_length() - 1 == lg, "line count disagrees with solved lg"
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
# heapsorts the *payload* (the surviving less-than side) -- so the payload is
# exactly what ipnsort's `unstable::heapsort` runs on. That is where the real
# work is forced, and the payload is built to make that heapsort quadratic.
#
# The quadratic payload (unlike the two C++ generators, this really is
# Theta(n) expensive comparisons). ipnsort's heapsort uses a plain top-down
# `sift_down` that stops the instant the local heap invariant holds, so the
# "two equal long leaves" trick of `anti_heapsort_floyd` only yields O(log n)
# comparisons against it (a fixed pair meets only ~log n times). Instead we
# place two long strings ("pebbles", the two minimum keys) as the children of
# one node and drive the *extraction* phase so that a constant fraction of the
# pops sink their sift down to that node -- each such pop makes `sift_down`
# compare the node's two children, i.e. the two long strings, once. We build
# the heap backwards by inverting pops (`_rust_heap_keys`): a short gadget of
# 8 reverse-pops lands 3 future sift-stops on the pebble-parent, so forward
# heapsort hits the long-long comparison on 3/8 of its pops -- Theta(n) of
# them, each costing Theta(L) to compare the pebbles' shared prefix, for
# Theta(n*L) total. With the file-size budget split so the n short lines and
# the two length-L longs use comparable space, n*L is maximized at L ~= 3n.
#
# First characters keep the two halves and the pebbles totally ordered without
# any reliance on the trailing characters: pebbles start with "a" (smallest),
# the heapsort payload's short lines start within "b".."x", and the quicksort
# steering batches start within "y".."z" (so every steering value exceeds every
# payload value, forcing the payload onto the less-than side at every level).
PSEUDO_MEDIAN_REC_THRESHOLD = 64

# First-character ranges (disjoint, ordered): pebbles < payload shorts < steering.
RUST_PAYLOAD_FIRST = ("b", "x")
RUST_STEER_FIRST = ("y", "z")
RUST_SHORT_LEN = 5          # short payload lines: 5 chars + newline = 6 bytes
# Capacity of a 5-char line over first-char range "b".."x" is 23*26**4 ~= 10.7M
# distinct strings, enough payload lines for files up to ~130 MB.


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


def _build_rust(payload, depth, steer_len):
    """Reverse construction: starting from `payload` (the heapsort survivor),
    prepend `depth` batches of `_pivot_sample_positions`-many equal strings,
    each batch larger and inverting one forward partition, so forward ipnsort
    peels them off (plus the equal-to-pivot leftovers, which end up on the
    irrelevant side -- see the module comment above) one level at a time.
    Batch (steering) values start within RUST_STEER_FIRST, above every payload
    string, and increase outward."""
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

        batch = short_string(k - 1, steer_len, *RUST_STEER_FIRST)  # increases outward
        a = [None] * length
        for p in positions:
            a[p] = batch
        for j in range(num_lt):
            a[left_ids[j]] = survivors[j]
        survivors = a
    return survivors


def _rust_heap_keys(N):
    """BUILD: a max-heap (array of the keys 0..N-1 in heap order) constructed
    backwards by inverting ipnsort pops, so that forward `unstable::heapsort`
    hits the pebble-parent -- the node whose two children are keys 0 and 1 --
    on 3 of every 8 pops. Keys 0 and 1 are the two long "pebble" strings; the
    sibling comparison of those two is the expensive long-long comparison.

    1-indexed internally (index 0 unused). `pos` maps key -> index.
    `_unpop(v)` grows the heap by one so one forward early-stopping pop sinks
    its sift to node `v` and reproduces the current heap."""
    H = [0] * (N + 2)
    pos = {}
    m = [0]

    def setH(i, key):
        H[i] = key
        pos[key] = i

    def unpop(v):
        mm = m[0]
        e = H[v]
        u = v
        while u > 1:                   # shift the root->v path down one slot
            setH(u, H[u // 2])
            u //= 2
        setH(1, mm)                    # new global max key at the root
        setH(mm + 1, e)                # evicted element -> new last leaf
        m[0] = mm + 1

    def pull(v):
        if m[0] < N:
            unpop(v)

    setH(1, 1)                         # smallest heap: key 1 over key 0
    setH(2, 0)
    m[0] = 2
    while m[0] < N:
        x, y = pos[0], pos[1]
        j = x // 2                     # candidate shared parent of the pebbles
        if (x ^ y) == 1 and j % 4 == 0 and j >= 4 and max(x, y) == m[0]:
            # one gadget period: 8 reverse-pops, 3 of them (the j's) future hits
            for v in (j + 1, j, j + 2, j + 3, j, j):
                pull(v)
            pull(pos[0])               # lift pebble 0 to root, it falls back
            pull(pos[1])               # lift pebble 1, re-pairing them one notch up
        else:
            # bootstrap: nudge the pebbles back to a sibling-aligned frontier
            pull(pos[0])
            if (pos[0] ^ pos[1]) != 1:
                pull(pos[1])
    return H[1:N + 1]                  # 0-indexed heap array of keys 0..N-1


def _rust_steering(payload_len, depth, steer_len):
    """(steering line count, steering byte count) for `depth` forcing levels
    stacked on a payload of `payload_len` lines; each batch value is steer_len
    chars + newline. Mirrors the sizes _build_rust will actually produce."""
    length, lines = payload_len, 0
    for _ in range(depth):
        length, m = _rust_level_length(length)
        lines += m
    return lines, lines * (steer_len + 1)


def gen_rust():
    # Short payload lines are SHORT_LEN chars + newline; keys 0,1 are the two
    # long "pebbles". Solve, by fixed point, for the payload line count N, the
    # forcing depth, and the steering overhead so that: (a) depth exhausts the
    # quicksort limit exactly onto the payload -- depth == 2*floor(log2(total
    # lines)); (b) runtime ~ (3/8) N * L is maximized under the byte budget,
    # i.e. the two longs together use about as many bytes as the short lines
    # (L ~= 3N); and (c) the whole file is exactly FILE_SIZE bytes.
    short_len = RUST_SHORT_LEN
    short_bytes = short_len + 1
    nf_steer = ord(RUST_STEER_FIRST[1]) - ord(RUST_STEER_FIRST[0]) + 1

    N = FILE_SIZE // (2 * short_bytes)      # initial guess (longs ~ shorts)
    depth = 2 * (N.bit_length() - 1)        # 2*floor(log2(N)); refined from total below
    steer_lines = steer_bytes = 0
    for _ in range(100):
        steer_len = _min_length(depth, nf_steer)
        steer_lines, steer_bytes = _rust_steering(N, depth, steer_len)
        total = N + steer_lines
        # depth must equal the forcing budget the real sort derives from the
        # whole input (total lines), not from N -- the two can straddle a power
        # of two, so drive depth from total.
        new_depth = 2 * (total.bit_length() - 1)
        # Budget: 2 longs + newlines + (N-2) short lines + steering == FILE_SIZE.
        # With long bytes == short bytes (L ~= 3N) the file is ~ 2*short_bytes*N.
        new_N = (FILE_SIZE - steer_bytes + short_bytes * 2 - 2) // (2 * short_bytes)
        if new_N == N and new_depth == depth:
            break
        N, depth = new_N, new_depth
    else:
        raise RuntimeError("rust budget did not converge")

    # Exact byte fit: the two pebbles absorb whatever bytes remain.
    short_total = (N - 2) * short_bytes
    long_chars = FILE_SIZE - 2 - short_total - steer_bytes   # p0+p1 (two newlines out)
    assert long_chars > 2, "FILE_SIZE too small for the rust payload"
    p0 = long_chars // 2
    p1 = long_chars - p0
    long0 = "a" * p0                 # key 0: smallest
    long1 = "a" * (p1 - 1) + "b"     # key 1: distinct, > long0, still "a"-led < shorts

    keys = _rust_heap_keys(N)
    def key_str(k):
        if k == 0:
            return long0
        if k == 1:
            return long1
        return short_string(k - 2, short_len, *RUST_PAYLOAD_FIRST)
    payload = [key_str(k) for k in keys]

    lines = _build_rust(payload, depth, steer_len)

    total_bytes = sum(len(s) + 1 for s in lines)
    assert total_bytes == FILE_SIZE, (total_bytes, FILE_SIZE)
    assert len(lines).bit_length() - 1 == (N + steer_lines).bit_length() - 1
    assert depth == 2 * ((len(lines)).bit_length() - 1), "depth must exhaust the limit"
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

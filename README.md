# GCC, Clang, Rust, D and Zig string sorting is quadratically slow

How long should it take to sort 100 MB of strings lexicographically on one CPU? You
would expect a few seconds, and usually you would be right. This repository
builds 100 MB text files that each look utterly ordinary, yet make the standard
sorting routines crawl: **hours** for GCC's, Clang's, D's and Zig's sorts, and
**over an hour** for Rust's `sort_unstable`.

## Summary

On my computer, sorting a specially prepared 100 MB file on a single CPU
(details below):

| Sorter | Time |
| --- | --- |
| GNU `sort` | 21 s |
| libstdc++ `std::sort` | 4 h 1 min |
| libc++ `std::sort` | 8 h 27 min |
| Rust `sort_unstable` | 1 h 10 min |
| D `std.algorithm.sort` | {{D_SLOW_HM}} |
| Zig `std.sort.pdq` | 4 h 22 min |

## The data

Generate all the input files into `data/`:

```
$ make data
```

`data/random.txt` is the baseline: 25 million lines, each three random
lowercase letters. That is exactly 100 MB, which here, and for every file
below, means 100,000,000 bytes.

```
$ wc -lc data/random.txt
 25000000 100000000 data/random.txt
$ head -n 3 data/random.txt
kav
hjf
oed
```

The Unix `sort` command orders it in about twenty seconds on my computer
(`--parallel=1` keeps it on one CPU; by default it would spread the work across
cores):

```
$ /usr/bin/time -f %E sort --parallel=1 data/random.txt > /dev/null
0:21.14
```

## C++ implementation

Let's sort the same way in C++ with `std::sort`. [`src/sort.cpp`](src/sort.cpp)
reads the lines into a vector, sorts them, and prints them back out.

```cpp
// Reads lines from stdin, sorts them with std::sort, writes them to stdout.
#include <algorithm>
#include <iostream>
#include <string>
#include <vector>

int main() {
    std::ios::sync_with_stdio(false);
    std::vector<std::string> lines;
    std::string line;
    while (std::getline(std::cin, line)) {
        lines.push_back(std::move(line));
    }

    std::sort(lines.begin(), lines.end());

    for (const std::string& s : lines) {
        std::cout << s << '\n';
    }
}
```

Compile it with GCC (using libstdc++) and with Clang (using libc++):

```
$ g++-16 -O2 -Wall -Wextra -o bin/sort-libstdc++ src/sort.cpp
$ clang++-23 -stdlib=libc++ -O2 -Wall -Wextra -o bin/sort-libc++ src/sort.cpp
```

## Rust implementation

And the same in Rust with `sort_unstable`, which we can use because sorting
strings does not need a stable sort. [`src/sort.rs`](src/sort.rs) reads the
lines, sorts them, and prints them:

```rust
// Reads lines from stdin, sorts them with sort_unstable (ipnsort), writes them to stdout.
use std::io::{self, BufRead, BufWriter, Write};

fn main() {
    let stdin = io::stdin();
    let mut lines: Vec<String> = stdin.lock().lines().map(Result::unwrap).collect();

    lines.sort_unstable();

    let stdout = io::stdout();
    let mut out = BufWriter::new(stdout.lock());
    for line in &lines {
        out.write_all(line.as_bytes()).unwrap();
        out.write_all(b"\n").unwrap();
    }
}
```

Compile it with the pinned toolchain:

```
$ rustc +1.100.1 -O -o bin/sort-rust src/sort.rs
```

## D implementation

D's standard library sort, Phobos' `sort`, is an introsort too: when the
recursion gets too deep it falls back to heapsort. [`src/sort.d`](src/sort.d)
reads the lines, sorts them, and prints them:

```d
import std.algorithm : sort;
import std.stdio : stdin, stdout;

private char[] slurpStdin()
{
    size_t cap = 1 << 26;
    auto buf = new char[cap];
    size_t len = 0;
    for (;;)
    {
        if (len == cap)
        {
            cap *= 2;
            auto bigger = new char[cap];
            bigger[0 .. len] = buf[0 .. len];
            buf = bigger;
        }
        auto got = stdin.rawRead(buf[len .. cap]);
        if (!got.length)
            break; // end of input
        len += got.length;
    }
    return buf[0 .. len];
}

private char[][] splitLines(char[] text)
{
    size_t count = 0;
    foreach (c; text)
        if (c == '\n')
            ++count;
    if (text.length && text[$ - 1] != '\n')
        ++count;

    auto lines = new char[][count];
    size_t k = 0, start = 0;
    foreach (i, c; text)
    {
        if (c == '\n')
        {
            lines[k++] = text[start .. i];
            start = i + 1;
        }
    }
    if (start < text.length)
        lines[k] = text[start .. $];
    return lines;
}

void main()
{
    auto data = slurpStdin();
    auto lines = splitLines(data);
    
    lines.sort;

    immutable total = !data.length || data[$ - 1] == '\n' ? data.length : data.length + 1;
    auto outBuf = new char[total];
    size_t w = 0;
    foreach (line; lines)
    {
        outBuf[w .. w + line.length] = line;
        w += line.length;
        outBuf[w++] = '\n';
    }
    stdout.rawWrite(outBuf);
}
```

Compile it with the pinned LDC:

```
$ ldc2 -preview=safer -release -O -of=bin/sort-d src/sort.d
```

## Zig implementation

Zig's `std.sort.pdq` is a pattern-defeating quicksort that also falls back to
heapsort when partitions turn out too uneven. [`src/sort.zig`](src/sort.zig)
reads the lines from stdin, sorts them with `std.sort.pdq`, and writes them to
stdout:

```zig
// Reads lines from stdin, sorts them with std.sort.pdq, writes them to stdout.
const std = @import("std");
const Io = std.Io;

fn lessThan(_: void, a: []const u8, b: []const u8) bool {
    return std.mem.lessThan(u8, a, b);
}

pub fn main(init: std.process.Init) !void {
    const gpa = init.arena.allocator();
    const io = init.io;

    var stdin_buffer: [256 * 1024]u8 = undefined;
    var stdin_reader: Io.File.Reader = .init(.stdin(), io, &stdin_buffer);
    var data = try stdin_reader.interface.allocRemaining(gpa, .unlimited);
    if (data.len > 0 and data[data.len - 1] == '\n') data = data[0 .. data.len - 1];

    var lines: std.ArrayList([]const u8) = .empty;
    if (data.len > 0) {
        var it = std.mem.splitScalar(u8, data, '\n');
        while (it.next()) |line| try lines.append(gpa, line);
    }

    std.sort.pdq([]const u8, lines.items, {}, lessThan);

    var stdout_buffer: [256 * 1024]u8 = undefined;
    var stdout_file_writer: Io.File.Writer = .init(.stdout(), io, &stdout_buffer);
    const stdout_writer = &stdout_file_writer.interface;
    for (lines.items) |line| {
        try stdout_writer.writeAll(line);
        try stdout_writer.writeByte('\n');
    }
    try stdout_writer.flush();
}
```

Compile it with the pinned Zig:

```
$ zig build-exe -O ReleaseFast -femit-bin=bin/sort-zig src/sort.zig
```

## Sorting the random file

On the random file all five are quick, even faster than GNU `sort` was on one
CPU:

```
$ /usr/bin/time -f %E ./bin/sort-libstdc++ < data/random.txt > /dev/null
0:06.35

$ /usr/bin/time -f %E ./bin/sort-libc++ < data/random.txt > /dev/null
0:06.40

$ /usr/bin/time -f %E ./bin/sort-rust < data/random.txt > /dev/null
0:06.82

$ /usr/bin/time -f %E ./bin/sort-d < data/random.txt > /dev/null
0:06.85

$ /usr/bin/time -f %E ./bin/sort-zig < data/random.txt > /dev/null
0:05.14
```

## GCC / libstdc++

`data/slow-libstdc++-16.txt` is another 100 MB file, with about the same number
of lines:

```
$ wc -lc data/slow-libstdc++-16.txt
 25000026 100000000 data/slow-libstdc++-16.txt
```

GNU `sort` orders it in a few seconds, even faster than the random one:

```
$ /usr/bin/time -f %E sort --parallel=1 data/slow-libstdc++-16.txt > /dev/null
0:03.21
```

But libstdc++'s `std::sort` takes **four hours**:

```
$ /usr/bin/time -f %E ./bin/sort-libstdc++ < data/slow-libstdc++-16.txt > /dev/null
4:00:47
```

## Clang / libc++

`data/slow-libc++-23.txt` is the corresponding 100 MB file for libc++:

```
$ wc -lc data/slow-libc++-23.txt
 25000110 100000000 data/slow-libc++-23.txt
```

Again `sort` shrugs it off:

```
$ /usr/bin/time -f %E sort --parallel=1 data/slow-libc++-23.txt > /dev/null
0:03.35
```

And again `std::sort` grinds, this time for **more than eight hours**:

```
$ /usr/bin/time -f %E ./bin/sort-libc++ < data/slow-libc++-23.txt > /dev/null
8:26:57
```

## Rust / `sort_unstable`

`data/slow-rust-1.100.txt` is the 100 MB file for Rust. It has fewer, more varied
lines, but GNU `sort` still handles it in a few seconds:

```
$ wc -lc data/slow-rust-1.100.txt
 8408785 100000000 data/slow-rust-1.100.txt
$ /usr/bin/time -f %E sort --parallel=1 data/slow-rust-1.100.txt > /dev/null
0:05.94
```

`sort_unstable`, though, takes **well over an hour**:

```
$ /usr/bin/time -f %E ./bin/sort-rust < data/slow-rust-1.100.txt > /dev/null
1:10:20
```

## D / Phobos

`data/slow-d.txt` is the corresponding 100 MB file for D, with about the same
number of lines as the random one:

```
$ wc -lc data/slow-d.txt
 25000052 100000000 data/slow-d.txt
```

GNU `sort` orders it in a couple of seconds:

```
$ /usr/bin/time -f %E sort --parallel=1 data/slow-d.txt > /dev/null
0:02.60
```

But Phobos' `sort` takes **hours**:

```
$ /usr/bin/time -f %E ./bin/sort-d < data/slow-d.txt > /dev/null
{{D_SLOW}}
```

## Zig / `std.sort.pdq`

`data/slow-zig-0.17.txt` is the file for Zig. It has many more, much shorter
lines than the random one:

```
$ wc -lc data/slow-zig-0.17.txt
 49374885 100000000 data/slow-zig-0.17.txt
```

GNU `sort` still shrugs it off:

```
$ /usr/bin/time -f %E sort --parallel=1 data/slow-zig-0.17.txt > /dev/null
0:05.55
```

And `std.sort.pdq` grinds, for **hours**:

```
$ /usr/bin/time -f %E ./bin/sort-zig < data/slow-zig-0.17.txt > /dev/null
4:21:47
```

## How to reproduce

```
make data    # generate the input files into data/
make         # build the sorters into bin/
make time    # time each sorter on random.txt and on its own slow input
make test    # check the generators against Python ports of the sorts
```

`make time` runs the slow cases, so it takes many hours; `make
time-libstdc++`, `make time-libc++`, `make time-rust`, `make time-d` and
`make time-zig` run one sorter each. `make clean` removes `bin/` and `data/`.

## License

Released under the [`MIT LICENSE`](LICENSE).
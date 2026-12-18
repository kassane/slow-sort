# GCC, Clang and Rust string sorting is quadratically slow

How long should it take to sort 100 MB of strings lexicographically on one CPU? You
would expect a few seconds, and usually you would be right. This repository
builds 100 MB text files that each look utterly ordinary, yet make the standard
sorting routines crawl: **hours** for GCC's and Clang's `std::sort`, and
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

## Sorting the random file

On the random file all three are quick, even faster than GNU `sort` was on one
CPU:

```
$ /usr/bin/time -f %E ./bin/sort-libstdc++ < data/random.txt > /dev/null
0:06.35

$ /usr/bin/time -f %E ./bin/sort-libc++ < data/random.txt > /dev/null
0:06.40

$ /usr/bin/time -f %E ./bin/sort-rust < data/random.txt > /dev/null
0:06.82
```

## GCC / libstdc++

`data/slow-libstdc++-16.txt` is another 100 MB file, with about the same number
of lines of short text:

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

## How to reproduce

```
make data    # generate the input files into data/
make         # build the sorters into bin/
make time    # time each sorter on random.txt and on its own slow input
```

`make time` runs the slow cases, so it takes many hours; `make
time-libstdc++`, `make time-libc++` and `make time-rust` run one sorter each.
`make clean` removes `bin/` and `data/`.

## License

Released under the [`MIT LICENSE`](LICENSE).

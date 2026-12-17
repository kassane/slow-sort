# GCC and Clang `sort<string>`, and Rust `[String]::sort_unstable`, are quadratically slow

How long should it take to sort 10 MB of strings lexicographically on one CPU? You
would expect a second or two, and usually you would be right. This repository
builds 10 MB text files that each look utterly ordinary, yet make the standard
sorting routines crawl: **minutes** for GCC's and Clang's `sort<string>`, and
**tens of seconds** for Rust's `[String]::sort_unstable`.

## Summary

On my computer, sorting a specially prepared 10 MB file on a single CPU
(details below):

| Sorter | Time |
| --- | --- |
| GNU `sort` | 1.9 s |
| libstdc++ `sort<string>` | 2 min 47 s |
| libc++ `sort<string>` | 4 min 14 s |
| Rust `[String]::sort_unstable` | 40 s |

## The data

Generate all the input files into `data/`:

```
$ make data
```

`data/random.txt` is the baseline: 2.5 million lines, each three random
lowercase letters. That is exactly 10 MB, which here, and for every file
below, means 10,000,000 bytes.

```
$ wc -lc data/random.txt
 2500000 10000000 data/random.txt
$ head -n 3 data/random.txt
kav
hjf
oed
```

The Unix `sort` command orders it in about two seconds on my computer
(`--parallel=1` keeps it on one CPU; by default it would spread the work across
cores):

```
$ time sort --parallel=1 data/random.txt > /dev/null

real    0m1.883s
user    0m1.818s
sys     0m0.064s
```

## C++ implementation

Let's sort the same way in C++ with `sort<string>`. [`src/sort.cpp`](src/sort.cpp)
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

And the same in Rust with `[String]::sort_unstable`, which we can use because sorting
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
$ time ./bin/sort-libstdc++ < data/random.txt > /dev/null

real    0m0.606s
user    0m0.519s
sys     0m0.086s

$ time ./bin/sort-libc++ < data/random.txt > /dev/null

real    0m0.725s
user    0m0.627s
sys     0m0.098s

$ time ./bin/sort-rust < data/random.txt > /dev/null

real    0m0.610s
user    0m0.541s
sys     0m0.069s
```

## GCC / libstdc++

`data/evil-libstdc++-16.txt` is another 10 MB file, with about the same number
of lines of short text:

```
$ wc -lc data/evil-libstdc++-16.txt
 2500023 10000000 data/evil-libstdc++-16.txt
```

GNU `sort` orders it in a fraction of a second, even faster than the random one:

```
$ time sort --parallel=1 data/evil-libstdc++-16.txt > /dev/null

real    0m0.306s
user    0m0.235s
sys     0m0.071s
```

But libstdc++'s `sort<string>` takes **nearly three minutes**:

```
$ time ./bin/sort-libstdc++ < data/evil-libstdc++-16.txt > /dev/null

real    2m46.647s
user    2m46.506s
sys     0m0.095s
```

## Clang / libc++

`data/evil-libc++-23.txt` is the corresponding 10 MB file for libc++:

```
$ wc -lc data/evil-libc++-23.txt
 2500096 10000000 data/evil-libc++-23.txt
```

Again `sort` shrugs it off:

```
$ time sort --parallel=1 data/evil-libc++-23.txt > /dev/null

real    0m0.332s
user    0m0.265s
sys     0m0.067s
```

And again `sort<string>` grinds, this time for **over four minutes**:

```
$ time ./bin/sort-libc++ < data/evil-libc++-23.txt > /dev/null

real    4m13.525s
user    4m13.402s
sys     0m0.052s
```

## Rust / `[String]::sort_unstable`

`data/evil-rust-1.100.txt` is the 10 MB file for Rust. It has fewer, more varied
lines, but GNU `sort` still handles it in well under a second:

```
$ wc -lc data/evil-rust-1.100.txt
  854110 10000000 data/evil-rust-1.100.txt
$ time sort --parallel=1 data/evil-rust-1.100.txt > /dev/null

real    0m0.561s
user    0m0.532s
sys     0m0.029s
```

`[String]::sort_unstable`, though, takes **over half a minute**:

```
$ time ./bin/sort-rust < data/evil-rust-1.100.txt > /dev/null

real    0m39.997s
user    0m39.967s
sys     0m0.021s
```

## How to reproduce

```
make data    # generate the input files into data/
make         # build the sorters into bin/
make time    # time each sorter on random.txt and on its own evil input
```

`make time` runs the slow cases, so it takes several minutes; `make
time-libstdc++`, `make time-libc++` and `make time-rust` run one sorter each.
`make clean` removes `bin/` and `data/`.

## License

Released under the [`MIT LICENSE`](LICENSE).

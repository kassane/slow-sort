# slow-sort

Bad inputs for standard-library sorting routines.

## Sorting a file

`data/random.txt` holds 2.5 million lines, each made of 3 random lowercase
letters. That comes to 10 MB. The Unix `sort` command sorts it in about half a
second:

```
$ time sort data/random.txt > /dev/null
real    0m0.522s
```

## Sorting it with `std::sort`

[`src/sort.cpp`](src/sort.cpp) does the same job in C++: it reads the lines into
a `std::vector<std::string>`, calls `std::sort`, and prints the result. The
comparison is the ordinary `<` on strings.

Built with `g++` 16 (libstdc++) and with `clang++` 23 (libc++), it is about as
fast as `sort` on the random file:

| Compiler / standard library | `random.txt` |
| --------------------------- | -----------: |
| `g++` 16 / libstdc++        |       0.62 s |
| `clang++` 23 / libc++       |       0.73 s |

## The bad inputs

Each standard library gets its own input file, made by
[`src/generate.py`](src/generate.py). Like `random.txt`, each file is exactly
10 MB, with about 2.5 million lines. Each one is ordinary text. The comparison
is still the ordinary string `<`, and only the order and content of the lines
were chosen to be bad.

| Compiler / standard library | `random.txt` | Its bad input                           |
| --------------------------- | -----------: | --------------------------------------: |
| `g++` 16 / libstdc++        |       0.62 s | 2 min 53 s (`evil-libstdc++-16.txt`)    |
| `clang++` 23 / libc++       |       0.73 s | 4 min 29 s (`evil-libc++-23.txt`)       |

The same files are nothing special for the Unix `sort` command, which handles
each one in under 0.2 seconds.

## Rust

[`src/sort.rs`](src/sort.rs) does the same with Rust's `sort_unstable` (Rust
1.100). Its file, `evil-rust-1.100.txt`, slows it down only a little: 0.62 s
against 0.47 s on `random.txt`. The approach that works on both C++ libraries
does not carry over, for reasons explained in `src/generate.py`.

## Running it

```
make data   # generate the four 10 MB files into data/
make        # build the three sorters into bin/
make time   # time each sorter on random.txt and on its own bad input
```

The C++ timings above take several minutes each.

# Adversarial inputs for C++'s `std::sort`

How long should it take to sort 10 MB of strings lexicographically on one CPU? A
second or two, you would expect — and usually you would be right. This repository
builds 10 MB text files that each look utterly ordinary, yet make C++'s
`std::sort` take **minutes** instead.

## The data

Generate all the input files into `data/`:

```
$ make data
```

`data/random.txt` is the baseline: 2.5 million lines, each three random
lowercase letters. That is exactly 10 MB.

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

real    0m1.856s
user    0m1.784s
sys     0m0.071s
```

## In C++

Let's implement the same thing in C++ with `std::sort`. [`src/sort.cpp`](src/sort.cpp)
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

On the random file, both libraries are even faster than `sort` was:

```
$ time ./bin/sort-libstdc++ < data/random.txt > /dev/null

real    0m0.597s
user    0m0.512s
sys     0m0.085s

$ time ./bin/sort-libc++ < data/random.txt > /dev/null

real    0m0.755s
user    0m0.648s
sys     0m0.107s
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

real    0m0.331s
user    0m0.264s
sys     0m0.066s
```

But libstdc++'s `std::sort` takes **over three minutes**:

```
$ time ./bin/sort-libstdc++ < data/evil-libstdc++-16.txt > /dev/null

real    3m13.370s
user    3m13.145s
sys     0m0.135s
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

real    0m0.331s
user    0m0.268s
sys     0m0.063s
```

And again `std::sort` grinds, this time for **over four and a half minutes**:

```
$ time ./bin/sort-libc++ < data/evil-libc++-23.txt > /dev/null

real    4m37.624s
user    4m37.523s
sys     0m0.057s
```

## Running it

```
make data    # generate the input files into data/
make         # build the sorters into bin/
make time    # time each sorter on random.txt and on its own evil input
```

`make time` runs the slow cases, so it takes several minutes; `make
time-libstdc++` and `make time-libc++` run one library each. `make clean`
removes `bin/`.

## License

Released under the [`MIT LICENSE`](LICENSE).

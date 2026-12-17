SHELL := /bin/bash

CXX_LIBSTDCXX = g++-16
CXX_LIBCXX    = clang++-23 -stdlib=libc++
CXXFLAGS      = -O2 -Wall -Wextra
RUSTC         = rustc +1.100.1
RUSTFLAGS     = -O
PYTHON        = python3
# wall-clock time, formatted as h:mm:ss
TIME          = /usr/bin/time -f %E

SRC  = src/sort.cpp
DATA = data/random.txt data/evil-libstdc++-16.txt data/evil-libc++-23.txt data/evil-rust-1.100.txt

.PHONY: all clean data time time-libstdc++ time-libc++ time-rust
all: bin/sort-libstdc++ bin/sort-libc++ bin/sort-rust

bin/sort-libstdc++: $(SRC) | bin
	$(CXX_LIBSTDCXX) $(CXXFLAGS) -o $@ $<

bin/sort-libc++: $(SRC) | bin
	$(CXX_LIBCXX) $(CXXFLAGS) -o $@ $<

bin/sort-rust: src/sort.rs | bin
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

bin:
	mkdir -p bin

# Generate all sort inputs into data/ (one run produces all three files).
$(DATA) &: src/generate.py
	$(PYTHON) src/generate.py

data: $(DATA)

# Time each sorter on random data and on its own evil data.
time: time-libstdc++ time-libc++ time-rust

time-libstdc++: bin/sort-libstdc++ data/random.txt data/evil-libstdc++-16.txt
	@echo "libstdc++ on random data:"
	$(TIME) ./bin/sort-libstdc++ < data/random.txt > /dev/null
	@echo "libstdc++ on evil data:"
	$(TIME) ./bin/sort-libstdc++ < data/evil-libstdc++-16.txt > /dev/null

time-libc++: bin/sort-libc++ data/random.txt data/evil-libc++-23.txt
	@echo "libc++ on random data:"
	$(TIME) ./bin/sort-libc++ < data/random.txt > /dev/null
	@echo "libc++ on evil data:"
	$(TIME) ./bin/sort-libc++ < data/evil-libc++-23.txt > /dev/null

time-rust: bin/sort-rust data/random.txt data/evil-rust-1.100.txt
	@echo "rust on random data:"
	$(TIME) ./bin/sort-rust < data/random.txt > /dev/null
	@echo "rust on evil data:"
	$(TIME) ./bin/sort-rust < data/evil-rust-1.100.txt > /dev/null

clean:
	rm -rf bin data

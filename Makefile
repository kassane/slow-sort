SHELL := /bin/bash

CXX_LIBSTDCXX = g++-16
CXX_LIBCXX    = clang++-23 -stdlib=libc++
CXXFLAGS      = -O2 -Wall -Wextra
RUSTC         = rustc +1.100.1
DC            = ldc2
DFLAGS		  = -preview=safer -release -O
RUSTFLAGS     = -O
ZIG           = zig
ZIGFLAGS      = -O ReleaseFast
PYTHON        = python3
# wall-clock time, formatted as h:mm:ss
TIME          = /usr/bin/time -f %E

SRC  = src/sort.cpp
DATA = data/random.txt data/slow-libstdc++-16.txt data/slow-libc++-23.txt \
       data/slow-rust-1.100.txt data/slow-d.txt data/slow-zig-0.17.txt

.PHONY: all clean data test time time-libstdc++ time-libc++ time-rust time-d time-zig
all: bin/sort-libstdc++ bin/sort-libc++ bin/sort-rust bin/sort-d bin/sort-zig

bin/sort-libstdc++: $(SRC) | bin
	$(CXX_LIBSTDCXX) $(CXXFLAGS) -o $@ $<

bin/sort-libc++: $(SRC) | bin
	$(CXX_LIBCXX) $(CXXFLAGS) -o $@ $<

bin/sort-rust: src/sort.rs | bin
	$(RUSTC) $(RUSTFLAGS) -o $@ $<

bin/sort-d: src/sort.d | bin
	$(DC) $(DFLAGS) -of=$@ $<

bin/sort-zig: src/sort.zig | bin
	$(ZIG) build-exe $(ZIGFLAGS) -femit-bin=$@ $<

bin:
	mkdir -p bin

# Generate all sort inputs into data/ (one run produces all six files).
$(DATA) &: src/generate.py
	$(PYTHON) src/generate.py

data: $(DATA)

# Check the generators: exact byte budget, correct order, and the quadratic
# fallback actually being reached (Python ports of the sorts, no toolchains).
test: src/generate.py tests/generate_test.py
	$(PYTHON) tests/generate_test.py

# Time each sorter on random data and on its own slow data.
time: time-libstdc++ time-libc++ time-rust time-d time-zig

time-libstdc++: bin/sort-libstdc++ data/random.txt data/slow-libstdc++-16.txt
	@echo "libstdc++ on random data:"
	$(TIME) ./bin/sort-libstdc++ < data/random.txt > /dev/null
	@echo "libstdc++ on slow data:"
	$(TIME) ./bin/sort-libstdc++ < data/slow-libstdc++-16.txt > /dev/null

time-libc++: bin/sort-libc++ data/random.txt data/slow-libc++-23.txt
	@echo "libc++ on random data:"
	$(TIME) ./bin/sort-libc++ < data/random.txt > /dev/null
	@echo "libc++ on slow data:"
	$(TIME) ./bin/sort-libc++ < data/slow-libc++-23.txt > /dev/null

time-rust: bin/sort-rust data/random.txt data/slow-rust-1.100.txt
	@echo "rust on random data:"
	$(TIME) ./bin/sort-rust < data/random.txt > /dev/null
	@echo "rust on slow data:"
	$(TIME) ./bin/sort-rust < data/slow-rust-1.100.txt > /dev/null

time-d: bin/sort-d data/random.txt data/slow-d.txt
	@echo "D on random data:"
	$(TIME) ./bin/sort-d < data/random.txt > /dev/null
	@echo "D on slow data:"
	$(TIME) ./bin/sort-d < data/slow-d.txt > /dev/null

time-zig: bin/sort-zig data/random.txt data/slow-zig-0.17.txt
	@echo "Zig on random data:"
	$(TIME) ./bin/sort-zig < data/random.txt > /dev/null
	@echo "Zig on slow data:"
	$(TIME) ./bin/sort-zig < data/slow-zig-0.17.txt > /dev/null

clean:
	rm -rf bin data

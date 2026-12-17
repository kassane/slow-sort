CXX_LIBSTDCXX = g++
CXX_LIBCXX    = clang++-23

SRC = src/sort.cpp

.PHONY: all clean
all: bin/sort-libstdc++ bin/sort-libc++

bin/sort-libstdc++: $(SRC) | bin
	$(CXX_LIBSTDCXX) -O2 -Wall -Wextra -o $@ $<

bin/sort-libc++: $(SRC) | bin
	$(CXX_LIBCXX) -O2 -Wall -Wextra -stdlib=libc++ -o $@ $<

bin:
	mkdir -p bin

clean:
	rm -rf bin

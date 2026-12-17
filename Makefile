CXX_LIBSTDCXX = g++
CXX_LIBCXX    = clang++-23 -stdlib=libc++
CXXFLAGS      = -O2 -Wall -Wextra

SRC = src/sort.cpp

.PHONY: all clean data
all: bin/sort-libstdc++ bin/sort-libc++

# Generate all sort inputs into data/.
data:
	python3 src/generate.py

bin/sort-libstdc++: $(SRC) | bin
	$(CXX_LIBSTDCXX) $(CXXFLAGS) -o $@ $<

bin/sort-libc++: $(SRC) | bin
	$(CXX_LIBCXX) $(CXXFLAGS) -o $@ $<

bin:
	mkdir -p bin

clean:
	rm -rf bin

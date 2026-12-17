CXX_GCC   = g++-16
CXX_CLANG = clang++-23
CXXFLAGS ?= -O2 -Wall -Wextra

SRC = src/sort.cpp

.PHONY: all clean
all: bin/sort-gcc bin/sort-clang

# libstdc++ (GCC 16)
bin/sort-gcc: $(SRC) | bin
	$(CXX_GCC) $(CXXFLAGS) -o $@ $<

# libc++ (Clang 23)
bin/sort-clang: $(SRC) | bin
	$(CXX_CLANG) $(CXXFLAGS) -stdlib=libc++ -o $@ $<

bin:
	mkdir -p bin

clean:
	rm -rf bin


SRC = src/sort.cpp

.PHONY: all clean
all: bin/sort-libstdc++ bin/sort-libc++

bin/sort-libstdc++: $(SRC) | bin
	g++ -O2 -Wall -Wextra -o $@ $<

bin/sort-libc++: $(SRC) | bin
	clang++-23 -O2 -Wall -Wextra -stdlib=libc++ -o $@ $<

bin:
	mkdir -p bin

clean:
	rm -rf bin

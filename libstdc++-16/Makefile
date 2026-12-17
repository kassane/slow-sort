CXX = g++-16
CXXFLAGS ?= -O2 -Wall -Wextra

all: sort_heap sort_std

sort_heap: ../c++/sort_heap.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

sort_std: ../c++/sort_std.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

.PHONY: all clean
clean:
	rm -f sort_heap sort_std

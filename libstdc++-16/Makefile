CXX = g++-16
CXXFLAGS ?= -O2 -Wall -Wextra

all: sort_heap sort

sort_heap: ../c++/sort_heap.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

sort: ../c++/sort.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

.PHONY: all clean
clean:
	rm -f sort_heap sort

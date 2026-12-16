CXX = g++-16
CXXFLAGS ?= -O2 -Wall -Wextra

sort: ../c++/sort.cpp
	$(CXX) $(CXXFLAGS) -o $@ $<

.PHONY: clean
clean:
	rm -f sort

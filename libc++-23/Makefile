CXX = clang++-23
CXXFLAGS ?= -O2 -Wall -Wextra

sort: ../c++/sort.cpp
	$(CXX) $(CXXFLAGS) -stdlib=libc++ -o $@ $<

.PHONY: clean
clean:
	rm -f sort

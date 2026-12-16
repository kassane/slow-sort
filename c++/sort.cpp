// Reads lines from stdin, heapsorts them with std::make_heap + std::sort_heap,
// writes them to stdout.
#include <algorithm>
#include <iostream>
#include <string>
#include <vector>

int main() {
    std::ios::sync_with_stdio(false);
    std::vector<std::string> lines;
    std::string line;
    while (std::getline(std::cin, line)) {
        lines.push_back(std::move(line));
    }

    std::make_heap(lines.begin(), lines.end());
    std::sort_heap(lines.begin(), lines.end());

    for (const std::string& s : lines) {
        std::cout << s << '\n';
    }
}

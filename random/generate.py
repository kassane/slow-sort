#!/usr/bin/env python3
"""Write a random input file: 1,000,000 lines of 5 random letters a-z (6 MB)."""
import random
import string
import sys

SEED = 12345
LINES = 1_000_000
LENGTH = 5


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "input.txt"
    rng = random.Random(SEED)
    letters = string.ascii_lowercase
    with open(path, "w") as f:
        for _ in range(LINES):
            f.write("".join(rng.choices(letters, k=LENGTH)) + "\n")


if __name__ == "__main__":
    main()

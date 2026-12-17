#!/usr/bin/env python3
"""Write a random input file: 1,666,666 lines of 5 random letters a-z (10 MB)."""
import random
import string

PATH = "input.txt"
SEED = 12345
LINES = 1_666_666
LENGTH = 5


def main():
    path = PATH
    rng = random.Random(SEED)
    letters = string.ascii_lowercase
    with open(path, "w") as f:
        for _ in range(LINES):
            f.write("".join(rng.choices(letters, k=LENGTH)) + "\n")


if __name__ == "__main__":
    main()

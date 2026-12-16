# AGENTS.md

## Project goal

Build inputs that make a language's **standard library sort** run in
quadratic time.

## Rules

- **Use the real standard library sort.** Call e.g. `std::sort`, `qsort`,
  `Arrays.sort`, `sort.Ints` or `Array.prototype.sort` as shipped. Don't
  reimplement it for the demo. Reimplementing it inside the input generator
  is fine.

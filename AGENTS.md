# AGENTS.md

## Project goal

Build inputs that make a language's **standard library sort** run in
quadratic time. A plain call to
the standard sort, on ordinary data with the default ordering, should take
many minutes. The input alone causes this.

## Rules

- **Use the real standard library sort.** Call e.g. `std::sort`, `qsort`,
  `Arrays.sort`, `sort.Ints` or `Array.prototype.sort` as shipped. Don't
  reimplement it for the demo. Reimplementing it inside the input generator
  is fine.
- **Use an honest comparator.** The demo sorts concrete data, such as
  integers or strings, with the default ordering or a valid strict weak
  ordering. An adversarial comparator (McIlroy, "A Killer Adversary for
  Quicksort") is allowed only in the generator, which writes out a concrete
  input for the demo.
- **One bad input per target, about 1 million elements,** that takes many
  minutes to sort. Report the time taken.
- **Pin the exact version.** Record the vulnerable compiler, runtime or
  library version. If it has been fixed, record the version with the fix and
  link the change.
- **Cite the implementation.** Link the source of the sort being attacked
  and briefly explain why the input works.
- **Don't claim untested results.** Every number must come from a run of the
  code in this repo. If a target isn't vulnerable (e.g. it uses introsort,
  mergesort or timsort), write that down instead of forcing a result.
- **Read the actual sort implementation for the pinned version first.**
  Details like pivot selection, small-array cutoffs and depth limits decide
  whether an attack works.

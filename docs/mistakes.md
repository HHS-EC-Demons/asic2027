# Mistakes and what found each

Our tests had passed with every mistake in our first two tables, so a second column says why.

## In our chip

| What went wrong | Why our tests passed | What found this | What we changed |
|---|---|---|---|
| A `fork` could wait for good while other forks took each free slot | our model copied from our chip which thread runs on which clock, so both waited | reading our source again | [forks take turns](https://github.com/HHS-EC-Demons/asic2027/commit/76f78e3), and [`compare.py`](../test/compare.py) runs small programs at five paces, where pins have to agree |
| A first `mark` looked like an edge on a wire, because of an earlier repair | we had left out programs whose result depends on timing | these five paces | [a first mark is no edge](https://github.com/HHS-EC-Demons/asic2027/commit/d606e3f) |
| A thread from `spawn` kept an old output level while a new one was still pending | our model did so too | a proof for any program | [a new thread takes a pending level](https://github.com/HHS-EC-Demons/asic2027/commit/43dfd24) |

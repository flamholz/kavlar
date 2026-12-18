# MAM source prototype: comparison results

This is an experimental data comparison, not a verified Torah edition, a
scribal ruling, or an instruction to switch Kavlar's default source.

## Inputs and provenance

- Mechon Mamre's cantillated HTML checked into Kavlar, downloaded in 2016.
- [MAM-parsed-plus and MAM-morphhb OSIS][mam] at MAM-basics commit
  `05a0f7355e8f0aeb818df3d21b286fe2c74a21f3`. The OSIS artifact has its
  own update schedule and may lag its source. Its revision header is dated
  2026-11-03.
- [MAM Text-Fabric][tf] at commit
  `db38ddc918fd5d6e47a118f24545bd925975a597`, based on a 2026-10-09
  Wikisource extraction.

MAM's edition is based on the Aleppo Codex and related witnesses. Much of the
Torah portion of the codex is lost, so the edition's text for those portions
is reconstructed from other witnesses. The MAM export has a Yemenite-based
letter text with notes about other scroll traditions; those notes are not
automatically applied by this prototype.

The generated JSON records SHA-256 hashes of the individual input files. MAM
is CC BY-SA 4.0; see [its attribution requirements][mam-license]. Mechon
Mamre's [stated terms][mm-license] require written permission for uses beyond
short quotations. The generated JSON contains MAM text and short Mechon Mamre
contexts; check the applicable rights before sharing it. This project has not
established permission to redistribute Mechon Mamre's files.

## Method and findings

The tool calls the pinned MAM-basics `torah_breaks.projection.read_torah`
reader and saves its ketiv and qere token streams, source-relative token
addresses and typed gaps. This is a **projection**, not a lossless MAM import:
it omits the original template trees, source notes, special-letter metadata
and other editorial apparatus. It is not connected to the TeX compiler.

The comparison strips everything except Hebrew letters alef through tav and
concatenates each book; it uses the ketiv branch where the sources identify
one. It therefore does not check word boundaries, punctuation, pointing,
variant interpretation or verse numbering. All five books match between
MAM-parsed-plus and both the 2016 Mechon Mamre snapshot and MAM Text-Fabric:
**304,801 letters**, across 5,844 MAM verses. The latter is another export of
MAM, not an independent textual authority.

Petuhah and setumah candidates are compared by letter offset in each matching
book, including across chapter boundaries. Other gaps are excluded. Because
Mechon Mamre uses the same marker for song gaps and paragraph-like breaks,
Exodus 15 and Deuteronomy 32, including their boundaries, are excluded from
that comparison. Outside those chapters, seven unmatched markers need
interpretation:

| Location | Candidate difference |
| --- | --- |
| Exodus 20:13 | Mechon Mamre setumah only |
| Leviticus 7:28 | MAM petuhah only |
| Numbers 6:24–25 | Two Mechon Mamre setumah markers only |
| Numbers 10:34–36 | Two Mechon Mamre setumah markers only, around the inverted nuns |
| Deuteronomy 5:17 | Mechon Mamre setumah only |

These are source-marker differences, **not automatically differences in
valid scroll layout**. For Leviticus 7, MAM marks both relevant petuhot and
documents different scroll traditions; selecting a tradition requires
expert review. A MAM-versus-Text-Fabric comparison finds 73 unmatched
paragraph-like markers, all present only in the parsed-plus projection.
Text-Fabric trailers may omit such markers; do not treat absence as a textual
disagreement without inspecting the upstream formats.

Mechon Mamre has 31 verses with explicitly parenthesized pairs under Kavlar's
importer. Text-Fabric has variant features in 64 Torah verses, and the MAM
projection produces different ketiv and qere consonants in 63 verses. The
OSIS export has explicitly tagged variants in 36 BHS-numbered Torah verses.
These counts use different definitions. Excluding Exodus 20, Numbers 25 and
Deuteronomy 5 because numbering may differ, 28 Text-Fabric variant-feature
references have no OSIS explicit variant tag; this includes implicit
variants and is not by itself a data error. The JSON lists the references for
review, including Genesis 14:2, where the 2016 Mechon Mamre source does not
mark an explicit pair.

Current Mechon Mamre downloads were not obtainable in the earlier evaluation,
so no conclusion is made about changes since 2016.

## Tikkun.io prose control

The user identifies the [tikkun.io layout][tikkun] as Davidovich's tikkun.
Its exact provenance needs confirmation: this pinned snapshot has 245
numbered column files, whereas this project's README describes 247 Davidovich
columns. Its repository is MIT-licensed, but its README identifies Sefaria as
the source of its text, whose rights should be checked separately.

The optional integration test compares the projected ketiv and qere against
column 1, lines 8–11 (Genesis 1:6–8) of tikkun.io revision
`57ba104e8de055cf92d3cf6aa91245bd92b34d60`. The lines are ordinary prose
without internal special layout; the block starts after a petuhah. Recorded
MAM token addresses specify each line's start and the exclusive end. The
test's end-to-end slice selects the pointed qere stream, compiles those four
fixed lines through Kavlar's LaTeX template, and checks their generated line
contents against tikkun.io after removing points and treating maqaf and spaces
as word separators. It checks neither pointing nor the distinction between
maqaf and a space.

This verifies a small source-to-LaTeX path with **preselected** line breaks.
It does not show that Kavlar can determine those breaks, justify a column,
handle special passages, or reproduce the full tikkun. The [MAM Torah-breaks
sidecar][torah-breaks] uses tikkun.io-derived anchors but also documents
deliberate layout changes; it is not an independent validation of those
breaks.

To run the control test, first clone the pinned MAM source as below, then:

```sh
git clone https://github.com/akivajgordon/tikkun.io.git ../kavlar-tikkun
git -C ../kavlar-tikkun checkout --detach 57ba104e8de055cf92d3cf6aa91245bd92b34d60
cd source
KAVLAR_MAM_BASICS=../../kavlar-mam-basics KAVLAR_TIKKUN_IO=../../kavlar-tikkun python -m unittest discover -s test -p 'tikkun_control_test.py'
```

The integration test skips if either checkout is unspecified and rejects
other revisions or modifications to the files it reads.

## Reproduce

From the Kavlar repository root, with the Python dependencies listed in the
README installed:

```sh
git clone --filter=blob:none --no-checkout https://github.com/bdenckla/MAM-basics.git ../kavlar-mam-basics
git -C ../kavlar-mam-basics sparse-checkout init --cone
git -C ../kavlar-mam-basics sparse-checkout set py MAM-parsed/plus MAM-morphhb
git -C ../kavlar-mam-basics checkout --detach 05a0f7355e8f0aeb818df3d21b286fe2c74a21f3
git clone https://github.com/MartijnNaaijer/aleppo.git ../kavlar-mam-tf
git -C ../kavlar-mam-tf checkout --detach db38ddc918fd5d6e47a118f24545bd925975a597
python source/mam_prototype.py --mam-basics ../kavlar-mam-basics --text-fabric ../kavlar-mam-tf --output ../mam-audit.json
```

The tool rejects other revisions or modifications to the upstream input
paths, propagates upstream errors for unsupported templates, and records
hashes. It intentionally does not download data or change the compiler's
default source. `mam-audit.json` contains both projected streams and full
review lists; it is not included in this repository.

To run corpus integration alongside the regular tests:

```sh
cd source
KAVLAR_MAM_BASICS=../../kavlar-mam-basics KAVLAR_MAM_TF=../../kavlar-mam-tf python -m unittest discover -s test -p '*_test.py'
```

The next step is a reviewed, lossless edition model and an independently
verified scroll tradition, not promotion of this projection into production.

[mam]: https://github.com/bdenckla/MAM-basics/tree/05a0f7355e8f0aeb818df3d21b286fe2c74a21f3
[tf]: https://github.com/MartijnNaaijer/aleppo/tree/db38ddc918fd5d6e47a118f24545bd925975a597
[mam-license]: https://github.com/bdenckla/MAM-basics/blob/05a0f7355e8f0aeb818df3d21b286fe2c74a21f3/MAM-parsed/LICENSE.md
[mm-license]: https://mechon-mamre.org/copy.htm
[tikkun]: https://github.com/akivajgordon/tikkun.io/tree/57ba104e8de055cf92d3cf6aa91245bd92b34d60/src/data/pages/torah
[torah-breaks]: https://github.com/bdenckla/MAM-basics/blob/05a0f7355e8f0aeb818df3d21b286fe2c74a21f3/Torah-breaks/README.md

# Tests for the nwb-convert Skill

These tests cover the ontology annotation phase (`phases/06-ontology-annotation.md`,
`knowledge/external-resources.md`, and `knowledge/value-meanings.md`). The code under test is the code in those markdown files.
The fixtures extract the fenced code blocks verbatim, so a change to the documentation is a
change to what is tested, and nothing needs to be kept in sync by hand.

## What Is Tested

`test_external_resources.py` builds a small conversion package laid out the way the skill
prescribes, with the lines that load the terms copied from the knowledge file, and runs
a NeuroConv conversion through it. The conversion uses NeuroConv's mock recording, imaging,
and pose estimation interfaces, plus `toy_interfaces.py`, which adds an intracellular
electrode, an optogenetic site, a fiber photometry table with a viral vector injection, and
an EMG electrode group. No source data are needed. The tests check:

- the exact set of references written, across every kind of field the phase covers
- that a value with several terms is not written twice, and that annotated values are unchanged
- HDF5 and Zarr output, a rerun with `overwrite=True`, and `stub_test`
- missing subject, institution, or experimenters, an empty terms file, and maps that fail validation
- the listing script, the checking script, and the Phase 7 snippet
- the standalone HERD across several files
- PyNWB validation, NWB Inspector, and `dandi validate` on an annotated file
- the statements about files written with `configure_and_write_nwbfile` or with PyNWB alone

`test_value_meanings.py` covers the second half of the phase (`knowledge/value-meanings.md`)
the same way. It builds the package with the helper and the hook that calls it, and runs
a conversion through `toy_table_interfaces.py`, which writes a trials table with string,
boolean, integer, numeric, and free-text columns and an events table that already has a
`MeaningsTable`, as a NeuroConv events interface leaves it. The tests check:

- the meanings and HED written for each column, the boolean values, and the recorded schema version
- that an existing `MeaningsTable` keeps its rows and gains the new values and the HED
- that meanings without HED are written without importing `ndx-hed`
- tables and columns a session does not have, and an empty file
- the listing, schema search, validation, and checking scripts, and the Phase 7 snippet
- that every HED string in the phase's example validates without errors or warnings
- the statements the knowledge file makes about the HED schema and about `ndx-hed`
- PyNWB validation of an annotated file

These are skipped when `ndx-hed` is not installed.

`test_best_practices.py` checks `knowledge/nwb-best-practices.md` against the installed NWB
Inspector: every check it names exists, its Validation section names the checks that
`--config dandi` changes, and every check named in Phase 7 is also named there.

`test_lookups.py` runs every `curl` command in the knowledge file against the live
registries, checks the facts the text states about their results, and checks that every URL
in the two files resolves. `test_fetch_paper.py` checks that `tools/fetch_paper.py` resolves a
DOI through the NCBI ID converter without a redirect. These depend on third-party services, so
they only run with `--network`.

## Running

```bash
pip install -r tests/nwb-convert/requirements.txt
pytest tests/nwb-convert
pytest tests/nwb-convert --network
```

The tests need NeuroConv 0.11.0 or later and Python 3.12 or later, because one of them writes a
Zarr file. They pass on NeuroConv 0.11.0 with PyNWB 4.3.0 and HDMF 6.3.0. The `dandi validate`
test is skipped when `dandi` is not installed.

Set `SKILL_REPO` to test a different checkout of the repository than the one the tests are in.

## What Is Not Tested Here

Whether an agent can follow the phase is not something these tests can show. That was
checked by giving a fresh agent the two files and a simulated conversion repository, and
reading what it wrote and where it found the instructions unclear. That check has not been
done yet for the value meanings and HED steps.

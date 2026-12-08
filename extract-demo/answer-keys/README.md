# The sample answer key: eight 10-K filings

These files hold the facts that eight public 10-K filings state, within the finance example bundle's six relations:
496 facts in all. `demo.py score --gold` uses them to say how many facts an extracted graph found. The format and the
matching rule are in `../docs/answer-key-format.md`. `../docs/bring-your-own-documents.md` works through one filing,
Workday, end to end.

**Scores against this key are in-sample.** The finance example bundle (kgspin-blueprint
`examples/finance-10k.v6.3.48.compiled.json`) was fitted on these eight filings and one more, against an earlier
version of this key; the key was corrected afterwards. A score against it says how well the bundle reproduces facts
it was fitted on. It does not say how well the bundle does on a filing
it has not seen.

| File | What |
|---|---|
| `answer-key.json` | The facts, by filing: `{accession: [fact, ...]}` (sha256 `411eeb20ca398054764d758edf019eca8d50702eab33aa50cf5876870af9ad22`). |
| `filings.json` | Each filing: accession, company, ticker, CIK, form, period, and the filer's own names (sha256 `380569d8a01082d293e4ea37e88530beb28cc41434cf8eb14b00c6800876f4e7`). |
| `evidence.json` | The passage each fact was read from, by id, each stored once (sha256 `501f894f053b384d031a9d0b51cf73a0b475fbbe40185f26c5a146f824f3a5e7`). |

`two-passages/` holds a separate, small key: the 23 facts of two of the demo's own Wikipedia passages, for
`../PROMPT.md` (see its README).

**The quoted passages are short excerpts of public SEC filings:** 212 passages of one or two sentences, 47,897
characters in all. No filing's full text ships here; you download the filings from EDGAR.

## The eight filings

All eight are Form 10-K annual reports.

| Company | Ticker | CIK | EDGAR accession number | Period | Facts |
|---|---|---|---|---|---|
| Brunswick Corporation | BC | 14930 | 0000014930-26-000027 | 2025-12-31 | 22 |
| Intel Corporation | INTC | 50863 | 0000050863-26-000011 | 2025-12-27 | 100 |
| BorgWarner Inc. | BWA | 908255 | 0000908255-26-000011 | 2025-12-31 | 26 |
| Fennec Pharmaceuticals Inc. | FENC | 1211583 | 0001104659-26-036182 | 2025-12-31 | 19 |
| Workday, Inc. | WDAY | 1327811 | 0001327811-26-000014 | 2026-01-31 | 60 |
| Axon Enterprise, Inc. | AXON | 1069183 | 0001628280-26-011360 | 2025-12-31 | 167 |
| Ares Management Corporation | ARES | 1176948 | 0001628280-26-011413 | 2025-12-31 | 37 |
| Apogee Therapeutics, Inc. | APGE | 1974640 | 0001974640-26-000002 | 2025-12-31 | 65 |
| **Total** | | | | | **496** |

**Facts per relation:**

| Relation | Facts |
|---|---|
| `offers` | 200 |
| `competes_with` | 184 |
| `holds_position_at` | 52 |
| `is_subsidiary_of` | 35 |
| `acquired` | 22 |
| `divested` | 3 |

## How to fetch a filing and save it so the key applies

1. **Find the filing.** Use EDGAR full-text search, <https://www.sec.gov/edgar/search/>, or the company's filing list
   by its CIK. Open the 10-K with the accession number above, and open its main document (the 10-K itself, not an
   exhibit).
2. **Identify yourself if you script it.** If you download with a script, the SEC asks automated clients to set a
   User-Agent with **your own** name and e-mail address, and to keep under its rate limit (see the SEC's "Accessing
   EDGAR Data" page).
3. **Save the whole document as one UTF-8 `.txt` file.** The key covers the whole filing, so a section alone will
   score low recall. Copying the text from a browser works; so does any HTML-to-text tool.
4. **One filing per run.** Put the file in a folder of its own, with a `protagonists.json` naming the filer (the
   company above) as the file's subject. Extract that folder into one graph, and score it with
   `--filing <ticker>`.

**Your text will not be byte-for-byte ours,** and table layout in particular varies between tools. Expect your counts
to differ a little from the ones in `../docs/bring-your-own-documents.md`. The key matches names, not character
offsets, so it applies to any faithful text of the filing.

## Known issues

A fact can carry a `known_issue` code; a fact can carry several, separated by commas. `score --gold` counts those
facts like the others, and prints the code next to any it missed.

- **a. Some facts are arguably wrong** (`arguably_wrong`, 4 facts). A careful reader may not record these facts from
  their passage:
  - Samsung Biologics `offers` "Samsung Biologics Product": a term defined in a contract, not a product.
  - Capital Solutions Group `is_subsidiary_of` Ares Management Corporation: a business group, not a company.
  - Brunswick Corporation `offers` Garelick: named only in an impairment line.
  - Workday `offers` "financial management application": a generic description.

  These four came from reading a sample of the facts. The rest of the key was not re-read for this.
- **b. Workday's competitors in its "These vendors include …" lists are not recorded as competing with Workday**
  (`vendor_list_filer_missing`, 15 facts). The marked facts are the pairs between the listed vendors. The pairs
  between Workday and each vendor are missing for 8 vendors: ADP, Anaplan, Coupa Software, Dayforce, Microsoft,
  NetSuite, ServiceNow and UKG.
- **c. `holds_position_at` includes past roles, not only current ones** (`possible_past_role`, 7 facts). The marked
  facts are those whose passage uses past-role wording ("previously", "formerly", "served as", "prior to"). This is a
  word match, not a reading, so other facts may also describe past roles.
- **d. A product family and a member of that family are recorded as separate names** (no code). For example, "TASER 10
  CED" and "TASER 10 CEDs". Under exact name matching, one does not match the other.
- **e. A listed competitor that the filer owns is not recorded as competing** (no code), with the filer or with the
  other listed competitors. Example: Dedrone, which Axon owns, appears in Axon's competitor list; its pairs are left
  out of the key.
- **f. Competitor lists hold only a sample of their pairs** (`list_pairs_sampled`, 124 facts, in 12 lists). Companies
  listed together as competitors each compete with every other company on the list, but the key holds only a sample
  of those pairs. The lists hold 3,034 pairs in total, so an edge between two co-listed companies that has no fact in
  the key is not wrong. The same code marks list facts of other relations that were sampled the same way.
- **g. One fact names a subsidiary where the filer is meant** (`filer_named_as_subsidiary`, 1 fact, Fennec
  Pharmaceuticals). The filer's own names in `filings.json` do not include that subsidiary.

**Precision is therefore a lower bound.** Issues b, e and f mean true facts are missing from the key, so an extracted
edge with no fact in the key may still be right. Read it against its sentence before you count it wrong.

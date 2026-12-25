# Reference Validator

Takes a proceedings PDF (many papers in one file) or a single paper, splits it into papers, extracts each paper's
reference list, and checks whether every reference exists in public databases. No guessing: every verdict comes from a
record that was actually retrieved, and each result says where it was found.

## What it does

1. **Split** a proceedings PDF into individual papers.
2. **Extract** the reference list of each paper.
3. **Audit** the extraction (reference count, numbering, in-text citations) so bad extractions are flagged, not hidden.
4. **Verify** each reference, in this order:
   1. exact arXiv ID
   2. exact DOI (CrossRef, DataCite, doi.org)
   3. CrossRef text search (top 5 records, best title match kept)
5. **Label** every reference as Found, Check, Not found or Error, with the source and the kind of record.
6. **Browse and export** everything in a Streamlit app (CSV downloads).

## Results

### Extraction accuracy (arXiv answer key)

| Set | Result |
|---|---|
| Development | 98.9% clean |
| Hold-out | 97.4% found, 71.7% clean overall, median paper 99.7%, ML/NLP papers 93.9% |

### COLING 2025 (all 757 papers, 32,154 references, live lookups, 0 errors)

The extraction audit passed 392 of 757 papers.

| Result | Count | Share |
|---|---|---|
| Found | 25,137 | 78.2% |
| Check | 2,359 | 7.3% |
| Not found | 4,658 | 14.5% |
| Error | 0 | 0% |

Found by: CrossRef search 17,309, arXiv ID 7,798, DOI 30.
Check by: CrossRef search 2,128, arXiv ID 230, DOI 1.

*Not found* does not mean a reference is wrong. It means none of the sources holds a record with that title. By the
wording of the reference:

| Probable kind | Count | Share of not found |
|---|---|---|
| Paper not indexed in these databases | 4,105 | 88.1% |
| Web page | 211 | |
| Report or documentation | 147 | |
| Software or dataset | 111 | |
| Book | 52 | |
| Thesis | 32 | |

The kind is read from the wording of the reference (for example "Ph.D. thesis", "GitHub", "Technical report"). It is
shown as "Probably a ...", never as a fact.

## How a reference is judged

Comparison is by words, not by meaning (no embedding model). The record's title must match the reference text:

- **0.90 or more**: *Found*
- **0.65 to 0.90**: *Check* (compare by eye)
- **below 0.65**: a different paper, so not a match

Extra rules that turn a match into *Check*:

- a short title (4 words or fewer) or an inexact title (below 0.98) must share an author with the record
- such a title whose record lists no authors
- the year differs by more than 1 (not applied to arXiv copies, whose date is that of their latest version)

A failed lookup (timeout, rate limit) is reported as *Error*, never as *Not found*, and is retried.

## Run it

```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m streamlit run app.py
```

Upload a PDF in the app. It splits, extracts, audits and verifies, and shows each reference with its record, source and
kind. Results can be downloaded as CSV.

### Batch scripts

| Script | Purpose |
|---|---|
| `run_batch.py` | Check extraction on a folder of PDFs (no internet needed) |
| `run_export_all.py` | Save all papers, references and audit results in one file the app can open |
| `run_validate_all.py` | Verify every reference in that file (retries failed lookups) |
| `run_report.py` | Build a Word report of all papers and references from the verified file |
| `run_answer_key.py` | Measure extraction accuracy against arXiv answer keys |

## Use it from your own code

```python
from refcheck.api import validate_reference_texts

results = validate_reference_texts(
    ["Vaswani et al. Attention is all you need. NeurIPS 2017."],
    mailto="you@example.com",
)
print(results[0]["status"], results[0]["found_in"], results[0]["record_kind"])
```

Each result holds: `text`, `status` (found / check / not_found / error), `found_in`, `record_kind`, `match_title`,
`authors`, `year`, `venue`, `type`, `doi`, `arxiv_id`, `doi_in_text`, `title_similarity`, `note`, `probable_kind`,
`closest_rejected_record` (not found only) and `error`.

## Project layout

```
refcheck/
  matching.py   title similarity and the match rules
  crossref.py   CrossRef search (top 5, best title match)
  kinds.py      guesses what a not-found reference is (thesis, web page, ...)
  labels.py     "found in" and "record kind" labels
  api.py        validate_reference_texts(...)
  audit.py      extraction audit
  pipeline.py   split and extract
app.py          Streamlit app
run_*.py        batch scripts
```

## Using it on your own PDFs

### One paper (any venue)

1. Start the app: `python -m streamlit run app.py`
2. Upload the paper's PDF.
3. Read the results: each reference gets Found, Check, Not found or Error, with the matched paper title, the source
   (arXiv, DOI, CrossRef) and the kind of record.
4. Download the CSV if you want to keep the results.

### A whole proceedings volume (many papers in one PDF)

1. Upload the proceedings PDF in the app. It splits it into papers, extracts the references of each paper and
   verifies them.
2. Read the **audit summary** first. It lists papers with a suspicious extraction: references cited in the text but
   missing from the list, merged entries, duplicates, too few references, numbering gaps.
3. Check the flagged papers by eye before trusting their numbers. The audit exists so that bad extractions are
   flagged, not hidden.
4. Download the CSV for all papers and references.

The splitting step was built and tested on COLING 2025. For another venue, run one volume first and read the audit
before running the rest. Page headers or paper boundaries in a different layout may need tuning.

### From Python (a list of reference strings)

```python
from refcheck.api import validate_reference_texts

results = validate_reference_texts(reference_strings, mailto="you@example.com")
```

Use your own email in `mailto`. CrossRef asks for one so it can contact you about heavy use.

### Reading the results

- **Found**: a record with the same title (and, where needed, a shared author and a close year) exists.
- **Check**: a close but not certain match. Compare by eye.
- **Not found**: no record with that title. The app says what the reference probably is (paper not indexed, web page,
  software, report, book, thesis). This is not a verdict that it is wrong.
- **Error**: the lookup failed (timeout or rate limit). Run it again.

### What it cannot do

- Scanned PDFs with no text layer (there is no OCR).
- Check that a cited paper supports the claim it is cited for. It checks existence only.
- Work offline. Every lookup needs internet access.

## Limitations

- The accuracy of the Found / Check / Not found decisions has not been measured against a hand-labelled sample. The
  numbers above count outcomes, not correctness. On a comparison paper, the rules rejected look-alike records that a
  looser method accepted.
- *Check* needs a human look. *Not found* is explained by kind, not proven wrong.
- Matching uses titles, authors and years only. It checks that a paper exists, not that it supports a claim.
- Extraction is imperfect: 392 of 757 COLING papers passed the audit. Garbled references can be wrongly *Not found*.
- Lookups need internet access and are limited by the servers' rate limits.
- Only arXiv, DOI and CrossRef are used. Sources such as OpenAlex and Semantic Scholar were tried and left out on
  purpose, so papers indexed only there show as *Not found*.

## License

Add a license of your choice.
# RAG guide (Stage 4)

## What happens to a question
0. **Expand (RAG-Fusion):** the model writes up to 3 alternative search queries using the words an official page would use
   (for example IELTS, TOEFL, "proof of funds"). Each query is searched and the rankings are merged by reciprocal rank fusion.
   If this step fails the plain question is used.
1. **Retrieve:** each query is embedded and compared with every chunk. A filter keeps only chunks from the right country, and,
   when a programme is given, from documents about that programme or country-wide documents. Chunks scoring below
   `RAG_MIN_SCORE` are discarded.
2. **No passages left:** the model is **not called**. The student hears "the documents I have do not say" and gets the nearest
   document links.
3. **Ask:** the model sees numbered passages and works evidence first: it lists the exact quotes (with passage numbers), then writes an
   answer from them, then sets `found`. Python, not the model's `found` flag, decides: no verified quotes means no answer.
4. **Verify (Python):** each quote must appear word for word in its passage (case, line breaks and curly quotes are ignored);
   a quote over 30 words is shortened to its first 30 words (marked `[...]`) if that start is verbatim; every number in the answer must appear in a cited passage. Failures are dropped, and if
   nothing survives the answer is refused with the reason.

What the check does **not** prove (a known limitation, measured in Stage 6): that the whole answer is supported. It proves the quotes are real and the numbers are in
the cited text. That is why the notebook asks you to open a cited page and read it yourself.

## Adding a document
1. Add an entry to `data/doc_sources.json`: `doc_id` (letters, digits, dashes), `title`, `url`, `doc_type`, `country`,
   `programme_ids` (empty for country-wide documents) and `scholarship_ids`.
2. Download it: `uv run python scripts/fetch_docs.py`. If the site blocks it, save it by hand as `raw_docs/<doc_id>.pdf` or `.html`.
3. Rebuild: re-run Notebook 3 section 2, or close the notebook and run `uv run python scripts/build_index.py`.
   The index is saved as plain files in `.state/index/`, and every program loads them into its own in-memory Qdrant. Nothing is
   locked, so the notebooks, `scripts/chat.py` and `scripts/evaluate.py` can all run at the same time. If you rebuild the index in one
   place, the others pick up the new version on their next search; no restart needed.
4. Run `uv run pytest -q`: it checks that the manifest agrees with `data/programmes.json` and `data/scholarships.json`.

## Rules
- Only official pages: university, government, scholarship provider. No blogs, forums or consultancy sites.
- `raw_docs/` and `.state/` are git-ignored. Do not commit or republish the documents; the repository holds only the URL list,
  the code and our own records.
- Scanned PDFs (images of text) have no extractable text and show up as `NO TEXT FOUND`; use the HTML version or type the key
  passage into a `.txt` file named `<doc_id>.txt` and say so in the manifest `note`.

## Bot-check pages
Some sites answer a script with a page like "Access temporarily restricted" instead of the document. The download script and the
index builder both recognise these and refuse to use them (status `BLOCKED PAGE`). Save the real page by hand from your browser.

## Tuning
This embedding model gives most passages 0.5 to 0.8, so the score cut-off is a blunt tool (`RAG_MIN_SCORE` is 0.60). Print scores in
Notebook 3 section 3. If good questions score below the cut-off, lower it a little; if unrelated questions get through, raise it.
The quote and number checks, not the score, are what stop a wrong answer. Chunk size is `CHUNK_SIZE` (900 characters); smaller chunks are more precise, larger ones keep
more context.

## Known limitation: complete and relevant are not the same as verified
The TUM English question showed it: the first answer quoted real sentences (a GMAT rule for one school, a TOEFL score) but left
out the IELTS minimum. Every quote was genuine, yet the answer was incomplete and partly off-topic. Defences so far: the prompt
asks for every option and for dropping other schools' rules, 8 passages are retrieved, and Notebook 3 prints the retrieved passages
(`show_hits=True`) so you can see whether the right chunk reached the model. Always compare an answer with the cited page.

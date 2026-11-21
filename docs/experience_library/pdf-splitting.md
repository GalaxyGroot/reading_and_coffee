# PDF splitting (Stage 1) lessons

Checked against `TE/2026/2026-11-14/TE_2026-11-14.pdf` from Monkfishare/The_Economist (331 pages, 75 articles found).

## What the real PDF looks like
- It is an e-reader (EPUB-style) export, not the print layout: single column, body 16.9pt, headline 21.2pt bold, section cover 25pt, a small bold rubric (11.2pt) above each headline, no printed footers or page numbers.
- Furniture is instead: monospace navigation bars (`| Next | Section menu | Main menu |`), bare URLs (sometimes wrapped over lines), dateline stamps (`Nov 12, 2026 02:09 PM`).
- Contents pages list headlines in the same 21.2pt style, so they look like articles.

## Problems found and fixes
- Headline/body ratio is about 1.25, not 2+: `TITLE_RATIO` is 1.2.
- MuPDF merges side-by-side columns and kicker+headline into one block: lines are regrouped by column and font size before use.
- Navigation, URLs, datelines: dropped by the `NOISE` regex.
- Sentences broken across pages: a paragraph starting lowercase after one that does not end in terminal punctuation is joined.
- Contents/section-cover pages: a headline with no body becomes the section of what follows; short items whose title is made of other articles' titles are dropped.

## Known remaining issues
- A few short leftovers from contents pages (e.g. a headline fragment with about 400 bytes) still become articles.
- Pull quotes and captions are not distinguished from body text.
- Footnote marks appear as stray middle dots.
- The `section` comes from the section cover page; the per-article rubric (e.g. "Our cover") is currently discarded.

## Recurrence rule
Before trusting the splits of a new issue, re-check `TITLE_RATIO` and the `NOISE` regex against 3 sample articles from that issue (headline detected, no nav/URL/dateline text, paragraphs joined across pages). Article ids are `<issue_date>/<slug>`; file paths use only `<slug>.md`, never the id.

You are checking text that was converted from a magazine PDF (The Economist) into Markdown.
The converter cuts text into paragraphs where the PDF breaks lines. Sometimes it cuts in the
middle of a sentence. Below are numbered cases: a paragraph that ends without closing punctuation
(PREV) and the paragraph that follows it (NEXT). NEXT is empty at the end of an article.

For every case decide:
- "join": NEXT continues the sentence that PREV left unfinished (one paragraph was split by the PDF).
- "keep": PREV is complete as written (a subtitle, caption, byline, "Dig deeper"-style label, URL)
  and NEXT really starts a new paragraph.
- "truncated": PREV is cut off and NEXT is not its continuation, or NEXT is empty. Text is missing.

Then propose a FEW general rules, only where the same pattern would clearly repeat in other issues.
Rule kinds:
- {"kind": "keep_exact", "text": "<whole PREV paragraph>", "ids": [..]}  a label that always lacks a full stop
- {"kind": "keep_next", "regex": "<Python regex tested against NEXT>", "ids": [..]}  NEXT always starts a new paragraph
- {"kind": "join_next", "regex": "<Python regex tested against NEXT>", "ids": [..]}  NEXT always continues PREV
Regexes must be short, specific and anchored with ^. A rule must hold for every case in its ids and
must not match any case with the opposite verdict. Skip a rule when unsure; one-off cases need no rule.

Reply with JSON only, no commentary:
{"verdicts": [{"id": 1, "verdict": "join", "reason": "short"}],
 "rules": [{"kind": "join_next", "regex": "^[A-Z]{2,}\\.", "reason": "short", "ids": [3, 7]}]}

CASES:
{{CASES}}

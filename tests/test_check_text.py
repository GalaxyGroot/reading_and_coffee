from scripts.check_text import check_issue, main

GOOD = "\n\n".join(f"Paragraph number {i} is a complete sentence about something real." for i in range(120))


def issue(tmp_path, text):
    d = tmp_path / "2026-11-14"
    d.mkdir()
    (d / "full.md").write_text(text, encoding="utf-8")
    return d


def test_clean_text_passes(tmp_path):
    assert check_issue(issue(tmp_path, GOOD)) == ([], [])


def test_split_sentence_is_an_error(tmp_path):
    bad = GOOD + "\n\nCounting continued in Alaska's close Senate race, where the\n\nDemocrat holds a lead."
    errors, _ = check_issue(issue(tmp_path, bad.replace("Democrat", "democrat")))
    assert any("split across" in e for e in errors)


def test_old_capitalised_split_is_caught_by_the_ratio(tmp_path):
    broken = "\n\n".join("Counting continued in Alaska's close Senate race, where the\n\nDemocrat leads."
                         for _ in range(40))
    errors, warnings = check_issue(issue(tmp_path, GOOD + "\n\n" + broken))
    assert any("end mid-sentence" in e for e in errors) and warnings


def test_few_subtitles_and_urls_are_only_warnings(tmp_path):
    text = GOOD + "\n\nBut not necessarily a financial cataclysm, as the editors argue here\n\nhttps://x.example/a-b"
    errors, warnings = check_issue(issue(tmp_path, text))
    assert errors == [] and len(warnings) == 1


def test_empty_missing_and_garbled(tmp_path):
    assert check_issue(issue(tmp_path, "tiny"))[0]
    assert check_issue(tmp_path / "nope")[0]
    d = tmp_path / "x"
    d.mkdir()
    (d / "full.md").write_text(GOOD + " �", encoding="utf-8")
    assert any("replacement" in e for e in check_issue(d)[0])


def test_cli_exit_codes(tmp_path, capsys):
    assert main([str(issue(tmp_path, GOOD))]) == 0
    assert main([str(tmp_path / "missing")]) == 1


def test_recorded_real_cases_still_behave():
    import json
    from pathlib import Path
    from scripts.pdf_to_md import continues
    cases = json.loads((Path(__file__).parent / "fixtures" / "text_cases.json").read_text(encoding="utf-8"))
    assert len(cases["join"]) > 100 and cases["keep"]
    wrong_join = [c for c in cases["join"] if not continues(c["prev"], c["next"])]
    wrong_keep = [c for c in cases["keep"] if continues(c["prev"], c["next"])]
    assert not wrong_join and not wrong_keep, (wrong_join[:3], wrong_keep[:3])


def test_record_saves_flagged_paragraphs(tmp_path):
    import json
    from scripts.check_text import record_review
    d = issue(tmp_path, GOOD + "\n\nA long sentence that was cut off by the page, so it ends with the\n\nNext paragraph.")
    target = tmp_path / "review.json"
    assert record_review(d, target) == 1
    assert json.loads(target.read_text(encoding="utf-8"))["2026-11-14"][0]["next"].startswith("Next")


def test_acronym_openings_continue_the_sentence_but_caps_headlines_do_not():
    from scripts.pdf_to_md import continues
    prev = "A serious international agenda for the future of this topic should explain how, and"
    for nxt in ("AI safety should explain not only how it", "HBO and Paramount Plus, as planned early",
                "OECD conflates an institutional line", "EU tries to shield its market from rivals.",
                "IMF bail-out in 2028 as its coding industry"):
        assert continues(prev, nxt), nxt
    assert not continues(prev, "THE CLIMATE does not care where the carbon dioxide accumulates")
    assert not continues(prev, "COULD THE news be much more dramatic?")

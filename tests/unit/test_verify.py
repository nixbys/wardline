from wardline.query.verify import verify_citations


def test_empty_answer_is_insufficient_evidence():
    result = verify_citations("", {"chunk_1"})
    assert result.insufficient_evidence
    assert result.text == ""


def test_sentence_with_valid_citation_is_kept():
    answer = "Acme Corp was founded in 2011 [chunk_1]."
    result = verify_citations(answer, {"chunk_1"})

    assert not result.insufficient_evidence
    assert len(result.claims) == 1
    assert result.claims[0].supported_by == ["chunk_1"]
    assert "chunk_1" in result.text


def test_sentence_with_fabricated_citation_is_dropped():
    answer = "Acme Corp was founded in 2011 [chunk_999]."
    result = verify_citations(answer, {"chunk_1"})

    assert result.insufficient_evidence
    assert result.claims == []


def test_mixed_sentences_keep_only_cited_ones():
    answer = "Acme Corp was founded in 2011 [chunk_1]. This sentence has no citation at all."
    result = verify_citations(answer, {"chunk_1"})

    assert not result.insufficient_evidence
    assert len(result.claims) == 1
    assert "no citation at all" not in result.text


def test_citation_bracket_stays_with_its_own_sentence():
    # Regression test: citations were previously shifting onto the *next*
    # sentence when the bracket followed a ". " boundary. This is the format
    # both the mock synthesizer and a real LLM naturally produce.
    answer = "First fact here [chunk_1]. Second fact here [chunk_2]."
    result = verify_citations(answer, {"chunk_1", "chunk_2"})

    assert len(result.claims) == 2
    assert result.claims[0].supported_by == ["chunk_1"]
    assert result.claims[1].supported_by == ["chunk_2"]
    assert "First fact" in result.claims[0].text
    assert "Second fact" in result.claims[1].text


def test_copied_source_markup_counts_as_a_citation():
    v = verify_citations('Lanternly was founded in 2019. [source id="a"]', {"a"})
    assert not v.insufficient_evidence
    assert v.claims[0].supported_by == ["a"]
    assert v.text == "Lanternly was founded in 2019. [a]"
    assert v.confidence == 1.0


def test_trailing_citation_after_full_stop_belongs_to_that_sentence():
    v = verify_citations("Lanternly was founded in 2019. [a] It makes lamps. [b]", {"a", "b"})
    assert [c.supported_by for c in v.claims] == [["a"], ["b"]]


def test_copied_markup_with_unknown_id_is_still_dropped():
    v = verify_citations('Lanternly was founded in 1850. [source id="zz"]', {"a"})
    assert v.insufficient_evidence


def test_bare_id_attribute_counts_as_a_citation():
    v = verify_citations('Lanternly was founded in 2019 [id="chunk_a1"].', {"chunk_a1"})
    assert v.claims[0].supported_by == ["chunk_a1"]


def test_numbered_list_keeps_markers_and_line_breaks():
    raw = (
        "The telescope carries four instruments:\n\n"
        "1. NIRCam, a near-infrared camera [a].\n"
        "2. NIRSpec, a spectrograph [b].\n"
        "3. An instrument with no source."
    )
    result = verify_citations(raw, {"a", "b"})
    assert result.text == "1. NIRCam, a near-infrared camera [a].\n2. NIRSpec, a spectrograph [b]."
    assert [c.supported_by for c in result.claims] == [["a"], ["b"]]
    assert result.confidence == 0.5


def test_bulleted_list_item_with_two_sentences():
    result = verify_citations("- First fact [a]. Unsupported aside.", {"a"})
    assert result.text == "- First fact [a]."


def test_source_tag_with_attributes_still_counts():
    result = verify_citations('A fact [source id="a" title="x"]. Another [id=b, p. 2].', {"a", "b"})
    assert [c.supported_by for c in result.claims] == [["a"], ["b"]]


def test_unclosed_source_tag_is_fast():
    import time

    start = time.monotonic()
    verify_citations("[id=" + "--" * 20000, {"a"})
    verify_citations("[id=-\t" * 20000, {"a"})
    assert time.monotonic() - start < 1

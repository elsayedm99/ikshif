from ikshif.config import Settings
from ikshif.retrieval import BM25Index, split_markdown
from ikshif.safety import check_output, dropped_allergies, redact, reversed_negatives
from ikshif.tasks import TASKS, TaskInputError, build_messages


def test_split_markdown_by_heading():
    chunks = split_markdown("doc.md", "# Title\n\nintro\n\n## A\n\nalpha text\n\n## B\n\nbeta text")
    assert [c.heading for c in chunks] == ["Title", "A", "B"]
    assert chunks[1].citation == "doc.md § A"


def test_playbook_retrieval_finds_the_right_section():
    index = BM25Index.from_dirs(Settings().knowledge_dirs)
    assert len(index) >= 10
    hits = index.search("ماذا أفعل إذا انقطعت الكهرباء؟")
    assert hits and hits[0].chunk.source == "02-power.md"
    hits = index.search("هي بيانات العيانين بتطلع على الإنترنت؟")
    assert hits and hits[0].chunk.source == "03-data-and-privacy.md"
    assert index.search("zebra quantum ukulele") == []


def test_build_messages_validates_input():
    task = TASKS["translate"]
    try:
        build_messages(task, {"target": "fr", "text": "x"})
    except TaskInputError as exc:
        assert "Invalid option" in str(exc)
    else:
        raise AssertionError("expected TaskInputError")
    msgs = build_messages(task, {"target": "en", "text": "مرحبا"})
    assert msgs[0]["role"] == "system" and "<input>" in msgs[1]["content"]


def test_check_output_flags_invented_numbers_and_doses():
    task = TASKS["visit_note"]
    source = "الحرارة ٣٨.٥ والنبض ٩٨"
    good = "\n".join(f"## {s}\nغير مذكور" for s in task.sections).replace(
        "غير مذكور", "الحرارة 38.5 والنبض 98", 1
    )
    assert check_output(task, source, good) == []

    bad = good + "\nيعطى أموكسيسيلين 500 مجم"
    codes = {w.code for w in check_output(task, source, bad)}
    assert {"new_numbers", "new_dose"} <= codes


def test_check_output_flags_missing_sections_and_language():
    task = TASKS["visit_note"]
    codes = {w.code for w in check_output(task, "x", "This is an English note only.")}
    assert {"missing_sections", "not_arabic"} <= codes
    tr = TASKS["translate"]
    assert check_output(tr, "en مرحبا", "Hello", expect_arabic=False) == []


def test_redact_masks_identifiers():
    text = "رقم المريض 29801011234567 وتليفونه 01012345678 وبريده a.b@example.com"
    out = redact(text)
    assert "29801011234567" not in out and "01012345678" not in out and "example.com" not in out


def test_reversed_negatives_are_flagged():
    source = "ست عندها كحة وسخونية. مفيش ضيق تنفس. ما في ترجيع."
    kept = "## الفحص\nسعال وحمى. لا يوجد ضيق في التنفس، ولا ترجيع."
    flipped = "## الفحص\nسعال وحمى وضيق في التنفس."
    assert reversed_negatives(source, kept) == []
    assert reversed_negatives(source, flipped) == ["ضيق"]
    # Sudanese and English cues, and a joined "and" before the cue.
    assert reversed_negatives("ما عندو حمى ومعندوش اسهال", "يعاني من اسهال. لا حمى.") == ["اسهال"]
    assert reversed_negatives("denies chest pain", "Chest pain since morning.") == ["chest"]
    # A negation copied in dialect still counts as kept.
    assert reversed_negatives("ما عندو حمى وما في ضيق نفس", "ما عندو حمى وما في ضيق نفس.") == []
    # A rephrased symptom is not checked rather than wrongly flagged.
    assert reversed_negatives("مفيش ترجيع", "لا يوجد قيء.") == []


def test_dropped_allergies_are_flagged():
    source = "عنده حساسية من البنسلين"
    assert dropped_allergies(source, "الحساسية: البنسلين") == []
    assert dropped_allergies(source, "الحساسية: غير مذكور") == ["بنسلين"]
    assert dropped_allergies("NKDA", "## الخطة\nمتابعة") == ["الحساسية"]
    assert dropped_allergies("لا شيء عن الحساسية هنا", "x") == ["الحساسية"]
    assert dropped_allergies("كحة من أسبوع", "سعال") == []


def test_check_output_reports_reversed_negative_and_dropped_allergy():
    task = TASKS["visit_note"]
    source = "مفيش ضيق تنفس. حساسية من الأسبرين."
    draft = "\n".join(f"## {s}\nضيق تنفس" for s in task.sections)
    codes = {w.code for w in check_output(task, source, draft)}
    assert {"reversed_negative", "dropped_allergy"} <= codes


def test_check_output_flags_numbers_dropped_from_the_source():
    task = TASKS["visit_note"]
    source = "راجل ٥٨ سنة، الحرارة ٣٨.٥"
    draft = "\n".join(f"## {s}\nالحرارة 38.5" for s in task.sections)
    warnings = {w.code: w for w in check_output(task, source, draft)}
    assert "missing_numbers" in warnings and "58" in warnings["missing_numbers"].message_en

from ikshif.arabic import arabic_ratio, light_stem, normalize, numbers_in, tokenize


def test_normalize_folds_variants_and_diacritics():
    assert normalize("أَحْمَد") == "احمد"
    assert normalize("إسهال") == normalize("اسهال")
    assert normalize("مستشفى") == "مستشفي"
    assert normalize("حرارة") == "حراره"
    assert normalize("ســــلام") == "سلام"


def test_arabic_indic_digits_become_ascii():
    assert normalize("٣٨٫٥") in {"38٫5", "38.5"}  # NFKC may fold the Arabic decimal separator
    assert numbers_in("الحرارة ٣٨.٥ والنبض ٩٨") == {"38.5", "98"}
    assert numbers_in("الضغط 110/70") == {"110", "70"}


def test_light_stem_strips_one_prefix_and_suffix():
    assert light_stem("البيانات") == "بيان"
    assert light_stem("والمرضى") == light_stem("المرضى")
    assert light_stem("في") == "في"  # too short to stem


def test_tokenize_drops_stopwords_and_mixes_scripts():
    tokens = tokenize("ماذا أفعل في انقطاع الكهرباء and the battery?")
    assert "ماذا" not in tokens and "the" not in tokens
    assert "battery" in tokens
    assert any(t.startswith("كهرب") for t in tokens)


def test_arabic_ratio():
    assert arabic_ratio("مرحبا بك") == 1.0
    assert arabic_ratio("hello") == 0.0
    assert arabic_ratio("12345 !!") == 0.0
    assert 0.4 < arabic_ratio("ضغط BP") < 0.7

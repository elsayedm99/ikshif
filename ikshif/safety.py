"""Output checks and redaction.

The checks are cheap, deterministic and run on every draft before a clinician
sees it. They cannot prove a draft is correct; they flag the failure modes that
matter most in clinical paperwork, so the reviewer knows where to look.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

from .arabic import arabic_ratio, normalize, numbers_in, to_ascii_digits
from .tasks import Task

# A number followed by a dose or volume unit, in Arabic or English.
_DOSE = re.compile(
    r"\d+(?:[.,]\d+)?\s*(?:mg|mcg|µg|g|ml|iu|units?|مجم|ملغ|ملجم|مج|ميكروجرام|جم|جرام|مل|ملل|وحدة|وحدات)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Warning:
    code: str
    message_ar: str
    message_en: str

    def public(self) -> dict:
        return asdict(self)


def check_output(
    task: Task, source: str, output: str, *, expect_arabic: bool = True
) -> list[Warning]:
    """Return warnings for one draft. ``source`` is the clinician's own text."""
    warnings: list[Warning] = []
    if not output.strip():
        return [Warning("empty", "لم يُنتج النموذج أي نص.", "The model returned no text.")]

    new_numbers = sorted(numbers_in(output) - numbers_in(source), key=_numeric_key)
    # Section numbering such as "1." is harmless, so only flag numbers that are not tiny list indices.
    new_numbers = [
        n for n in new_numbers if not (n.isdigit() and int(n) <= 9 and _is_list_index(output, n))
    ]
    if new_numbers and task.id != "playbook":
        shown = "، ".join(new_numbers[:6])
        warnings.append(
            Warning(
                "new_numbers",
                f"تظهر أرقام غير موجودة في النص الأصلي: {shown}. تحقق منها.",
                f"Numbers not in the source appear in the draft: {', '.join(new_numbers[:6])}. Check them.",
            )
        )

    src_doses = {_norm_dose(d) for d in _DOSE.findall(to_ascii_digits(source))}
    out_doses = {_norm_dose(d) for d in _DOSE.findall(to_ascii_digits(output))}
    if out_doses - src_doses:
        warnings.append(
            Warning(
                "new_dose",
                "تحتوي المسودة على جرعة غير مذكورة في النص الأصلي. لا تعتمدها قبل التحقق.",
                "The draft contains a dose that is not in the source. Do not rely on it before checking.",
            )
        )

    if task.sections:
        missing = [s for s in task.sections if normalize(s) not in normalize(output)]
        if missing:
            warnings.append(
                Warning(
                    "missing_sections",
                    "أقسام ناقصة في المسودة: " + "، ".join(missing),
                    f"{len(missing)} expected section(s) are missing.",
                )
            )

    if expect_arabic and arabic_ratio(output) < 0.6:
        warnings.append(
            Warning(
                "not_arabic",
                "معظم المسودة ليس باللغة العربية.",
                "Most of the draft is not in Arabic.",
            )
        )

    if task.id in _CLINICAL_TASKS:
        lost = sorted(numbers_in(source) - numbers_in(output), key=_numeric_key)
        if lost:
            shown = "، ".join(lost[:6])
            warnings.append(
                Warning(
                    "missing_numbers",
                    f"أرقام من النص الأصلي لا تظهر في المسودة: {shown}. تأكد أنها لم تُحذف.",
                    f"Numbers from the source are missing from the draft: {', '.join(lost[:6])}. Check nothing was dropped.",
                )
            )
        flipped = reversed_negatives(source, output)
        if flipped:
            shown = "، ".join(flipped[:4])
            warnings.append(
                Warning(
                    "reversed_negative",
                    f"كان هذا منفياً في النص الأصلي، لكنه يظهر في المسودة بلا نفي: {shown}. تأكد أن النفي لم يُقلب.",
                    f"Negated in the source but stated without a negation in the draft: {', '.join(flipped[:4])}. Check the negative was not reversed.",
                )
            )
        dropped = dropped_allergies(source, output)
        if dropped:
            shown = "، ".join(dropped)
            warnings.append(
                Warning(
                    "dropped_allergy",
                    f"ذُكرت حساسية في النص الأصلي ولم تُنقل إلى المسودة: {shown}. أضفها قبل التوقيع.",
                    f"An allergy in the source is missing from the draft: {', '.join(dropped)}. Add it before signing.",
                )
            )

    if task.id == "playbook" and "لم أجد" not in output and not re.search(r"\[\d+\]", output):
        warnings.append(
            Warning(
                "no_citation",
                "الإجابة لا تشير إلى أي مقطع من دليل التشغيل.",
                "The answer does not cite the playbook.",
            )
        )
    return warnings


# ---------- reversed negatives and dropped allergies ----------
#
# In published reviews of AI-written clinical notes, a reversed negative ("no
# fever" becoming "fever") is one of the commonest serious errors, and a dropped
# allergy is among the most dangerous. Both are cheap to catch roughly, so we
# flag them for the reviewer. These are heuristics: they look for the same word
# in the draft, so a draft that rephrases a symptom (ترجيع → قيء) is not checked.

_CLINICAL_TASKS = {"visit_note", "referral"}

# Negation cues as they appear after normalize(): Egyptian, Sudanese, MSA, English.
_SOURCE_NEGATION = re.compile(
    r"(?:^|[^\w])و?ب?(?:مفيش|ما ?فيش|مفيهوش|ما ?في(?:ه|ش)?|ما ?فى|لا ?يوجد|لا ?توجد|ليس ?هناك|مافي|"
    r"بدون|من ?غير|ما ?عند(?:و|ه|ها|هم)|معند(?:وش|هاش)|مش ?عند(?:و|ه|ها)|"
    r"ينفي|تنفي|نفي|عدم ?وجود|no|denies|denied|without|nil)\s+(?=([^\s.،؛:,;]+(?:[ \t]+[^\s.،؛:,;]+)?))",
    re.IGNORECASE,
)
_SKIP_WORDS = {
    "اي",
    "اى",
    "any",
    "a",
    "of",
    "من",
    "في",
    "علامات",
    "علامه",
    "اعراض",
    "signs",
    "history",
}
_OUTPUT_NEGATORS = {
    # Dialect negation the model sometimes copies straight from the clinician's text.
    "ما",
    "مافي",
    "ماعندو",
    "ماعندها",
    "معندوش",
    "معندهاش",
    "مش",
    "لا",
    "لم",
    "لن",
    "ليس",
    "ليست",
    "عدم",
    "بدون",
    "دون",
    "ينفي",
    "تنفي",
    "نفي",
    "نفت",
    "نفى",
    "غير",
    "مفيش",
    "خلو",
    "خال",
    "خاليه",
    "سلبي",
    "سلبيه",
    "انعدام",
    "no",
    "not",
    "denies",
    "denied",
    "without",
    "negative",
    "absent",
    "nil",
}
_SENTENCE_SPLIT = re.compile(r"[.\n؛;:!?؟]|،\s*(?=و)")
_WORD = re.compile(r"[\w/]+")
_ALLERGEN = re.compile(
    r"(?:حساسيه|حساسيتها|حساسيته)\s+(?:من|ضد|لل|ل)\s*(\S+)|allerg(?:y|ic)\s+to\s+(\S+)",
    re.IGNORECASE,
)


def _core(word: str) -> str:
    """Strip a leading conjunction or article so «والسخونيه» and «سخونيه» match."""
    for prefix in ("وال", "بال", "فال", "لل", "ال", "و", "ب"):
        if word.startswith(prefix) and len(word) - len(prefix) >= 3:
            return word[len(prefix) :]
    return word


def _negated_terms(source: str) -> list[str]:
    terms: list[str] = []
    for match in _SOURCE_NEGATION.finditer(normalize(source)):
        words = [w for w in _WORD.findall(match.group(1)) if w not in _SKIP_WORDS]
        if words and len(_core(words[0])) >= 3 and not words[0].isdigit():
            terms.append(_core(words[0]))
    return list(dict.fromkeys(terms))


def reversed_negatives(source: str, output: str) -> list[str]:
    """Terms the clinician negated that the draft mentions only without a negation."""
    sentences = [_WORD.findall(s) for s in _SENTENCE_SPLIT.split(normalize(output))]
    flipped: list[str] = []
    for term in _negated_terms(source):
        seen = negated = False
        for words in sentences:
            for i, word in enumerate(words):
                if term not in _core(word) or len(word) > len(term) + 5:
                    continue
                seen = True
                window = {w[1:] if w.startswith("و") else w for w in words[max(0, i - 6) : i]}
                window |= set(words[i + 1 : i + 3]) | set(words[max(0, i - 6) : i])
                if window & _OUTPUT_NEGATORS:
                    negated = True
        if seen and not negated:
            flipped.append(term)
    return flipped


def dropped_allergies(source: str, output: str) -> list[str]:
    """Allergies in the clinician's text that the draft leaves out."""
    src, out = normalize(source), normalize(output)
    if not re.search(r"حساسي|allerg|nkda", src):
        return []
    missing: list[str] = []
    for match in _ALLERGEN.finditer(src):
        allergen = _core((match.group(1) or match.group(2)).strip(".,،"))
        if len(allergen) >= 3 and allergen not in out:
            missing.append(allergen)
    if not missing and not re.search(r"حساسي|allerg", out):
        missing.append("الحساسية")
    return missing


def _numeric_key(n: str) -> float:
    try:
        return float(n)
    except ValueError:
        return 0.0


def _is_list_index(text: str, n: str) -> bool:
    return bool(re.search(rf"(?m)^\s*{re.escape(n)}[.)-]\s", to_ascii_digits(text)))


def _norm_dose(d: str) -> str:
    return re.sub(r"\s+", "", d.lower().replace(",", "."))


_EG_MOBILE = re.compile(r"(?<!\d)(?:\+?20|0)1[0125]\d{8}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
_LONG_ID = re.compile(r"(?<!\d)\d{10,}(?!\d)")
_OTHER_PHONE = re.compile(r"\+\d[\d\s-]{7,}\d")


def redact(text: str) -> str:
    """Mask phone numbers, e-mail addresses and long ID numbers (for example Egypt's 14-digit national ID).

    By default Ikshif stores no patient text. Redaction protects the one
    exception, consented corrections, and anything that might reach a log line.
    """
    text = to_ascii_digits(text)
    text = _EMAIL.sub("[email]", text)
    text = _EG_MOBILE.sub("[phone]", text)
    text = _OTHER_PHONE.sub("[phone]", text)
    return _LONG_ID.sub("[id]", text)

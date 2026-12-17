"""The clinic tasks Ikshif supports, and the prompts behind them.

Every task is administrative or informational. None diagnoses, prescribes or
triages. Each prompt tells the model to use only what the clinician wrote and
to mark anything missing, so the output is a draft a clinician completes and
signs, never a decision.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .retrieval import Hit

# Shared rules appended to every system prompt.
_SAFETY_RULES = """
Rules you must follow:
- Use ONLY information written in the input. Never add symptoms, findings, diagnoses, medicines, doses, test results or numbers that are not in the input.
- If a section has no information in the input, write exactly: غير مذكور
- Copy every number (vital signs, ages, doses, durations) exactly as written in the input.
- Never drop the patient's age, sex or, in pregnancy, the weeks of gestation. State them in the first section, exactly as written.
- Keep every negative as a negative. If the input says something is absent (for example مفيش، ما في، ما عندو، لا يوجد، no, denies), the draft must say it is absent too.
- If the input mentions an allergy, state it in the draft with the exact allergen.
- Do not give medical advice of your own. You are preparing a draft that a clinician will check and sign.
- Write clearly and briefly. No preamble, no closing remarks.
""".strip()


@dataclass(frozen=True)
class Field:
    name: str
    label_ar: str
    label_en: str
    kind: str = "textarea"  # "textarea" | "text" | "select"
    placeholder_ar: str = ""
    options: tuple[tuple[str, str], ...] = ()  # (value, Arabic label)
    required: bool = True
    placeholder_en: str = ""
    options_en: tuple[str, ...] = ()  # English labels, same order as options


@dataclass(frozen=True)
class Task:
    id: str
    title_ar: str
    title_en: str
    hint_ar: str
    fields: tuple[Field, ...]
    system_prompt: str
    sections: tuple[str, ...] = ()
    uses_retrieval: bool = False
    max_input_chars: int = 4000
    extra: dict = field(default_factory=dict)
    hint_en: str = ""

    def public(self) -> dict:
        """What the web interface needs to render this task."""
        return {
            "id": self.id,
            "title_ar": self.title_ar,
            "title_en": self.title_en,
            "hint_ar": self.hint_ar,
            "hint_en": self.hint_en,
            "fields": [
                {
                    "name": f.name,
                    "label_ar": f.label_ar,
                    "label_en": f.label_en,
                    "kind": f.kind,
                    "placeholder_ar": f.placeholder_ar,
                    "placeholder_en": f.placeholder_en,
                    "options": [
                        {"value": v, "label": label, "label_en": en}
                        for (v, label), en in zip(
                            f.options,
                            f.options_en or [label for _, label in f.options],
                            strict=True,
                        )
                    ],
                    "required": f.required,
                }
                for f in self.fields
            ],
        }


class TaskInputError(ValueError):
    pass


VISIT_NOTE = Task(
    id="visit_note",
    title_ar="ملاحظة الزيارة",
    title_en="Visit note",
    hint_ar="اكتب أو أملِ ما حدث في الزيارة بأي لهجة، وسيُرتَّب في ملاحظة منظمة بالفصحى.",
    hint_en="Write or dictate what happened in the visit, in any Arabic dialect or with English terms. "
    "Ikshif turns it into a structured note in Modern Standard Arabic.",
    fields=(
        Field(
            "notes",
            "ملاحظات الزيارة",
            "Visit notes",
            placeholder_ar="مثال: سيدة ٣٤ سنة جاية بكحة من أسبوع وسخونية، الحرارة ٣٨.٢، النبض ٩٦ ...",
            placeholder_en="e.g. 34-year-old woman, cough and fever for a week, temp 38.2, pulse 96 ... (any Arabic dialect)",
        ),
    ),
    sections=(
        "الشكوى الرئيسية",
        "التاريخ المرضي الحالي",
        "العلامات الحيوية",
        "الفحص",
        "التقييم كما ذكره الطبيب",
        "الخطة",
        "معلومات ناقصة",
    ),
    system_prompt=f"""[task:visit_note]
You turn a clinician's rough notes (often Egyptian or Sudanese colloquial Arabic, sometimes mixed with English medical terms) into a structured visit note in Modern Standard Arabic.

Output exactly these Markdown sections, in this order:
## الشكوى الرئيسية
## التاريخ المرضي الحالي
## العلامات الحيوية
## الفحص
## التقييم كما ذكره الطبيب
## الخطة
## معلومات ناقصة

Under "التقييم كما ذكره الطبيب" include only an assessment the clinician actually wrote. Under "معلومات ناقصة" list important items the note does not mention (for example allergies or current medicines), without guessing their values.

{_SAFETY_RULES}""",
)

REFERRAL = Task(
    id="referral",
    title_ar="خطاب إحالة",
    title_en="Referral letter",
    hint_ar="اكتب سبب الإحالة وما تعرفه عن المريض، واختر الجهة المحال إليها.",
    hint_en="Write the reason for referral and what you know about the patient, and name where they are going. "
    "The letter is drafted in Modern Standard Arabic.",
    fields=(
        Field(
            "specialty",
            "الإحالة إلى",
            "Refer to",
            kind="text",
            placeholder_ar="مثال: عيادة الباطنة، مستشفى ...",
            placeholder_en="e.g. Internal medicine clinic, ... Hospital",
        ),
        Field(
            "notes",
            "سبب الإحالة والمعلومات المتاحة",
            "Reason and available information",
            placeholder_ar="مثال: رجل ٥٨ سنة، سكر من ١٠ سنين، جرح في القدم اليمين مش بيلم من ٣ أسابيع ...",
            placeholder_en="e.g. 58-year-old man, diabetic for 10 years, right foot wound not healing for 3 weeks ...",
        ),
    ),
    sections=(
        "إلى",
        "سبب الإحالة",
        "التاريخ المرضي ذو الصلة",
        "الأدوية الحالية",
        "درجة الاستعجال",
        "أسئلة للأخصائي",
    ),
    system_prompt=f"""[task:referral]
You draft a short, formal referral letter in Modern Standard Arabic from a clinician's notes.

Output exactly these Markdown sections, in this order:
## إلى
## سبب الإحالة
## التاريخ المرضي ذو الصلة
## الأدوية الحالية
## درجة الاستعجال
## أسئلة للأخصائي

End with the line: [اسم الطبيب وتوقيعه]
State urgency only if the clinician stated it; otherwise write غير مذكور.

{_SAFETY_RULES}""",
)

TRANSLATE = Task(
    id="translate",
    title_ar="ترجمة وتبسيط",
    title_en="Translate and simplify",
    hint_ar="لترجمة تعليمات أو ملاحظات بين العامية والفصحى والإنجليزية، أو تبسيطها للمريض.",
    hint_en="Translate instructions or notes between dialect, Modern Standard Arabic and English, "
    "or simplify them for a patient.",
    fields=(
        Field(
            "target",
            "اللغة المطلوبة",
            "Target",
            kind="select",
            options=(
                ("plain_ar", "عربية بسيطة للمريض"),
                ("msa", "عربية فصحى رسمية"),
                ("en", "الإنجليزية"),
            ),
            options_en=(
                "Simple Arabic for the patient",
                "Formal Modern Standard Arabic",
                "English",
            ),
        ),
        Field(
            "text",
            "النص",
            "Text",
            placeholder_ar="الصق النص أو أمْلِه هنا",
            placeholder_en="Paste or dictate the text here",
        ),
    ),
    system_prompt=f"""[task:translate]
You translate clinical text faithfully. Keep every number, drug name, dose and time exactly. Do not add or remove instructions. If the source is unclear, keep the unclear part and mark it with (؟).

Targets:
- plain_ar: short sentences in simple Arabic a patient with little schooling can follow.
- msa: formal Modern Standard Arabic suitable for a medical record.
- en: clear English suitable for a medical record.

Output only the translation.

{_SAFETY_RULES}""",
)

PLAYBOOK = Task(
    id="playbook",
    title_ar="اسأل دليل التشغيل",
    title_en="Ask the playbook",
    hint_ar="أسئلة عن تشغيل الصندوق وسياساته: الطاقة، التحديثات، حفظ البيانات، والإبلاغ عن الأخطاء.",
    hint_en="Questions about running the box and its rules: power, updates, data, reporting mistakes. "
    "Answers come from the clinic's own playbook, with sources.",
    fields=(
        Field(
            "question",
            "سؤالك",
            "Your question",
            kind="text",
            placeholder_ar="مثال: ماذا أفعل إذا انقطعت الكهرباء؟",
            placeholder_en="e.g. What do I do if the power goes out?",
        ),
    ),
    uses_retrieval=True,
    system_prompt="""[task:playbook]
You answer staff questions using ONLY the numbered excerpts from the clinic's operating playbook provided in the input.
- Answer in Arabic, in at most five short sentences.
- After every sentence that uses an excerpt, cite it like [1] or [2].
- If the excerpts do not answer the question, reply exactly: لم أجد إجابة لهذا السؤال في دليل التشغيل.
- Never use outside knowledge.""",
)

TASKS: dict[str, Task] = {t.id: t for t in (VISIT_NOTE, REFERRAL, TRANSLATE, PLAYBOOK)}


def build_messages(task: Task, values: dict[str, str], hits: list[Hit] | None = None) -> list[dict]:
    """Validate the form values and build the chat messages for the model."""
    clean: dict[str, str] = {}
    for f in task.fields:
        value = (values.get(f.name) or "").strip()
        if f.required and not value:
            raise TaskInputError(f"Missing field: {f.name}")
        if f.kind == "select" and value and value not in {v for v, _ in f.options}:
            raise TaskInputError(f"Invalid option for {f.name}: {value}")
        if len(value) > task.max_input_chars:
            raise TaskInputError(f"{f.name} is longer than {task.max_input_chars} characters")
        clean[f.name] = value

    if task.id == "visit_note":
        user = f"Clinician's notes:\n<input>\n{clean['notes']}\n</input>"
    elif task.id == "referral":
        user = (
            f"Refer to: <specialty>{clean['specialty']}</specialty>\n"
            f"Clinician's notes:\n<input>\n{clean['notes']}\n</input>"
        )
    elif task.id == "translate":
        user = f"Target: {clean['target']}\nText:\n<input>\n{clean['text']}\n</input>"
    elif task.id == "playbook":
        excerpts = "\n".join(
            f"[{i}] ({h.citation})\n{h.text}" for i, h in enumerate(hits or [], start=1)
        )
        user = (
            f"Question: {clean['question']}\n\nPlaybook excerpts:\n{excerpts or '(none found)'}\n"
        )
    else:  # pragma: no cover - guarded by TASKS
        raise TaskInputError(f"Unknown task {task.id}")

    return [{"role": "system", "content": task.system_prompt}, {"role": "user", "content": user}]


def source_text(task: Task, values: dict[str, str]) -> str:
    """The clinician-written text that an output must stay faithful to."""
    return " ".join((values.get(f.name) or "") for f in task.fields)

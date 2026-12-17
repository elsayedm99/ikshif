// Ikshif web client. Plain JavaScript, no build step, no network calls beyond the box itself.
// Model output is always inserted as text (never as HTML), so a draft can never inject markup.
"use strict";

const $ = (id) => document.getElementById(id);
const state = {
  tasks: [],
  current: null,
  runId: null,
  text: "",
  busy: false,
  correctionsEnabled: false,
  demo: false,
  lang: "ar",
  langChosen: false, // true once the visitor or the URL picks a language
};

// Made-up examples for the hosted demo, written the way clinicians in Egypt and Sudan write.
const EXAMPLES = {
  visit_note: {
    notes:
      "ولد عمرو ٧ سنين، أمو جات بيهو عشان كحة من ٥ يوم. ما عندو حمى وما في ضيق نفس. " +
      "الحرارة ٣٧ والنبض ١٠٢. أمو قالت عندو حساسية من البنسلين. الصدر نضيف. " +
      "الخطة: سوائل دافية ومتابعة بعد أسبوع لو ما اتحسن.",
  },
  referral: {
    specialty: "عيادة النسا والتوليد",
    notes:
      "ست ٣٠ سنة حامل في الشهر السابع، الضغط ١٥٠/١٠٠ مرتين النهارده، عندها صداع ومفيش زغللة. " +
      "مفيش ورم في الرجلين. عندها حساسية من الأسبرين. محتاجة تتحول للنسا والتوليد النهارده.",
  },
  playbook: { question: "أعمل إيه لو الكهربا قطعت والصندوق شغال على البطارية؟" },
};

// Interface text in both languages. Drafts themselves stay in Arabic: that is the clinic's record.
const STRINGS = {
  ar: {
    skip: "تخطَّ إلى المحتوى",
    lang_btn: "English",
    demo_strong: "نسخة تجريبية على الإنترنت. اكتب ملاحظات مختلَقة فقط، ولا تُدخل بيانات أي مريض.",
    demo_more:
      "في العيادة يعمل «اكشف» دون إنترنت على جهاز العيادة، ولا يخرج أي نص منها. هنا تُرسَل النصوص إلى نسخة سحابية من نموذج مفتوح.",
    brand: "اكشف",
    mode_offline: "يعمل دون إنترنت",
    mode_demo: "نسخة تجريبية",
    chip_model_loading: "النموذج…",
    chip_power_loading: "الطاقة…",
    chip_mock: "وضع تجريبي (بدون نموذج)",
    chip_demo_model: "نموذج مفتوح · سحابي للتجربة",
    chip_ok: "النموذج يعمل",
    chip_bad: "النموذج غير متصل",
    box_offline: "الصندوق غير متصل",
    power_battery: "بطارية",
    power_mains: "كهرباء",
    power_unknown: "الطاقة: غير معروفة",
    power_eco: " · وضع التوفير",
    today: (d, s) => "اليوم: " + d + " مسودة · " + s + " موقّعة",
    tabs_aria: "المهام",
    steps_aria: "خطوات العمل",
    step_write: "اكتب",
    step_review: "راجع وصحّح",
    step_sign: "وقّع وانسخ",
    dictation: "للإملاء الصوتي استخدم زر الميكروفون في لوحة مفاتيح هاتفك.",
    example_btn: "جرّب مثالاً مختلَقاً",
    run_btn: "إنشاء المسودة",
    clear_btn: "مسح",
    output_title: "مسودة",
    draft_note: "يجب أن يراجعها الطبيب ويوقّعها قبل استخدامها. ليست تشخيصاً.",
    warnings_title: "نقاط تحتاج إلى تحقق",
    no_warnings: "لم تجد الفحوص التلقائية ما يستدعي التنبيه. راجع المسودة كاملة مع ذلك.",
    citations_title: "المصادر من دليل التشغيل",
    edit_label: "صحّح المسودة هنا. هذا هو النص الذي سيُنسخ.",
    signoff_label: "راجعتُ المسودة وصحّحتُها، وأتحمّل مسؤولية محتواها.",
    copy_btn: "نسخ النص",
    copied: "تم النسخ",
    contribute_title: "ساهم بالتصحيح في بيانات العيادة",
    contribute_why:
      "تصحيحاتك تعلّم النماذج العربية القادمة. تملكها العيادات، ولا تُشارَك إلا بشروط التعاونية، ويمكن للمريض سحبها في أي وقت.",
    consent_label: "وافق المريض على حفظ هذا التصحيح لتحسين النماذج، وأُخبر أنه يستطيع سحبه برقم الإيصال.",
    deid_label: "حذفتُ الاسم وكل التفاصيل التي قد تكشف هوية المريض.",
    contribute_btn: "احفظ التصحيح",
    withdraw_open: "سحب تصحيح برقم الإيصال",
    open_source: "مفتوح المصدر",
    not_device: "ليس جهازاً طبياً",
    privacy_demo: "نسخة تجريبية: لا تحفظ النصوص، لكنها تُرسَل إلى نموذج سحابي. استخدم ملاحظات مختلَقة فقط.",
    privacy_corrections:
      "لا يُحفَظ أي نص خاص بالمريض، إلا التصحيحات التي وافق عليها المريض بعد حذف بياناته. يعمل كل شيء داخل العيادة.",
    privacy_default: "لا يُحفَظ أي نص خاص بالمريض على هذا الجهاز. يعمل كل شيء داخل العيادة.",
    pin_title: "رمز الدخول",
    pin_text: "أدخل رمز العيادة للمتابعة.",
    pin_error: "الرمز غير صحيح.",
    pin_btn: "دخول",
    withdraw_title: "سحب تصحيح",
    withdraw_text: "أدخل رقم الإيصال الذي حصل عليه المريض. سيُحذف التصحيح نهائياً.",
    receipt_aria: "رقم الإيصال",
    withdraw_btn: "حذف نهائي",
    close: "إغلاق",
    preparing: "جارٍ التحضير…",
    draft_failed: "تعذّر إنشاء المسودة: ",
    eco_on: "وضع التوفير مفعّل: ستكون المسودة أقصر لتوفير البطارية.",
    queued: "في الانتظار: يُجهَّز طلب آخر الآن.",
    backend_unavailable: "النموذج المحلي لا يستجيب. تأكد من تشغيله (انظر دليل التشغيل).",
    done: (s) => "اكتملت المسودة في " + s + " ثانية.",
    receipt_saved: "حُفظ التصحيح. رقم الإيصال للمريض: ",
    save_failed: "تعذّر حفظ التصحيح: ",
    withdrawn: "حُذف التصحيح نهائياً.",
    no_receipt: "لا يوجد تصحيح بهذا الرقم.",
    unreachable: "تعذّر الاتصال بالصندوق.",
    input_too_long: "النص أطول من المسموح به في النسخة التجريبية.",
    rate_limited: "طلبات كثيرة في دقيقة واحدة. انتظر قليلاً ثم حاول مرة أخرى.",
    task_disabled: "هذه المهمة غير مفعّلة على هذا الجهاز.",
  },
  en: {
    skip: "Skip to content",
    lang_btn: "العربية",
    demo_strong: "Online demo. Use made-up notes only; never enter real patient details.",
    demo_more:
      "In a clinic, Ikshif runs offline on the clinic's own computer and no text leaves it. Here, text is sent to a cloud copy of an open model.",
    brand: "Ikshif",
    mode_offline: "Works offline",
    mode_demo: "Online demo",
    chip_model_loading: "Model…",
    chip_power_loading: "Power…",
    chip_mock: "Mock mode (no model)",
    chip_demo_model: "Open model · cloud demo",
    chip_ok: "Model running",
    chip_bad: "Model offline",
    box_offline: "Box offline",
    power_battery: "Battery",
    power_mains: "Mains",
    power_unknown: "Power: unknown",
    power_eco: " · Eco mode",
    today: (d, s) => "Today: " + d + " drafts · " + s + " signed",
    tabs_aria: "Tasks",
    steps_aria: "Steps",
    step_write: "Write",
    step_review: "Review and correct",
    step_sign: "Sign and copy",
    dictation: "To dictate, use the microphone key on your phone's keyboard.",
    example_btn: "Try a made-up example",
    run_btn: "Draft it",
    clear_btn: "Clear",
    output_title: "Draft",
    draft_note: "A clinician must review and sign it before use. It is not a diagnosis.",
    warnings_title: "Points to check",
    no_warnings: "The automatic checks found nothing to flag. Read the whole draft anyway.",
    citations_title: "Sources from the playbook",
    edit_label: "Correct the draft here. This is the text that will be copied.",
    signoff_label: "I have reviewed and corrected this draft and take responsibility for its content.",
    copy_btn: "Copy text",
    copied: "Copied",
    contribute_title: "Add this correction to the clinic's dataset",
    contribute_why:
      "Your corrections teach future Arabic models. Clinics own them, they are shared only on the cooperative's terms, and the patient can withdraw them at any time.",
    consent_label:
      "The patient agreed to keep this correction to improve models, and was told they can withdraw it with the receipt code.",
    deid_label: "I removed the name and every detail that could identify the patient.",
    contribute_btn: "Save correction",
    withdraw_open: "Withdraw a correction by receipt code",
    open_source: "open source",
    not_device: "not a medical device",
    privacy_demo: "Demo: text is not stored, but it is sent to a cloud model. Use made-up notes only.",
    privacy_corrections:
      "No patient text is stored, except corrections the patient agreed to, with identifying details removed. Everything runs inside the clinic.",
    privacy_default: "No patient text is stored on this device. Everything runs inside the clinic.",
    pin_title: "Clinic PIN",
    pin_text: "Enter the clinic PIN to continue.",
    pin_error: "Wrong PIN.",
    pin_btn: "Enter",
    withdraw_title: "Withdraw a correction",
    withdraw_text: "Enter the patient's receipt code. The correction will be deleted permanently.",
    receipt_aria: "Receipt code",
    withdraw_btn: "Delete permanently",
    close: "Close",
    preparing: "Preparing…",
    draft_failed: "Could not create the draft: ",
    eco_on: "Eco mode is on: the draft will be shorter to save battery.",
    queued: "Waiting: another request is being drafted.",
    backend_unavailable: "The local model is not responding. Check that it is running (see the playbook).",
    done: (s) => "Draft ready in " + s + " s.",
    receipt_saved: "Correction saved. Receipt code for the patient: ",
    save_failed: "Could not save the correction: ",
    withdrawn: "Correction deleted permanently.",
    no_receipt: "No correction has that code.",
    unreachable: "Could not reach the box.",
    input_too_long: "The text is longer than the demo allows.",
    rate_limited: "Too many requests in one minute. Wait a moment and try again.",
    task_disabled: "This task is turned off on this box.",
  },
};
const ERROR_CODES = new Set(["input_too_long", "rate_limited", "task_disabled"]);

const T = (key, ...args) => {
  const v = STRINGS[state.lang][key];
  return typeof v === "function" ? v(...args) : v;
};
// Arabic-Indic digits in Arabic, plain digits in English.
const num = (n) => (state.lang === "ar" ? toArabicDigits(n) : String(n));

function applyLang(lang, chosen) {
  state.lang = lang;
  if (chosen) {
    state.langChosen = true;
    try {
      localStorage.setItem("ikshif-lang", lang);
    } catch (_) {
      /* private browsing: the choice lasts for this page only */
    }
  }
  const root = document.documentElement;
  root.lang = lang;
  root.dir = lang === "ar" ? "rtl" : "ltr";
  document.querySelectorAll("[data-i18n]").forEach((el) => (el.textContent = T(el.dataset.i18n)));
  document.querySelectorAll("[data-i18n-aria]").forEach((el) => el.setAttribute("aria-label", T(el.dataset.i18nAria)));
  document.querySelectorAll("#steps .step-n").forEach((el, i) => (el.textContent = num(i + 1)));
  const btn = $("lang-btn");
  btn.textContent = T("lang_btn");
  btn.lang = lang === "ar" ? "en" : "ar";
  btn.setAttribute("aria-label", lang === "ar" ? "Switch to English" : "التبديل إلى العربية");
  localizeTask();
  refreshStatus();
}

// The language from the URL (?lang=en) or an earlier choice; otherwise decided once status arrives.
function initialLang() {
  const fromUrl = new URLSearchParams(location.search).get("lang");
  if (fromUrl === "ar" || fromUrl === "en") return { lang: fromUrl, chosen: true };
  try {
    const saved = localStorage.getItem("ikshif-lang");
    if (saved === "ar" || saved === "en") return { lang: saved, chosen: true };
  } catch (_) {
    /* no storage */
  }
  return { lang: "ar", chosen: false };
}

// ---------- steps: write, review, sign ----------
function setStep(step) {
  const order = ["write", "review", "sign"];
  const at = order.indexOf(step);
  document.querySelectorAll("#steps li").forEach((li) => {
    const i = order.indexOf(li.dataset.step);
    li.dataset.state = i < at ? "done" : i === at ? "now" : "";
    if (i === at) li.setAttribute("aria-current", "step");
    else li.removeAttribute("aria-current");
  });
}

const toArabicDigits = (n) => String(n).replace(/\d/g, (d) => "٠١٢٣٤٥٦٧٨٩"[d]);

async function api(path, options = {}) {
  const res = await fetch(path, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 401) {
    showPin();
    throw new Error("pin_required");
  }
  return res;
}

// ---------- status ----------
async function refreshStatus() {
  try {
    const res = await api("/api/status");
    const s = await res.json();
    $("clinic-name").textContent = s.clinic_name;
    $("version").textContent = "v" + s.version;

    const model = $("chip-model");
    const ok = s.model && s.model.ok;
    model.dataset.state = ok ? "ok" : "bad";
    state.demo = Boolean(s.demo);
    // A public demo opens in English for visitors whose browser is not set to Arabic.
    if (state.demo && !state.langChosen && !/^ar\b/i.test(navigator.language || "")) {
      state.langChosen = true;
      applyLang("en", false);
      return;
    }
    model.querySelector(".chip-text").textContent = ok
      ? s.backend === "mock"
        ? T("chip_mock")
        : state.demo
          ? T("chip_demo_model")
          : T("chip_ok")
      : T("chip_bad");
    $("demo-banner").hidden = !state.demo;
    $("example-btn").hidden = !(state.demo && state.current && EXAMPLES[state.current.id]);
    $("mode-line").textContent = state.demo ? T("mode_demo") : T("mode_offline");
    model.title = ok ? s.model.model || "" : "";

    const power = $("chip-power");
    const p = s.power;
    let label = p.source === "battery" ? T("power_battery") : p.source === "mains" ? T("power_mains") : T("power_unknown");
    if (p.percent !== null && p.percent !== undefined) label += " " + num(p.percent) + (state.lang === "ar" ? "٪" : "%");
    if (p.eco) label += T("power_eco");
    power.dataset.state = p.eco ? "eco" : "ok";
    power.querySelector(".chip-text").textContent = label;

    state.correctionsEnabled = Boolean(s.corrections_enabled);
    $("privacy-line").textContent = state.demo
      ? T("privacy_demo")
      : state.correctionsEnabled
        ? T("privacy_corrections")
        : T("privacy_default");
    $("withdraw-link-line").hidden = !state.correctionsEnabled;

    $("chip-today").querySelector(".chip-text").textContent = T(
      "today",
      num(s.today.drafts),
      num(s.today.signed_off)
    );
  } catch (err) {
    if (err.message !== "pin_required") {
      const model = $("chip-model");
      model.dataset.state = "bad";
      model.querySelector(".chip-text").textContent = T("box_offline");
    }
  }
}

// ---------- tasks and form ----------
async function loadTasks() {
  const res = await api("/api/tasks");
  state.tasks = (await res.json()).tasks;
  const tabs = $("tabs");
  tabs.replaceChildren();
  state.tasks.forEach((task, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "tab";
    b.role = "tab";
    b.id = "tab-" + task.id;
    b.dataset.task = task.id;
    b.setAttribute("aria-selected", i === 0 ? "true" : "false");
    b.addEventListener("click", () => selectTask(task.id));
    tabs.append(b);
  });
  selectTask(state.tasks[0].id);
}

// Put the current language's words on the tabs and the form without clearing what was typed.
function localizeTask() {
  const en = state.lang === "en";
  for (const task of state.tasks) {
    const tab = $("tab-" + task.id);
    if (!tab) continue;
    tab.textContent = en ? task.title_en : task.title_ar;
  }
  const task = state.current;
  if (!task) return;
  $("task-hint").textContent = en && task.hint_en ? task.hint_en : task.hint_ar;
  for (const f of task.fields) {
    const label = document.querySelector('label[for="f-' + f.name + '"]');
    if (label) label.textContent = en ? f.label_en : f.label_ar;
    const input = $("f-" + f.name);
    if (!input) continue;
    const ph = en && f.placeholder_en ? f.placeholder_en : f.placeholder_ar;
    if (ph) input.placeholder = ph;
    if (f.kind === "select") {
      [...input.options].forEach((opt, i) => {
        const o = f.options[i];
        opt.textContent = en && o.label_en ? o.label_en : o.label;
      });
    }
  }
}

function selectTask(id) {
  if (state.busy) return;
  state.current = state.tasks.find((t) => t.id === id);
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", String(t.id === "tab-" + id)));
  $("example-btn").hidden = !(state.demo && EXAMPLES[id]);
  const box = $("fields");
  box.replaceChildren();
  for (const f of state.current.fields) {
    const wrap = document.createElement("div");
    wrap.className = "field";
    const label = document.createElement("label");
    label.htmlFor = "f-" + f.name;
    let input;
    if (f.kind === "select") {
      input = document.createElement("select");
      for (const o of f.options) {
        const opt = document.createElement("option");
        opt.value = o.value;
        input.append(opt);
      }
    } else if (f.kind === "text") {
      input = document.createElement("input");
      input.type = "text";
    } else {
      input = document.createElement("textarea");
    }
    input.id = "f-" + f.name;
    input.name = f.name;
    input.dir = "auto";
    input.autocomplete = "off";
    input.spellcheck = false;
    if (f.required) input.required = true;
    wrap.append(label, input);
    box.append(wrap);
  }
  localizeTask();
  resetOutput();
}

function resetOutput() {
  state.runId = null;
  state.text = "";
  $("output-card").hidden = true;
  $("draft").replaceChildren();
  document.querySelectorAll(".error-box").forEach((el) => el.remove());
  $("warnings").hidden = true;
  $("citations").hidden = true;
  $("signoff").hidden = true;
  $("signoff-box").checked = false;
  $("edit").hidden = true;
  $("edit-text").value = "";
  $("contribute").hidden = true;
  $("consent-box").checked = false;
  $("deid-box").checked = false;
  $("contribute-btn").disabled = true;
  $("receipt").hidden = true;
  $("copy-btn").disabled = true;
  $("copied").hidden = true;
  $("status-line").textContent = "";
  $("no-warnings").hidden = true;
  setStep("write");
}

// ---------- rendering (text only, never innerHTML) ----------
function renderDraft(text) {
  const draft = $("draft");
  const nodes = [];
  let list = null;
  for (const raw of text.split("\n")) {
    const line = raw.trimEnd();
    const heading = line.match(/^#{1,4}\s+(.*)$/);
    const bullet = line.match(/^\s*[-*•]\s+(.*)$/);
    if (heading) {
      list = null;
      const h = document.createElement("h3");
      h.textContent = heading[1];
      nodes.push(h);
    } else if (bullet) {
      if (!list) {
        list = document.createElement("ul");
        nodes.push(list);
      }
      const li = document.createElement("li");
      li.textContent = bullet[1].replace(/\*\*/g, "");
      list.append(li);
    } else if (line.trim()) {
      list = null;
      const p = document.createElement("p");
      const clean = line.replace(/\*\*/g, "");
      p.textContent = clean;
      if (clean.trim() === "غير مذكور") p.className = "missing";
      nodes.push(p);
    } else {
      list = null;
    }
  }
  draft.replaceChildren(...nodes);
}

let renderQueued = false;
function scheduleRender() {
  if (renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => {
    renderQueued = false;
    renderDraft(state.text);
  });
}

function fillExample() {
  const example = EXAMPLES[state.current.id];
  if (!example) return;
  for (const [name, value] of Object.entries(example)) {
    const el = $("f-" + name);
    if (el) el.value = value;
  }
  $("run-btn").focus();
}

// ---------- running a task ----------
async function runTask(event) {
  event.preventDefault();
  if (state.busy) return;
  const values = {};
  for (const f of state.current.fields) {
    const el = $("f-" + f.name);
    values[f.name] = el.value.trim();
    if (f.required && !values[f.name]) {
      el.focus();
      return;
    }
  }

  resetOutput();
  state.busy = true;
  $("run-btn").disabled = true;
  $("output-card").hidden = false;
  $("draft").classList.add("streaming");
  $("status-line").textContent = T("preparing");
  const started = performance.now();

  try {
    const res = await api("/api/run", { method: "POST", body: JSON.stringify({ task: state.current.id, values }) });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(ERROR_CODES.has(body.detail) ? T(body.detail) : body.detail || "HTTP " + res.status);
    }
    await readEvents(res, started);
  } catch (err) {
    if (err.message !== "pin_required") showError(T("draft_failed") + err.message);
  } finally {
    state.busy = false;
    $("run-btn").disabled = false;
    $("draft").classList.remove("streaming");
    refreshStatus();
  }
}

async function readEvents(res, started) {
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let cut;
    while ((cut = buffer.indexOf("\n\n")) >= 0) {
      const block = buffer.slice(0, cut);
      buffer = buffer.slice(cut + 2);
      const event = (block.match(/^event: (.*)$/m) || [])[1];
      const data = (block.match(/^data: (.*)$/m) || [])[1];
      if (event && data) handleEvent(event, JSON.parse(data), started);
    }
  }
}

function handleEvent(event, data, started) {
  if (event === "meta") {
    state.runId = data.run_id;
    if (data.eco) $("status-line").textContent = T("eco_on");
    showCitations(data.citations || []);
  } else if (event === "queued") {
    $("status-line").textContent = T("queued");
  } else if (event === "delta") {
    if (!state.text) $("status-line").textContent = "";
    state.text += data.text;
    scheduleRender();
  } else if (event === "error") {
    showError(
      data.code === "backend_unavailable"
        ? T("backend_unavailable")
        : data.message
    );
  } else if (event === "done") {
    renderDraft(state.text);
    const secs = ((performance.now() - started) / 1000).toFixed(1);
    $("status-line").textContent = T("done", num(secs));
    showWarnings(data.warnings || []);
    setStep("review");
    $("edit-text").value = plainDraft();
    $("edit").hidden = false;
    $("signoff").hidden = false;
    $("contribute").hidden = !state.correctionsEnabled;
  }
}

function showCitations(citations) {
  if (!citations.length) return;
  const list = $("citation-list");
  list.replaceChildren(
    ...citations.map((c) => {
      const li = document.createElement("li");
      const src = document.createElement("span");
      src.className = "cite-src";
      src.textContent = c.heading || c.source;
      // File names are left-to-right; isolate them so they don't scramble the Arabic line.
      const file = document.createElement("bdi");
      file.className = "cite-file";
      file.dir = "ltr";
      file.textContent = c.source;
      src.append(" ", file);
      const ex = document.createElement("span");
      ex.textContent = c.excerpt + (c.excerpt.length >= 280 ? "…" : "");
      li.append(src, ex);
      return li;
    })
  );
  $("citations").hidden = false;
}

function showWarnings(warnings) {
  if (!warnings.length) {
    $("no-warnings").hidden = false;
    return;
  }
  $("warnings").querySelector("h3").textContent = T("warnings_title") + " (" + num(warnings.length) + ")";
  $("warning-list").replaceChildren(
    ...warnings.map((w) => {
      const li = document.createElement("li");
      const en = state.lang === "en";
      li.textContent = en ? w.message_en : w.message_ar;
      li.title = en ? w.message_ar : w.message_en;
      return li;
    })
  );
  $("warnings").hidden = false;
}

function showError(message) {
  const box = document.createElement("p");
  box.className = "error-box";
  box.textContent = message;
  $("draft").after(box);
  $("status-line").textContent = "";
}

// ---------- sign-off and copy ----------
async function onSignoff() {
  const checked = $("signoff-box").checked;
  setStep(checked ? "sign" : "review");
  $("copy-btn").disabled = !checked;
  if (checked && state.runId) {
    try {
      await api("/api/signoff", { method: "POST", body: JSON.stringify({ run_id: state.runId }) });
    } catch (_) {
      /* the draft is still usable; the audit event is best-effort */
    }
  }
}

// The draft as plain text, ready for a record: headings kept, Markdown symbols removed.
function plainDraft() {
  return state.text
    .replace(/\*\*/g, "")
    .replace(/^#{1,4}\s+/gm, "")
    .trim();
}

function updateContributeButton() {
  const edited = $("edit-text").value.trim();
  $("contribute-btn").disabled = !(
    $("signoff-box").checked &&
    $("consent-box").checked &&
    $("deid-box").checked &&
    edited &&
    edited !== plainDraft() &&
    $("receipt").hidden
  );
}

async function contribute() {
  $("contribute-btn").disabled = true;
  try {
    const res = await api("/api/corrections", {
      method: "POST",
      body: JSON.stringify({
        run_id: state.runId,
        task: state.current.id,
        draft: plainDraft(),
        corrected: $("edit-text").value,
        consent: $("consent-box").checked,
        deidentified: $("deid-box").checked,
      }),
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.detail || "HTTP " + res.status);
    const receipt = $("receipt");
    const code = document.createElement("code");
    code.textContent = body.receipt;
    receipt.replaceChildren(T("receipt_saved"), code);
    receipt.hidden = false;
  } catch (err) {
    if (err.message !== "pin_required") showError(T("save_failed") + err.message);
    updateContributeButton();
  }
}

function openWithdraw() {
  $("withdraw-msg").hidden = true;
  $("withdraw-input").value = "";
  $("withdraw").hidden = false;
  $("withdraw-input").focus();
}

async function submitWithdraw(event) {
  event.preventDefault();
  const msg = $("withdraw-msg");
  try {
    const res = await api("/api/corrections/withdraw", {
      method: "POST",
      body: JSON.stringify({ receipt: $("withdraw-input").value }),
    });
    msg.className = "withdraw-msg " + (res.ok ? "ok" : "bad");
    msg.textContent = res.ok ? T("withdrawn") : T("no_receipt");
  } catch (_) {
    msg.className = "withdraw-msg bad";
    msg.textContent = T("unreachable");
  }
  msg.hidden = false;
}

async function copyDraft() {
  const text = $("edit-text").value.trim() || plainDraft();
  let ok = false;
  // The Clipboard API needs HTTPS; clinic Wi-Fi is usually plain HTTP, so fall back.
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      ok = true;
    } catch (_) {
      ok = false;
    }
  }
  if (!ok) {
    const buf = $("copy-buffer");
    buf.value = text;
    buf.select();
    ok = document.execCommand("copy");
    buf.value = "";
  }
  $("copied").hidden = !ok;
}

function clearAll() {
  if (state.busy) return;
  document.querySelectorAll("#fields input, #fields textarea").forEach((el) => (el.value = ""));
  resetOutput();
}

// ---------- PIN ----------
function showPin() {
  $("pin").hidden = false;
  $("pin-input").focus();
}

async function submitPin(event) {
  event.preventDefault();
  const res = await fetch("/api/login", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pin: $("pin-input").value }),
  });
  if (res.ok) {
    $("pin").hidden = true;
    $("pin-error").hidden = true;
    $("pin-input").value = "";
    await start();
  } else {
    $("pin-error").hidden = false;
  }
}

async function start() {
  await refreshStatus();
  await loadTasks();
}

document.addEventListener("DOMContentLoaded", () => {
  $("task-form").addEventListener("submit", runTask);
  $("clear-btn").addEventListener("click", clearAll);
  $("signoff-box").addEventListener("change", onSignoff);
  $("copy-btn").addEventListener("click", copyDraft);
  ["signoff-box", "consent-box", "deid-box"].forEach((id) =>
    $(id).addEventListener("change", updateContributeButton)
  );
  $("edit-text").addEventListener("input", updateContributeButton);
  $("contribute-btn").addEventListener("click", contribute);
  $("withdraw-open").addEventListener("click", openWithdraw);
  $("withdraw-close").addEventListener("click", () => ($("withdraw").hidden = true));
  $("withdraw-form").addEventListener("submit", submitWithdraw);
  $("pin-form").addEventListener("submit", submitPin);
  $("example-btn").addEventListener("click", fillExample);
  $("lang-btn").addEventListener("click", () => applyLang(state.lang === "ar" ? "en" : "ar", true));
  const first = initialLang();
  state.langChosen = first.chosen;
  if (first.lang !== "ar") applyLang(first.lang, true);
  start().catch(() => {});
  setInterval(refreshStatus, 30000);
});

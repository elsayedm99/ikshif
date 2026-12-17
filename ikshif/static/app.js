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

const ERRORS = {
  input_too_long: "النص أطول من المسموح به في النسخة التجريبية.",
  rate_limited: "طلبات كثيرة في دقيقة واحدة. انتظر قليلاً ثم حاول مرة أخرى.",
  task_disabled: "هذه المهمة غير مفعّلة على هذا الجهاز.",
};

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
    model.querySelector(".chip-text").textContent = ok
      ? s.backend === "mock"
        ? "وضع تجريبي (بدون نموذج)"
        : state.demo
          ? "نموذج مفتوح · سحابي للتجربة"
          : "النموذج يعمل"
      : "النموذج غير متصل";
    $("demo-banner").hidden = !state.demo;
    $("example-btn").hidden = !state.demo;
    $("mode-line").textContent = state.demo ? "نسخة تجريبية" : "يعمل دون إنترنت";
    model.title = ok ? s.model.model || "" : "";

    const power = $("chip-power");
    const p = s.power;
    let label = p.source === "battery" ? "بطارية" : p.source === "mains" ? "كهرباء" : "الطاقة: غير معروفة";
    if (p.percent !== null && p.percent !== undefined) label += " " + toArabicDigits(p.percent) + "٪";
    if (p.eco) label += " · وضع التوفير";
    power.dataset.state = p.eco ? "eco" : "ok";
    power.querySelector(".chip-text").textContent = label;

    state.correctionsEnabled = Boolean(s.corrections_enabled);
    $("privacy-line").textContent = state.demo
      ? "نسخة تجريبية: لا تحفظ النصوص، لكنها تُرسَل إلى نموذج سحابي. استخدم ملاحظات مختلَقة فقط."
      : state.correctionsEnabled
      ? "لا يُحفَظ أي نص خاص بالمريض، إلا التصحيحات التي وافق عليها المريض بعد حذف بياناته. يعمل كل شيء داخل العيادة."
      : "لا يُحفَظ أي نص خاص بالمريض على هذا الجهاز. يعمل كل شيء داخل العيادة.";
    $("withdraw-link-line").hidden = !state.correctionsEnabled;

    $("chip-today").querySelector(".chip-text").textContent =
      "اليوم: " + toArabicDigits(s.today.drafts) + " مسودة · " + toArabicDigits(s.today.signed_off) + " موقّعة";
  } catch (err) {
    if (err.message !== "pin_required") {
      const model = $("chip-model");
      model.dataset.state = "bad";
      model.querySelector(".chip-text").textContent = "الصندوق غير متصل";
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
    b.textContent = task.title_ar;
    b.title = task.title_en;
    b.setAttribute("aria-selected", i === 0 ? "true" : "false");
    b.addEventListener("click", () => selectTask(task.id));
    tabs.append(b);
  });
  selectTask(state.tasks[0].id);
}

function selectTask(id) {
  if (state.busy) return;
  state.current = state.tasks.find((t) => t.id === id);
  document.querySelectorAll(".tab").forEach((t) => t.setAttribute("aria-selected", String(t.id === "tab-" + id)));
  $("task-hint").textContent = state.current.hint_ar;
  $("example-btn").hidden = !(state.demo && EXAMPLES[id]);
  const box = $("fields");
  box.replaceChildren();
  for (const f of state.current.fields) {
    const wrap = document.createElement("div");
    wrap.className = "field";
    const label = document.createElement("label");
    label.htmlFor = "f-" + f.name;
    label.textContent = f.label_ar;
    let input;
    if (f.kind === "select") {
      input = document.createElement("select");
      for (const o of f.options) {
        const opt = document.createElement("option");
        opt.value = o.value;
        opt.textContent = o.label;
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
    if (f.placeholder_ar) input.placeholder = f.placeholder_ar;
    if (f.required) input.required = true;
    wrap.append(label, input);
    box.append(wrap);
  }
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
  $("status-line").textContent = "جارٍ التحضير…";
  const started = performance.now();

  try {
    const res = await api("/api/run", { method: "POST", body: JSON.stringify({ task: state.current.id, values }) });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(ERRORS[body.detail] || body.detail || "HTTP " + res.status);
    }
    await readEvents(res, started);
  } catch (err) {
    if (err.message !== "pin_required") showError("تعذّر إنشاء المسودة: " + err.message);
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
    if (data.eco) $("status-line").textContent = "وضع التوفير مفعّل: ستكون المسودة أقصر لتوفير البطارية.";
    showCitations(data.citations || []);
  } else if (event === "queued") {
    $("status-line").textContent = "في الانتظار: يُجهَّز طلب آخر الآن.";
  } else if (event === "delta") {
    if (!state.text) $("status-line").textContent = "";
    state.text += data.text;
    scheduleRender();
  } else if (event === "error") {
    showError(
      data.code === "backend_unavailable"
        ? "النموذج المحلي لا يستجيب. تأكد من تشغيله (انظر دليل التشغيل)."
        : data.message
    );
  } else if (event === "done") {
    renderDraft(state.text);
    const secs = ((performance.now() - started) / 1000).toFixed(1);
    $("status-line").textContent = "اكتملت المسودة في " + toArabicDigits(secs) + " ثانية.";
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
  $("warnings").querySelector("h3").textContent =
    "نقاط تحتاج إلى تحقق (" + toArabicDigits(warnings.length) + ")";
  $("warning-list").replaceChildren(
    ...warnings.map((w) => {
      const li = document.createElement("li");
      li.textContent = w.message_ar;
      li.title = w.message_en;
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
    receipt.replaceChildren("حُفظ التصحيح. رقم الإيصال للمريض: ", code);
    receipt.hidden = false;
  } catch (err) {
    if (err.message !== "pin_required") showError("تعذّر حفظ التصحيح: " + err.message);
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
    msg.textContent = res.ok ? "حُذف التصحيح نهائياً." : "لا يوجد تصحيح بهذا الرقم.";
  } catch (_) {
    msg.className = "withdraw-msg bad";
    msg.textContent = "تعذّر الاتصال بالصندوق.";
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
  start().catch(() => {});
  setInterval(refreshStatus, 30000);
});

const $ = id => document.getElementById(id);
const OUT = { scan: ["PDF", "--pdf"], bare: ["PNG", "--img"], recipe: ["PDF", "--pdf"], number: ["PDF", "--pdf"], stamp: ["PDF", "--pdf"], lock: ["PDF", "--pdf"], desk: ["PDF", "--pdf"], sign: ["PDF", "--pdf"], ppt: ["PPT", "--ppt"], xls: ["XLS", "--xls"], word: ["WORD", "--word"], img: ["", "--img"], pdf: ["PDF", "--pdf"], join: ["PDF", "--pdf"], cut: ["PDF", "--pdf"], zip: ["PDF", "--pdf"], text: ["TXT", "--text"], hide: ["PDF", "--pdf"] };
const ACTIVE = ["queued", "working"], dark = matchMedia("(prefers-color-scheme: dark)"), rows = new Map(), seen = new Map();
let api, setup, settings, t, task = "word", jobs = [], noticeTimer, mood = "";

const bytes = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} GB` : n >= 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`;
const icon = name => `<svg class="i"><use href="#i-${name}"/></svg>`;
const OFFICE = { docx: ["WORD", "--word"], pptx: ["PPT", "--ppt"], xlsx: ["XLS", "--xls"], csv: ["CSV", "--xls"] };
Object.assign(OFFICE, { doc: OFFICE.docx, odt: ["ODT", "--word"], rtf: ["RTF", "--word"], ppt: OFFICE.pptx, odp: ["ODP", "--ppt"], xls: OFFICE.xlsx, ods: ["ODS", "--xls"] });
const badge = kind => OFFICE[kind] || (kind === "pdf" ? ["PDF", "--pdf"] : [kind === "jpeg" ? "JPG" : kind.toUpperCase(), "--img"]);
const result = name => name === "img" ? [settings.image.toUpperCase(), "--img"] : OUT[name];

// Calicó habla: lo de siempre, o un aviso por unos segundos.
let saying = "", warning = "";
function speak() {
  const waiting = jobs.filter(job => job.status === "waiting").length;
  const text = warning || (mood === "busy" ? t.says.busy : mood === "end" ? t.says.end : mood === "oops" ? t.says.oops : waiting ? t.says.what(waiting) : t.says.hello);
  if (text === saying) return;
  saying = text;
  const old = $("says"), fresh = old.cloneNode(false);
  fresh.textContent = text;
  old.replaceWith(fresh);  // así vuelve a aparecer con su saltito
}
function notice(text) {
  warning = text;
  speak();
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { warning = ""; speak(); }, 6000);
}

// La PC no tiene con qué abrir el resultado; la carpeta ya se abrió con el archivo marcado.
function noProgram() { notice(t.noProgram); }

function sheet([text, color]) {
  return `<svg class="sheet" viewBox="0 0 46 58" aria-hidden="true"><path d="M5 2h24l12 12v42H5z" fill="#fff" stroke="var(--leaf)" stroke-width="2.5" stroke-linejoin="round"/><path d="M29 2v12h12" fill="none" stroke="var(--leaf)" stroke-width="2.5"/><path d="M11 22h22M11 29h16" stroke="var(--leaf)" stroke-width="3" stroke-linecap="round"/><rect y="36" width="38" height="16" rx="5" fill="var(${color})"/><text class="f" x="19" y="48">${text}</text></svg>`;
}

function setMood(name) {
  if (mood !== name) $("scene").setAttribute("class", `scene ${mood = name}`);
}

// Si le pusiste otro nombre a la gatita, todos los textos lo usan.
function rename(texts, name) {
  for (const [key, value] of Object.entries(texts)) {
    if (typeof value === "string") texts[key] = value.replace(/Calic[oó]/g, () => name);
    else if (value && typeof value === "object") rename(value, name);
  }
}

function drawTexts() {
  t = TEXTS[settings.lang];
  document.documentElement.lang = settings.lang;
  for (const node of document.querySelectorAll("[data-t]")) node.textContent = t[node.dataset.t];
  const names = { where: t.wheres, dpi: t.dpis, theme: t.themes, lang: t.langs };
  for (const box of document.querySelectorAll("select[data-o]")) {
    const name = box.dataset.o;
    box.replaceChildren(...Object.entries(names[name]).map(([value, text]) => new Option(text, value, false, value === String(settings[name]))));
  }
  for (const box of document.querySelectorAll("input[data-o]")) box.checked = settings[box.dataset.o];
  drawTheme(); drawStartup(); drawFolder(); drawTasks();
  rows.clear(); $("jobs").replaceChildren();
  draw();
}

// Solo tiene sentido si Calicó está en el escritorio.
function drawStartup() { document.querySelector("[data-o=startup]").closest(".set").hidden = !settings.floating; }

// Python la llama cuando Calicó se va desde su propio menú.
function floated(on) { settings.floating = on; document.querySelector("[data-o=floating]").checked = on; drawStartup(); }

function drawTheme() {
  document.documentElement.dataset.theme = settings.theme === "dark" || settings.theme === "auto" && dark.matches ? "dark" : "light";
}

function drawFolder() {
  $("folder").lastElementChild.textContent = settings.where === "beside" ? t.saveBeside : t.saveTo(settings.folder);
  $("folder").title = settings.folder;
}

function pills(name, values, change, bag = settings) {
  const box = document.createElement("div");
  box.className = "pills";
  box.setAttribute("role", "radiogroup");
  for (const [value, text] of Object.entries(values)) {
    const label = document.createElement("label"), input = document.createElement("input"), span = document.createElement("span");
    Object.assign(input, { type: "radio", name: bag === settings ? name : `${name}-r`, value, checked: bag[name] === value });
    input.onchange = () => { bag[name] = value; if (bag === settings) api.set_option(name, value); change?.(); };
    span.textContent = text;
    label.append(input, span);
    box.append(label);
  }
  return box;
}

function drawTasks() {
  $("tasks").innerHTML = Object.entries(t.tasks).map(([name, text]) =>
    `<label style="--c:var(--${name})"><input type="radio" name="task" value="${name}" ${name === task ? "checked" : ""}><span><svg><use href="#t-${name}"/></svg>${text}<small>${t.from[name]}</small></span></label>`).join("");
  drawCooks();
  drawTask();
}

function drawTask() {
  const [text, color] = result(task), extra = $("extra"), title = document.createElement("span");
  $("hint").textContent = t.hints[task];
  extra.replaceChildren();
  if (task === "img") { title.textContent = t.image; extra.append(title, pills("image", { png: "PNG", jpg: "JPG", webp: "WebP" }, () => { if (!mood) drawOut(result("img")); })); }
  if (task === "zip") { title.textContent = t.zip; extra.append(title, pills("zip", t.zips)); }
  if (task === "cut") {
    const input = document.createElement("input");
    Object.assign(input, { type: "text", id: "pages", placeholder: t.pagesEx });
    input.setAttribute("aria-label", t.pages);
    input.onkeydown = event => { if (event.key === "Enter") convert(); };
    title.textContent = t.pages;
    extra.append(title, input);
  }
  extra.classList.toggle("live", ["number", "stamp", "recipe"].includes(task));
  if (task === "number") extra.append(preview(), stack(pills("place", t.places, tune), pills("count", t.counts, tune), pills("cover", t.covers, tune)));
  if (task === "stamp") {
    const input = field("text", 60, t.stampText);
    input.placeholder = t.stampEx;
    extra.append(preview(), stack(input, pills("look", t.looks, tune), pills("strength", t.strengths, tune)));
  }
  if (task === "bare") extra.append(stack(...bareOptions()));
  if (task === "scan") extra.append(stack(pills("scan", t.scans)));
  if (task === "recipe") extra.append(...recipePanel());
  if (task === "lock") {
    const input = field("key", 40, t.keyNew), see = document.createElement("label"), box = document.createElement("input"), note = document.createElement("p");
    Object.assign(input, { type: "password", autocomplete: "off" });
    box.type = "checkbox";
    box.onchange = () => { input.type = box.checked ? "text" : "password"; };
    see.className = "see";
    see.append(box, t.keySee);
    note.className = "fine";
    note.id = "keynote";
    title.id = "keyname";
    extra.append(title, input, see, note);
  }
  tune();
  extra.hidden = !extra.children.length;
  $("go").classList.toggle("free", !extra.hidden);
  if (mood !== "busy") { setMood(""); drawOut([text, color]); speak(); }
}

// ---------- numerar, marca de agua y contraseña ----------
const typed = { text: "", key: "", name: "" };  // la contraseña no se guarda en ningún lado
let peekTimer, peekTurn = 0, front = "";
let only = new Set();  // lo que llegó desde Calicó o el clic derecho: se trabaja solo con eso, aunque haya otros esperando
const ready = () => {
  const waiting = jobs.filter(job => job.status === "waiting"), some = waiting.filter(job => only.has(job.id));
  return some.length ? some : waiting;
};
const first = () => ready().find(job => setup.accepts[task].includes(job.kind));
const unlocking = () => task === "lock" && !!first()?.locked;

function field(name, most, label) {
  const input = document.createElement("input");
  Object.assign(input, { type: "text", id: `in-${name}`, maxLength: most, value: typed[name], spellcheck: false });
  input.setAttribute("aria-label", label);
  input.oninput = () => { typed[name] = input.value; tune(); };
  input.onkeydown = event => { if (event.key === "Enter") convert(); };
  return input;
}

function stack(...nodes) {
  const box = document.createElement("div");
  box.className = "stackof";
  box.append(...nodes);
  return box;
}

function preview() {
  const box = document.createElement("figure");
  box.className = "peek";
  box.innerHTML = '<div><img id="peek" alt=""></div><figcaption id="peekname"></figcaption>';
  return box;
}

// Pone al día la vista previa y los textos, según el primer archivo de la lista.
function tune() {
  front = `${first()?.id}`;
  if (task === "lock" && $("keyname")) {
    $("keyname").textContent = unlocking() ? t.keyOld : t.keyNew;
    $("in-key").setAttribute("aria-label", $("keyname").textContent);
    $("keynote").textContent = unlocking() ? t.keyNoteOld : t.keyNoteNew;
  }
  clearTimeout(peekTimer);
  if (["number", "stamp", "recipe"].includes(task)) peekTimer = setTimeout(peek, 120);
}

async function peek() {
  const turn = ++peekTurn, answer = await api.sample(task, first()?.id ?? null, typed.text, task === "recipe" ? recipe() : null);
  if (turn !== peekTurn || !$("peek")) return;
  $("peek").hidden = !answer;
  if (answer) $("peek").src = answer.url;
  $("peekname").textContent = answer ? answer.real ? t.seeReal : t.seeBlank : "";
}

function drawOut([text, color]) {
  $("outt").textContent = text;
  $("outc").style.fill = `var(${color})`;
}

function button(name, text, action, named) {
  const node = document.createElement("button");
  node.className = named ? "" : "quiet";
  if (named) node.textContent = text; else { node.innerHTML = icon(name); node.title = text; }
  node.setAttribute("aria-label", text);
  node.onclick = action;
  return node;
}

function gradeButton(job) {
  const node = button("check", t.grade, () => openGrade(job));
  node.classList.add("grade");
  if (job.report.score !== null) node.append(`${job.report.score}%`);
  return node;
}

function tools(job) {
  const call = (name, ...rest) => async () => { const answer = await api[name](job.id, ...rest); if (answer === false) notice(t.gone); else if (answer === "no_program") noProgram(); refresh(); };
  if (job.status === "waiting") {
    const moves = grouping() && jobs.filter(other => other.status === "waiting").length > 1
      ? [button("up", t.up, call("move", -1)), button("down", t.down, call("move", 1))] : [];
    return [...moves, button("x", t.remove, call("remove"))];
  }
  if (ACTIVE.includes(job.status)) return [button("x", t.cancel, call("cancel"))];
  if (job.status === "done" && job.task === "text") return [button("copy", t.copy, async () => notice(await api.copy_text(job.id) ? t.copied : t.gone)), button("", t.openIt, call("open"), true), button("show", t.show, call("show")), button("x", t.remove, call("remove"))];
  if (job.status === "done") return [...(job.report?.review ? [gradeButton(job)] : []), button("", job.folder ? t.openFolder : t.openIt, call("open"), true), button("show", t.show, call("show")), button("x", t.remove, call("remove"))];
  return [button("", t.again, call("again"), true), button("x", t.remove, call("remove"))];
}

function details(job) {
  const pages = job.pages ? t.count(job.pages) : "", many = job.count > 1 ? t.joined(job.count) : "";
  if (job.status === "working" && job.stage) return t.stages[job.stage];
  if (job.status === "working") return job.pages > 1 && job.count === 1 ? t.page(Math.max(1, Math.round(job.progress * job.pages)), job.pages) : `${Math.round(job.progress * 100)}%`;
  if (job.status === "error") return "";
  if (job.status === "done" && job.report?.pages) return [t.count(job.report.pages), bytes(job.size), job.report.fonts.length ? t.fonts(job.report.fonts) : ""].filter(Boolean).join(" · ");
  if (job.status === "done" && job.report?.sheets) return [t.sheets(job.report.sheets), bytes(job.size)].join(" · ");
  if (job.status === "done" && job.task === "word" && job.report) return pages;  // lo demás está en la boletita
  if (job.status === "done" && job.task === "text") return job.note ? t.notes[job.note] : pages;
  return [many, pages, bytes(job.size), job.report?.before ? t.before(bytes(job.report.before)) : "", job.note ? t.notes[job.note] : ""].filter(Boolean).join(" · ");
}

function drawJob(job) {
  const ordering = grouping() && job.status === "waiting";
  const key = JSON.stringify([job.status, job.note, job.error, ordering, ordering && jobs.length]);
  let row = rows.get(job.id);
  if (!row) rows.set(job.id, row = { node: document.createElement("li"), key: "" });
  if (row.key !== key) {
    row.key = key;
    row.node.className = job.status;
    row.node.innerHTML = `${sheet(job.status === "done" && !["hide", "sign", "stamp"].includes(job.task) ? result(job.task) : badge(job.kind))}<div><p class="name"></p>${job.status === "working" ? `<div class="paws" role="progressbar" aria-valuemin="0" aria-valuemax="100">${'<svg><use href="#paw"/></svg>'.repeat(9)}</div>` : ""}<p class="info"><b></b> <span></span></p></div><div class="tools"></div>`;
    row.node.querySelector(".name").textContent = row.node.querySelector(".name").title = job.title;
    row.node.querySelector("b").textContent = job.status === "error" ? t.errors[job.error] || t.errors.unknown : t.status[job.status];
    row.node.querySelector(".tools").append(...tools(job));
  }
  row.node.classList.toggle("aside", job.status === "waiting" && !ready().includes(job));
  row.node.querySelector(".info span").textContent = details(job);
  const paws = row.node.querySelector(".paws");
  if (paws) {
    paws.setAttribute("aria-valuenow", Math.round(job.progress * 100));
    [...paws.children].forEach((paw, n) => paw.classList.toggle("on", n / 9 < job.progress));
  }
  return row.node;
}

function draw() {
  const alive = new Set(jobs.map(job => job.id));
  for (const [id, row] of rows) if (!alive.has(id)) { row.node.remove(); rows.delete(id); }
  jobs.forEach((job, place) => {
    const node = drawJob(job), current = $("jobs").children[place];
    if (current !== node) $("jobs").insertBefore(node, current || null);
  });
  const waiting = jobs.filter(job => job.status === "waiting").length, active = jobs.filter(job => ACTIVE.includes(job.status));
  $("jobs").hidden = !jobs.length;
  $("drop").classList.toggle("full", jobs.length > 0);
  $("go").disabled = !waiting;
  $("go").lastElementChild.textContent = (unlocking() ? t.doIt.unlock : t.doIt[task]) || t.go;
  if (front !== `${first()?.id}`) tune();
  $("clear").hidden = !jobs.some(job => ["done", "error", "cancelled"].includes(job.status));
  $("count").textContent = active.length ? t.busy(active.length) : jobs.length && !waiting && jobs.every(job => job.status === "done") ? t.ready : t.list(waiting);

  // Calicó: se esconde a trabajar, sale contenta o se queda pensando.
  const now = active.find(job => job.status === "working") || active[0];
  if (now) {
    const [text, color] = badge(now.kind);
    $("int").textContent = text;
    $("inc").style.fill = `var(${color})`;
    setMood("busy");
    drawOut(result(now.task));
  } else if (mood === "busy") {
    const ended = jobs.filter(job => ACTIVE.includes(seen.get(job.id)));
    setMood(ended.some(job => job.status === "done") ? "end" : ended.some(job => job.status === "error") ? "oops" : "");
  } else if (ended_fast()) setMood(ended_fast());
  drawChain(active);
  speak();
  seen.clear();
  for (const job of jobs) seen.set(job.id, job.status);
}

// Algunas tareas acaban antes de que alcancemos a verlas trabajar.
function ended_fast() {
  const fresh = jobs.filter(job => job.status !== "waiting" && seen.get(job.id) === "waiting" || !seen.has(job.id) && ["done", "error"].includes(job.status) && seen.size);
  return fresh.some(job => job.status === "done") ? "end" : fresh.some(job => job.status === "error") ? "oops" : "";
}

async function refresh() { jobs = await api.state(); draw(); }
async function loop() { try { await refresh(); } finally { setTimeout(loop, 300); } }

// Python la llama con las rutas de los archivos soltados en la ventana.
async function addPaths(paths) {
  if (!paths.length) return;
  only.clear();
  const answer = await api.add_paths(paths);
  if (answer.unknown) notice(t.unknown);
  await refresh();
  const waiting = jobs.filter(job => job.status === "waiting");
  if (waiting.length && waiting.every(job => job.locked)) choose("lock");  // sin quitarla no se puede hacer nada más
  else if (waiting.length && waiting.filter(job => setup.accepts[task].includes(job.kind)).length <= waiting.length / 2) choose(waiting[0].kind === "pdf" ? "word" : "pdf");  // la mayoría no sirve para esta tarea
}

// Si la opción trae algo que elegir, que se vea completo.
function showPanel() {
  if (!$("extra").hidden) $("go").scrollIntoView({ block: "end", behavior: "smooth" });
}

function choose(name) {
  if (!setup.accepts[name] || name === "recipe" && !recipe()) return;
  task = name;
  drawTasks();
  rows.forEach(row => { row.key = ""; });
  draw();
}

// Python la llama cuando llega algo desde el clic derecho.
async function arrived(name, ids = [], recipeId = null) {
  only = new Set(ids);
  await refresh();
  if (recipeId) chosen = recipeId;
  if (name) choose(name);
  showPanel();
  if (!ids.length || document.querySelector("dialog[open]")) return;
  if (name === "hide") openHider(jobs.find(job => job.id === ids[0]));
  if (name === "sign") openSigner(jobs.find(job => job.id === ids[0]));
  if (name === "bare" && ids.length === 1) openBare(jobs.find(job => job.id === ids[0] && job.status === "waiting"));
  if (name === "scan") openScan(jobs.filter(job => ids.includes(job.id)));
  if (name === "desk") openDesk(jobs.filter(job => ids.includes(job.id)));
}

async function convert() {
  const good = ready().filter(job => setup.accepts[task].includes(job.kind));
  if (task === "hide") return openHider(good[0]);
  if (task === "sign") return openSigner(good[0]);
  if (task === "desk") return openDesk(good);
  if (task === "scan") return openScan(good);
  if (task === "bare" && good.length === 1) return openBare(good[0]);
  const need = { stamp: ["text", "no_stamp"], lock: ["key", "no_key"], recipe: recipe()?.lock && ["key", "no_key"] }[task];
  if (need && good.length && !typed[need[0]].trim()) { $(`in-${need[0]}`).focus(); return notice(t.errors[need[1]]); }
  const answer = await api.convert(task, $("pages")?.value || "", { text: typed.text, ...(task === "recipe" ? { recipe: recipe().id, name: typed.name, key: typed.key } : {}), ...(task === "lock" ? { key: typed.key, take: unlocking() } : {}) }, ready().map(job => job.id));
  if (answer.started) {
    typed.key = typed.name = "";
    for (const name of ["key", "name"]) if ($(`in-${name}`)) $(`in-${name}`).value = "";
  }
  if (!answer.started) notice(t.none); else if (answer.skipped) notice(t.skipped(answer.skipped));
  refresh();
}

function watchDrops() {
  let depth = 0;
  const show = on => { $("drop").classList.toggle("over", on); $("scene").classList.toggle("hey", on); };
  addEventListener("dragenter", event => { event.preventDefault(); depth++; show(true); });
  addEventListener("dragover", event => event.preventDefault());
  addEventListener("dragleave", () => { depth = Math.max(0, depth - 1); show(depth > 0); });
  addEventListener("paste", async event => {  // una captura o archivos copiados
    if (event.target.closest?.("input, textarea") || document.querySelector("dialog[open]")) return;
    addPaths(await api.paste());
  });
  addEventListener("drop", event => { event.preventDefault(); depth = 0; show(false); });
}

// Calicó sigue el mouse con la mirada, y ronronea si la acarician.
function watchCalico() {
  const eyes = document.querySelector("#scene .look"), cat = document.querySelector("#scene .cat");
  addEventListener("pointermove", event => {
    const box = eyes.getBoundingClientRect(), x = event.clientX - box.x - box.width / 2, y = event.clientY - box.y - box.height / 2;
    const far = Math.hypot(x, y) || 1, step = Math.min(1, far / 160);
    eyes.style.transform = `translate(${x / far * 4 * step}px, ${y / far * 3 * step}px)`;
  });
  cat.addEventListener("click", () => {
    if (mood === "busy") return;
    $("scene").classList.remove("love");
    requestAnimationFrame(() => $("scene").classList.add("love"));
    notice(t.says.purr);
    setTimeout(() => $("scene").classList.remove("love"), 1300);
  });
}

async function start() {
  const began = performance.now();
  api = window.pywebview.api;
  setup = await api.setup();
  settings = setup.settings;
  if (settings.cat) rename(TEXTS, settings.cat);
  $("version").textContent = `Convertigato ${setup.version}`;
  $("help").onclick = () => api.open_help();
  $("source").onclick = () => api.open_source();
  drawTexts();
  dark.onchange = drawTheme;
  $("tasks").onchange = event => { choose(event.target.value); showPanel(); };
  watchCook();
  $("pick").onclick = async () => addPaths(await api.pick_files());
  $("go").onclick = convert;
  $("clear").onclick = async () => { await api.clear_finished(); setMood(""); refresh(); };
  $("folder").onclick = () => api.open_folder();
  $("change").onclick = async () => { settings = await api.choose_folder(); drawTexts(); };
  $("gear").onclick = () => $("settings").showModal();
  $("close").onclick = () => $("settings").close();
  $("settings").onclick = event => { if (event.target === $("settings")) $("settings").close(); };
  for (const box of document.querySelectorAll("[data-o]")) box.onchange = async () => {
    const name = box.dataset.o, value = box.type === "checkbox" ? box.checked : name === "dpi" ? +box.value : box.value;
    if (!await api.set_option(name, value)) { box.checked = settings[name]; return notice(t.menuFail); }
    settings[name] = value;
    if (box.type !== "checkbox") drawTexts();
    drawStartup();
  };
  watchDrops();
  watchCalico();
  watchHider();
  watchDesk();
  watchSigner();
  watchBare();
  watchScan();
  $("gclose").onclick = () => $("grade").close();
  await loop();
  await api.ready();
  setTimeout(() => { $("hello").classList.add("bye"); setTimeout(() => $("hello").remove(), 350); }, Math.max(0, 1750 - (performance.now() - began)));
}

// ---------- la boletita ----------
const ranges = list => list.reduce((all, n) => {  // 1,2,3,7 -> 1-3, 7
  const last = all[all.length - 1];
  if (last && last[1] === n - 1) last[1] = n; else all.push([n, n]);
  return all;
}, []).map(([a, b]) => a === b ? a : `${a}-${b}`).join(", ");

function openGrade(job) {
  const grade = job.report, counts = { images: grade.images, tables: grade.tables, review: grade.review.length };
  const blind = grade.score === null;  // todo salió de fotos: no hay porcentaje que dar
  $("score").textContent = blind ? "" : `${grade.score}%`;
  $("score").parentElement.classList.toggle("blind", blind);
  $("arc").style.setProperty("--v", grade.score);
  $("gt").textContent = blind ? t.gradeRead : t.gradeTitle(grade.score);
  $("gsub").textContent = t.gradeSub(grade.words);
  $("facts").replaceChildren(...Object.entries(counts).map(([name, n]) => {
    const item = document.createElement("li"), number = document.createElement("b");
    number.textContent = n;
    item.append(number, t.facts[name][n === 1 ? 0 : 1]);
    return item;
  }));
  const groups = Object.entries(t.reasons).map(([why, text]) => [grade.review.filter(page => page[1] === why).map(page => page[0]), text]).filter(([pages]) => pages.length);
  $("reviews").hidden = !groups.length;
  $("reviews").replaceChildren(...groups.map(([pages, text]) => {
    const line = document.createElement("p"), where = document.createElement("b");
    where.textContent = `${t.pagesAt(ranges(pages))}: `;
    line.append(where, `${text}.`);
    return line;
  }));
  $("gshow").onclick = () => api.open(job.id);
  $("grade").showModal();
}

// ---------- tapar datos ----------
const hider = { job: null, count: 0, page: 0, spots: [], turn: 0 };

async function openHider(job) {
  if (!job) return notice(t.none);
  const paper = await api.hide_open(job.id);
  if (paper.error) return notice(t.errors[paper.error] || t.errors.unknown);
  Object.assign(hider, { job, count: paper.count, page: 0, spots: [] });
  $("hname").textContent = $("hname").title = paper.title;
  $("terms").placeholder = t.hideHint;
  $("hider").showModal();
  $("terms").focus();
  await showPage(0);
  findSpots();
}

async function showPage(number) {
  hider.page = number;
  const turn = ++hider.turn, picture = await api.hide_page(number);
  if (turn !== hider.turn || !picture) return;  // ya se pasó a otra página
  $("pimg").src = picture;
  await $("pimg").decode();
  $("pnum").textContent = t.hidePage(number + 1, hider.count);
  $("pprev").disabled = !number;
  $("pnext").disabled = number === hider.count - 1;
  drawSpots();
}

function patch([x0, y0, x1, y1]) {
  const img = $("pimg"), node = document.createElement("button");
  node.className = "spot";
  node.innerHTML = '<svg viewBox="0 0 24 24"><use href="#paw"/></svg>';
  Object.assign(node.style, { left: `${img.offsetLeft + x0 * img.offsetWidth}px`, top: `${img.offsetTop + y0 * img.offsetHeight}px`, width: `${(x1 - x0) * img.offsetWidth}px`, height: `${(y1 - y0) * img.offsetHeight}px` });
  return node;
}

function drawSpots() {
  $("paper").querySelectorAll(".spot").forEach(node => node.remove());
  for (const spot of hider.spots.filter(spot => spot.page === hider.page)) {
    const node = patch(spot.box);
    node.classList.toggle("off", !!spot.off);
    node.title = spot.text || "";
    node.setAttribute("aria-label", spot.text || t.hideTitle);
    node.setAttribute("aria-pressed", !spot.off);
    node.onclick = () => { if (spot.mine) hider.spots.splice(hider.spots.indexOf(spot), 1); else spot.off = !spot.off; drawSpots(); };
    $("paper").append(node);
  }
  const chosen = hider.spots.filter(spot => !spot.off);
  $("hcount").textContent = t.hideCount(chosen.length, new Set(chosen.map(spot => spot.page)).size);
  $("hsave").disabled = !chosen.length;
}

async function findSpots() {
  const job = hider.job, terms = $("terms").value.split("\n").map(text => text.trim()).filter(Boolean);
  const kinds = [...document.querySelectorAll("#hider .checks input:checked")].map(box => box.value);
  $("hcount").textContent = t.hideLooking;
  $("hfind").disabled = $("hsave").disabled = true;
  $("hider").classList.add("wait");
  try {
    const found = await api.hide_find(terms, kinds);
    if (hider.job !== job) return;
    const off = new Set(hider.spots.filter(spot => spot.off).map(spot => spot.page + spot.box.join()));
    hider.spots = [...hider.spots.filter(spot => spot.mine), ...found.map(spot => ({ ...spot, off: off.has(spot.page + spot.box.join()) }))];
    const here = hider.spots.some(spot => spot.page === hider.page), first = hider.spots.map(spot => spot.page).sort((a, b) => a - b)[0];
    if (!here && first !== undefined) await showPage(first); else drawSpots();
  } finally {
    $("hfind").disabled = false;
    $("hider").classList.remove("wait");
  }
}

function watchHider() {
  const img = $("pimg");
  let from = null, ghost = null;
  const at = event => {
    const box = img.getBoundingClientRect(), keep = n => Math.min(1, Math.max(0, n));
    return [keep((event.clientX - box.x) / box.width), keep((event.clientY - box.y) / box.height)];
  };
  const area = event => { const [x, y] = at(event); return [Math.min(x, from[0]), Math.min(y, from[1]), Math.max(x, from[0]), Math.max(y, from[1])]; };
  img.onpointerdown = event => { from = at(event); img.setPointerCapture(event.pointerId); };
  img.onpointermove = event => {
    if (!from) return;
    ghost?.remove();
    ghost = patch(area(event));
    ghost.classList.add("new");
    $("paper").append(ghost);
  };
  img.onpointerup = event => {
    if (!from) return;
    const box = area(event);
    ghost?.remove();
    from = ghost = null;
    if ((box[2] - box[0]) * img.offsetWidth > 6 && (box[3] - box[1]) * img.offsetHeight > 6) hider.spots.push({ page: hider.page, box, text: "", mine: true });
    drawSpots();
  };
  $("pprev").onclick = () => showPage(hider.page - 1);
  $("pnext").onclick = () => showPage(hider.page + 1);
  $("hfind").onclick = findSpots;
  $("terms").onkeydown = event => { if (event.key === "Enter" && event.ctrlKey) findSpots(); };
  document.querySelector("#hider .checks").onchange = findSpots;
  $("hcancel").onclick = () => $("hider").close();
  $("hider").onclose = () => { if (hider.job) api.hide_close(); hider.job = null; };
  $("hsave").onclick = async () => {
    const id = hider.job.id, spots = hider.spots.filter(spot => !spot.off).map(({ page, box, text }) => ({ page, box, text }));
    hider.job = null;
    $("hider").close();
    await api.hide_save(id, spots);
    refresh();
  };
  addEventListener("resize", () => { if ($("hider").open) drawSpots(); });
}

if (window.pywebview?.api?.setup) start(); else addEventListener("pywebviewready", start);

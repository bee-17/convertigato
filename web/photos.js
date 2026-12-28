// Quitar el fondo y escanear. Usa lo de app.js.
const BACKS = { clear: null, white: "#ffffff", pink: "#ffdbe4", mint: "#d3efe2", lilac: "#e5dcf8", black: "#17171c" };

function bareOptions(change, bag = settings) {
  const box = document.createElement("div"), extra = document.createElement("label"), own = document.createElement("input");
  box.className = "swatches";
  box.setAttribute("role", "radiogroup");
  box.setAttribute("aria-label", t.bareBack);
  for (const [value, color] of Object.entries(BACKS)) {
    const label = document.createElement("label"), input = document.createElement("input"), face = document.createElement("span");
    Object.assign(input, { type: "radio", name: bag === settings ? "back" : "back-r", value, checked: bag.back === value });
    input.setAttribute("aria-label", t.backs[value]);
    label.title = t.backs[value];
    face.className = color ? "" : "clear";
    if (color) face.style.background = color;
    input.onchange = () => { bag.back = value; if (bag === settings) api.set_option("back", value); change?.(); };
    label.append(input, face);
    box.append(label);
  }
  if (bag !== settings) {  // un color a gusto, solo para esta foto
    Object.assign(own, { type: "color", value: "#f7c8a0" });
    extra.className = "own";
    extra.title = t.backOwn;
    own.setAttribute("aria-label", t.backOwn);
    own.oninput = () => { bag.back = own.value; box.querySelectorAll("input[type=radio]").forEach(one => { one.checked = false; }); extra.classList.add("on"); change?.(); };
    box.addEventListener("change", event => { if (event.target.type === "radio") extra.classList.remove("on"); });
    extra.append(own);
    box.append(extra);
  }
  return [box, pills("frame", t.frames, change, bag), pills("shade", t.shades, change, bag)];
}

// ---------- quitar el fondo ----------
const cut = { job: null, photo: null, mask: null, auto: null, tool: { brush: "pick" }, past: [], look: {}, turn: 0, timer: 0, ready: false, spot: null, step: 0, asking: false, over: null };

async function openBare(job) {
  if (!job) return notice(t.none);
  Object.assign(cut, { job, photo: null, past: [], tool: { brush: "pick" }, ready: false, spot: null, step: 0, over: null, look: { back: settings.back, frame: settings.frame, shade: settings.shade } });
  $("brname").textContent = $("brname").title = job.title;
  $("bropts").replaceChildren(stack(...bareOptions(barePeek, cut.look)));
  $("brbrush").replaceChildren(pills("brush", t.brushes, bareTool, cut.tool));
  $("brlook").removeAttribute("src");
  $("brcanvas").width = $("brcanvas").height = 0;
  $("brsay").textContent = t.bareWait;
  $("brsave").disabled = $("brundo").disabled = $("brauto").disabled = $("brempty").disabled = true;
  $("bare").classList.add("wait");
  $("bare").showModal();
  const answer = await api.bare_open(job.id);
  if (cut.job !== job) return;
  $("bare").classList.remove("wait");
  if (answer.error) { $("bare").close(); return notice(t.errors[answer.error] || t.errors.unknown); }
  const [photo, mask] = await Promise.all([answer.photo, answer.mask].map(async url => { const img = new Image(); img.src = url; await img.decode(); return img; }));
  cut.photo = photo;
  cut.mask = Object.assign(document.createElement("canvas"), { width: photo.width, height: photo.height });
  cut.mask.getContext("2d").drawImage(mask, 0, 0);
  Object.assign($("brcanvas"), { width: photo.width, height: photo.height });
  cut.auto = mask;
  $("brsay").textContent = t.bareLearn;
  $("brsave").disabled = $("brauto").disabled = $("brempty").disabled = false;
  bareTool();
  drawBare();
  barePeek();
  const ready = await api.bare_objects();
  if (cut.job !== job) return;
  cut.ready = ready;
  if (!ready) { cut.tool.brush = "erase"; $("brbrush").replaceChildren(pills("brush", { erase: t.brushes.erase, keep: t.brushes.keep }, bareTool, cut.tool)); }
  bareTool();
  if (!answer.found) $("brsay").textContent = t.bareNone;
}

// Cambia entre elegir objetos y el pincel.
function bareTool() {
  const picking = cut.tool.brush === "pick";
  $("brslide").hidden = picking;
  $("brboard").classList.toggle("picking", picking);
  $("brring").style.display = "none";
  clearOver();
  $("brsay").textContent = !picking ? t.bareTip : cut.ready ? t.barePick : t.bareLearn;
}

function clearOver() {
  cut.spot = cut.over = null;
  cut.step = 0;
  $("brover").width = 0;
  $("brtag").hidden = true;
}

function remember() {
  cut.past.push(cut.mask.getContext("2d").getImageData(0, 0, cut.mask.width, cut.mask.height));
  if (cut.past.length > 12) cut.past.shift();
  $("brundo").disabled = false;
}

const loaded = async url => { const img = new Image(); img.src = url; await img.decode(); return img; };

// Si la mayor parte del objeto ya está en la foto, el clic lo quita; si no, lo pone.
function isIn(shape) {
  const small = Object.assign(document.createElement("canvas"), { width: 96, height: 96 }), pen = small.getContext("2d", { willReadFrequently: true });
  const total = () => { let sum = 0; const data = pen.getImageData(0, 0, 96, 96).data; for (let n = 3; n < data.length; n += 4) sum += data[n]; return sum; };
  pen.drawImage(shape, 0, 0, 96, 96);
  const all = total();
  pen.globalCompositeOperation = "destination-in";
  pen.drawImage(cut.mask, 0, 0, 96, 96);
  return total() > all * .5;
}

// Marca el objeto que está bajo el mouse. Pregunta de a uno: si el mouse ya se movió, vuelve a preguntar.
async function hoverBare() {
  if (cut.asking || !cut.ready || !cut.spot) return;
  cut.asking = true;
  const { x, y } = cut.spot, step = cut.step, job = cut.job;
  try {
    const answer = await api.bare_point(x, y, step);
    if (cut.job !== job || !cut.spot || cut.tool.brush !== "pick") return;
    if (!answer) { $("brover").width = 0; $("brtag").hidden = true; cut.over = null; return; }
    const shape = await loaded(answer.url);
    if (cut.job !== job || !cut.spot) return;
    const inside = isIn(shape), over = $("brover"), canvas = $("brcanvas"), pen = over.getContext("2d");
    Object.assign(over, { width: canvas.offsetWidth, height: canvas.offsetHeight });
    Object.assign(over.style, { left: `${canvas.offsetLeft}px`, top: `${canvas.offsetTop}px` });
    pen.drawImage(shape, 0, 0, over.width, over.height);
    pen.globalCompositeOperation = "source-in";
    pen.fillStyle = inside ? "#e0483eaa" : "#1fa37aaa";
    pen.fillRect(0, 0, over.width, over.height);
    cut.over = { x, y, step, inside };
    if (cut.step === step) cut.step = answer.step;  // la rueda no se pasa del más grande ni del más chico
    $("brtag").hidden = false;
    $("brtag").textContent = inside ? t.tagDrop : t.tagAdd;
    $("brtag").className = inside ? "off" : "";
  } finally {
    cut.asking = false;
    if (cut.spot && (cut.spot.x !== x || cut.spot.y !== y || cut.step !== step)) hoverBare();
  }
}

async function clickBare(at) {
  if (!cut.ready) return;
  const job = cut.job, found = await api.bare_pick(at.x, at.y, cut.step);
  if (!found || cut.job !== job) return;
  const [fine, wide] = await Promise.all([found.fine, found.wide].map(loaded));
  if (cut.job !== job) return;
  const pen = cut.mask.getContext("2d"), inside = isIn(fine);
  remember();
  pen.globalCompositeOperation = inside ? "destination-out" : "source-over";
  pen.drawImage(inside ? wide : fine, 0, 0, cut.mask.width, cut.mask.height);
  drawBare();
  barePeek();
  hoverAgain();
}
function hoverAgain() { if (cut.spot) { cut.spot = { ...cut.spot, x: cut.spot.x + 1e-6 }; hoverBare(); } }

function drawBare() {
  const pen = $("brcanvas").getContext("2d"), { width, height } = $("brcanvas");
  cut.layer ??= document.createElement("canvas");
  Object.assign(cut.layer, { width, height });
  const top = cut.layer.getContext("2d");
  top.drawImage(cut.photo, 0, 0);
  top.globalCompositeOperation = "destination-in";
  top.drawImage(cut.mask, 0, 0);
  pen.clearRect(0, 0, width, height);
  pen.globalAlpha = .2;  // lo que se quitó se ve apenas, para poder recuperarlo
  pen.drawImage(cut.photo, 0, 0);
  pen.globalAlpha = 1;
  pen.drawImage(cut.layer, 0, 0);
}

function barePeek() {
  clearTimeout(cut.timer);
  cut.timer = setTimeout(async () => {
    if (!cut.photo) return;
    const turn = ++cut.turn, url = await api.bare_look(cut.mask.toDataURL(), cut.look.back, cut.look.frame, cut.look.shade);
    if (turn === cut.turn && url) $("brlook").src = url;
  }, 150);
}

function watchBare() {
  const canvas = $("brcanvas"), ring = $("brring");
  let last = null, due = false;
  const size = () => +$("brsize").value;
  const at = event => { const box = canvas.getBoundingClientRect(), k = canvas.width / box.width; return { x: (event.clientX - box.x) * k, y: (event.clientY - box.y) * k, k }; };
  const paint = (from, to) => {
    const pen = cut.mask.getContext("2d");
    pen.globalCompositeOperation = cut.tool.brush === "erase" ? "destination-out" : "source-over";
    pen.strokeStyle = "#fff";
    pen.lineCap = pen.lineJoin = "round";
    pen.lineWidth = size() * to.k;
    pen.beginPath();
    pen.moveTo(from.x, from.y);
    pen.lineTo(to.x + .01, to.y);
    pen.stroke();
    if (!due) { due = true; requestAnimationFrame(() => { due = false; if (cut.photo) drawBare(); }); }
  };
  canvas.onpointerdown = event => {
    if (!cut.photo || event.button) return;
    canvas.setPointerCapture(event.pointerId);
    if (cut.tool.brush === "pick") { const spot = at(event); return clickBare({ x: spot.x / canvas.width, y: spot.y / canvas.height }); }
    remember();
    last = at(event);
    paint(last, last);
  };
  canvas.onpointermove = event => {
    const box = $("brboard").getBoundingClientRect();
    if (cut.tool.brush === "pick") {
      const spot = at(event), old = cut.spot;
      cut.spot = { x: Math.min(.999, Math.max(0, spot.x / canvas.width)), y: Math.min(.999, Math.max(0, spot.y / canvas.height)) };
      if (old && Math.hypot(old.x - cut.spot.x, old.y - cut.spot.y) > .02) cut.step = 0;  // cambió de lugar: otra vez el más probable
      Object.assign($("brtag").style, { left: `${event.clientX - box.x}px`, top: `${event.clientY - box.y}px` });
      return hoverBare();
    }
    Object.assign(ring.style, { width: `${size()}px`, height: `${size()}px`, left: `${event.clientX - box.x}px`, top: `${event.clientY - box.y}px`, display: "block" });
    if (!last) return;
    for (const one of event.getCoalescedEvents?.().length ? event.getCoalescedEvents() : [event]) { const now = at(one); paint(last, now); last = now; }
  };
  canvas.onpointerup = canvas.onpointercancel = () => { if (last) { last = null; barePeek(); } };
  canvas.onpointerleave = () => { ring.style.display = "none"; if (cut.tool.brush === "pick") clearOver(); };
  canvas.onwheel = event => {
    if (cut.tool.brush !== "pick" || !cut.spot) return;
    event.preventDefault();
    cut.step = Math.max(-3, Math.min(3, cut.step + (event.deltaY < 0 ? 1 : -1)));
    hoverBare();
  };
  const all = make => { remember(); const pen = cut.mask.getContext("2d"); pen.globalCompositeOperation = "source-over"; pen.clearRect(0, 0, cut.mask.width, cut.mask.height); make(pen); drawBare(); barePeek(); };
  $("brauto").onclick = () => all(pen => pen.drawImage(cut.auto, 0, 0));
  $("brempty").onclick = () => all(() => {});
  const undo = () => {
    if (!cut.past.length) return;
    cut.mask.getContext("2d").putImageData(cut.past.pop(), 0, 0);
    $("brundo").disabled = !cut.past.length;
    drawBare();
    barePeek();
  };
  $("brundo").onclick = undo;
  $("bare").onkeydown = event => { if (event.ctrlKey && event.key === "z") undo(); };
  $("brcancel").onclick = () => $("bare").close();
  $("bare").onclose = () => { $("bare").classList.remove("wait"); if (cut.job) api.bare_close(); clearTimeout(cut.timer); Object.assign(cut, { job: null, photo: null, mask: null, auto: null, past: [], layer: null, ready: false }); clearOver(); };
  $("brsave").onclick = async () => {
    const id = cut.job.id, mask = cut.mask.toDataURL(), look = { ...cut.look };
    cut.job = null;
    $("bare").close();
    await api.bare_save(id, mask, look.back, look.frame, look.shade);
    refresh();
  };
}

// ---------- el escáner ----------
const paper = { ids: [], names: [], sheets: [], page: 0, turn: 0, timer: 0 };

async function openScan(list) {
  if (!list.length) return notice(t.none);
  const ids = list.map(job => job.id), answer = await api.scan_open(ids);
  if (answer.error) return notice(`${answer.title}: ${t.errors[answer.error] || t.errors.unknown}`);
  Object.assign(paper, { ids, names: answer.names, sheets: ids.map(() => ({ corners: null, turn: 0 })), page: 0 });
  $("scopts").replaceChildren(pills("scan", t.scans, scanPeek));
  $("scan").showModal();
  await showSheet(0);
}

async function showSheet(number, search = false) {
  paper.page = number;
  const turn = ++paper.turn, sheet = paper.sheets[number];
  $("sclook").removeAttribute("src");
  $("scan").classList.add("wait");
  $("scname").textContent = $("scname").title = paper.names[number];
  $("scpager").hidden = paper.ids.length < 2;
  $("scnum").textContent = t.photoOf(number + 1, paper.ids.length);
  $("scprev").disabled = !number;
  $("scnext").disabled = number === paper.ids.length - 1;
  const answer = await api.scan_photo(number, search || !sheet.corners);
  if (turn !== paper.turn || !answer) return;
  sheet.corners = answer.corners || sheet.corners;
  $("scimg").src = answer.url;
  await $("scimg").decode();
  $("scan").classList.remove("wait");
  drawCorners();
  scanPeek();
}

function drawCorners() {
  const board = $("scboard"), img = $("scimg"), sheet = paper.sheets[paper.page];
  if (!sheet?.corners) return;
  const spot = ([x, y]) => [img.offsetLeft + x * img.offsetWidth, img.offsetTop + y * img.offsetHeight];
  const line = () => $("scline").firstElementChild.setAttribute("d", `M${sheet.corners.map(point => spot(point).join(" ")).join("L")}Z`);
  board.querySelectorAll(".corner").forEach(node => node.remove());
  sheet.corners.forEach((point, n) => {
    const node = document.createElement("button");
    node.className = "corner";
    node.setAttribute("aria-label", `${t.corner} ${n + 1}`);
    const place = () => { const [x, y] = spot(point); Object.assign(node.style, { left: `${x}px`, top: `${y}px` }); line(); };
    const move = (x, y) => { point[0] = Math.min(1, Math.max(0, x)); point[1] = Math.min(1, Math.max(0, y)); place(); };
    node.onpointerdown = event => {
      const from = { x: event.clientX, y: event.clientY, px: point[0], py: point[1] };
      node.setPointerCapture(event.pointerId);
      node.onpointermove = now => move(from.px + (now.clientX - from.x) / img.offsetWidth, from.py + (now.clientY - from.y) / img.offsetHeight);
      node.onpointerup = node.onpointercancel = () => { node.onpointermove = null; scanPeek(); };
    };
    node.onkeydown = event => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key];
      if (step) { event.preventDefault(); move(point[0] + step[0] * .004, point[1] + step[1] * .004); scanPeek(); }
    };
    board.append(node);
    place();
  });
}

function scanPeek() {
  clearTimeout(paper.timer);
  paper.timer = setTimeout(async () => {
    const page = paper.page, sheet = paper.sheets[page], turn = paper.turn;
    if (!sheet?.corners) return;
    const url = await api.scan_look(page, sheet.corners, settings.scan, sheet.turn);
    if (turn === paper.turn && url) $("sclook").src = url;
  }, 120);
}

function watchScan() {
  $("scprev").onclick = () => showSheet(paper.page - 1);
  $("scnext").onclick = () => showSheet(paper.page + 1);
  $("scturn").onclick = () => { const sheet = paper.sheets[paper.page]; sheet.turn = (sheet.turn + 90) % 360; scanPeek(); };
  $("scwhole").onclick = () => { paper.sheets[paper.page].corners = [[0, 0], [1, 0], [1, 1], [0, 1]]; drawCorners(); scanPeek(); };
  $("scfind").onclick = () => showSheet(paper.page, true);
  $("sccancel").onclick = () => $("scan").close();
  $("scan").onclose = () => { if (paper.ids.length) api.scan_close(); paper.ids = []; paper.turn++; clearTimeout(paper.timer); };
  $("scsave").onclick = async () => {
    const ids = paper.ids, sheets = paper.sheets.map(sheet => ({ corners: sheet.corners, turn: sheet.turn, look: settings.scan }));
    paper.ids = [];
    $("scan").close();
    await api.scan_save(ids, sheets);
    refresh();
  };
  addEventListener("resize", () => { if ($("scan").open) drawCorners(); });
}

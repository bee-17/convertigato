// La mesa de páginas y la firma. Usa lo de app.js ($, api, t, jobs, notice, refresh).

// ---------- la mesa ----------
const desk = { ids: [], files: [], pages: [], picked: new Set(), past: [], nodes: new Map(), eye: null };

async function openDesk(list) {
  if (!list.length) return notice(t.none);
  const ids = list.map(job => job.id), answer = await api.desk_open(ids);
  if (answer.error) return notice(`${answer.title}: ${t.errors[answer.error] || t.errors.unknown}`);
  desk.nodes.forEach(node => node.remove());
  Object.assign(desk, { ids, files: answer.files, picked: new Set(), past: [], nodes: new Map() });
  desk.pages = answer.files.flatMap((file, from) => Array.from({ length: file.count }, (_, page) => ({ key: `${from}-${page}`, from, page, turn: 0 })));
  $("dname").textContent = answer.files.map(file => file.name).join(" + ");
  desk.eye?.disconnect();
  desk.eye = new IntersectionObserver(seen => seen.forEach(one => { if (one.isIntersecting) { desk.eye.unobserve(one.target); loadThumb(one.target); } }), { root: $("leaves"), rootMargin: "300px" });
  $("desk").showModal();
  $("leaves").scrollTop = 0;
  drawDesk();
}

async function loadThumb(node) {
  const [from, page] = node.dataset.key.split("-").map(Number), url = await api.desk_thumb(from, page);
  if (url) node.querySelector("img").src = url;
}

function leaf(one) {
  const node = document.createElement("button");
  node.className = "leaf";
  node.dataset.key = one.key;
  node.style.setProperty("--f", `var(--${["word", "zip", "join", "cut", "img", "text"][one.from % 6]})`);
  node.innerHTML = '<span class="sheetbox"><img alt="" draggable="false"></span><b></b>';
  if (desk.files.length > 1) node.title = desk.files[one.from].name;
  desk.eye.observe(node);
  return node;
}

function drawDesk() {
  const grid = $("leaves"), before = new Map(desk.pages.length < 150 ? [...desk.nodes].map(([key, node]) => [key, node.getBoundingClientRect()]) : []);
  const alive = new Set(desk.pages.map(one => one.key));
  for (const [key, node] of desk.nodes) if (!alive.has(key)) { node.remove(); desk.nodes.delete(key); desk.picked.delete(key); }
  desk.pages.forEach((one, n) => {
    if (!desk.nodes.has(one.key)) desk.nodes.set(one.key, leaf(one));
    const node = desk.nodes.get(one.key), on = desk.picked.has(one.key);
    if (grid.children[n] !== node) grid.insertBefore(node, grid.children[n] || null);
    node.querySelector("img").style.transform = `rotate(${one.turn}deg)`;
    node.querySelector("b").textContent = n + 1;
    node.classList.toggle("many", desk.files.length > 1);
    node.setAttribute("aria-pressed", on);
    node.setAttribute("aria-label", t.hidePage(n + 1, desk.pages.length));
  });
  for (const [key, old] of before) {  // cada hoja se desliza a su lugar nuevo
    const node = desk.nodes.get(key), now = node?.getBoundingClientRect();
    if (now && (Math.abs(old.x - now.x) > 2 || Math.abs(old.y - now.y) > 2)) node.animate([{ transform: `translate(${old.x - now.x}px,${old.y - now.y}px)` }, { transform: "none" }], { duration: 220, easing: "cubic-bezier(.2,.8,.3,1)" });
  }
  $("dcount").textContent = desk.picked.size ? t.deskPicked(desk.picked.size) : t.count(desk.pages.length);
  $("dturn").disabled = $("ddrop").disabled = !desk.picked.size;
  $("dundo").disabled = !desk.past.length;
  $("dall").textContent = desk.picked.size === desk.pages.length && desk.pages.length ? t.deskNone : t.deskAll;
  $("dsave").disabled = !desk.pages.length || !desk.past.length && desk.files.length < 2;
}

function change(make) {
  desk.past.push(desk.pages);
  desk.pages = make(desk.pages.map(one => ({ ...one })));
  drawDesk();
}
const turnPicked = () => desk.picked.size && change(pages => { pages.forEach(one => { if (desk.picked.has(one.key)) one.turn += 90; }); return pages; });
const dropPicked = () => desk.picked.size && change(pages => pages.filter(one => !desk.picked.has(one.key)));
function moveTo(keys, place) {  // `place`: delante de qué posición, contando como están ahora
  const order = desk.pages.map(one => one.key), rest = order.slice(place).find(key => !keys.has(key));
  const fresh = order.filter(key => !keys.has(key)), at = rest === undefined ? fresh.length : fresh.indexOf(rest);
  fresh.splice(at, 0, ...order.filter(key => keys.has(key)));
  if (fresh.join() !== order.join()) change(pages => fresh.map(key => pages.find(one => one.key === key)));
}

function watchDesk() {
  const grid = $("leaves");
  let hold = null, scroll = 0;
  const clean = () => { grid.querySelectorAll(".before,.after").forEach(node => node.classList.remove("before", "after")); };
  const stop = () => {
    clean();
    hold?.ghost?.remove();
    hold?.keys?.forEach(key => desk.nodes.get(key)?.classList.remove("away"));
    clearInterval(scroll);
    hold = null;
  };
  grid.onpointerdown = event => {
    const node = event.target.closest(".leaf");
    if (node && event.button === 0) hold = { node, x: event.clientX, y: event.clientY, id: event.pointerId };
  };
  grid.onpointermove = event => {
    if (!hold) return;
    if (!hold.ghost) {
      if (Math.hypot(event.clientX - hold.x, event.clientY - hold.y) < 7) return;
      const key = hold.node.dataset.key;
      hold.keys = desk.picked.has(key) ? new Set(desk.picked) : new Set([key]);
      hold.ghost = document.createElement("div");
      hold.ghost.className = "ghost";
      hold.ghost.append(hold.node.querySelector(".sheetbox").cloneNode(true));
      if (hold.keys.size > 1) hold.ghost.append(Object.assign(document.createElement("b"), { textContent: hold.keys.size }));
      $("desk").append(hold.ghost);
      grid.setPointerCapture(hold.id);
      hold.keys.forEach(one => desk.nodes.get(one).classList.add("away"));
      scroll = setInterval(() => {
        const box = grid.getBoundingClientRect();
        if (hold.now < box.top + 50) grid.scrollTop -= 14; else if (hold.now > box.bottom - 50) grid.scrollTop += 14;
      }, 16);
    }
    hold.now = event.clientY;
    const frame = $("desk").getBoundingClientRect();
    hold.ghost.style.transform = `translate(${event.clientX - frame.x}px,${event.clientY - frame.y}px)`;
    clean();
    const over = document.elementFromPoint(event.clientX, event.clientY)?.closest(".leaf");
    if (over) {
      const box = over.getBoundingClientRect(), late = event.clientX > box.x + box.width / 2;
      hold.place = desk.pages.findIndex(one => one.key === over.dataset.key) + late;
      over.classList.add(late ? "after" : "before");
    }
  };
  grid.onpointerup = () => {
    const done = hold;
    stop();
    if (!done?.ghost) return;
    grid.skip = true;  // el clic que viene detrás no es para marcar
    setTimeout(() => { grid.skip = false; });
    if (done.place !== undefined) moveTo(done.keys, done.place);
  };
  grid.onpointercancel = stop;
  grid.onclick = event => {
    const key = event.target.closest(".leaf")?.dataset.key;
    if (!key || grid.skip) return;
    if (event.shiftKey && desk.last) {  // de una hasta otra
      const at = [desk.last, key].map(one => desk.pages.findIndex(page => page.key === one)).sort((a, b) => a - b);
      desk.pages.slice(at[0], at[1] + 1).forEach(one => desk.picked.add(one.key));
    } else if (!desk.picked.delete(key)) desk.picked.add(key);
    desk.last = key;
    drawDesk();
  };
  $("desk").onkeydown = event => {
    if (event.ctrlKey && event.key === "z") undo();
    else if (event.key === "Delete") dropPicked();
    else if (event.altKey && ["ArrowLeft", "ArrowRight"].includes(event.key) && document.activeElement.matches(".leaf")) {
      event.preventDefault();
      const key = document.activeElement.dataset.key, at = desk.pages.findIndex(one => one.key === key);
      moveTo(new Set([key]), event.key === "ArrowLeft" ? Math.max(0, at - 1) : at + 2);
      desk.nodes.get(key).focus();
    }
  };
  const undo = () => { if (desk.past.length) { desk.pages = desk.past.pop(); drawDesk(); } };
  $("dturn").onclick = turnPicked;
  $("ddrop").onclick = dropPicked;
  $("dundo").onclick = undo;
  $("dall").onclick = () => { desk.picked = new Set(desk.picked.size === desk.pages.length ? [] : desk.pages.map(one => one.key)); drawDesk(); };
  $("dcancel").onclick = () => $("desk").close();
  $("desk").onclose = () => { stop(); if (desk.ids.length) api.desk_close(); desk.ids = []; };
  $("dsave").onclick = async () => {
    const ids = desk.ids;
    desk.ids = [];
    $("desk").close();
    await api.desk_save(ids, desk.pages.map(one => [one.from, one.page, (one.turn % 360 + 360) % 360]));
    refresh();
  };
}

// ---------- la firma ----------
const signer = { job: null, count: 0, page: 0, turn: 0, marks: [], strokes: [], picture: null, ink: "#1f2d5a" };

async function openSigner(job) {
  if (!job) return notice(t.none);
  const paper = await api.hide_open(job.id);
  if (paper.error) return notice(t.errors[paper.error] || t.errors.unknown);
  Object.assign(signer, { job, count: paper.count, marks: [], strokes: [], picture: null });
  $("sname").textContent = $("sname").title = paper.title;
  const kept = await api.sign_kept();
  $("skeep").checked = !!kept;
  if (kept) await useSign(kept, false);
  $("signer").showModal();
  drawPad();
  await signPage(paper.count - 1);  // casi siempre se firma en la última
}

async function signPage(number) {
  signer.page = number;
  const turn = ++signer.turn, picture = await api.hide_page(number);
  if (turn !== signer.turn || !picture) return;
  $("simg").src = picture;
  await $("simg").decode();
  $("snum").textContent = t.hidePage(number + 1, signer.count);
  $("sprev").disabled = !number;
  $("snext").disabled = number === signer.count - 1;
  drawMarks();
}

// El trazo se dibuja más grueso cuando la mano va lento, como un lapicero.
function trace(canvas, strokes, scale, dx = 0, dy = 0) {
  const pen = canvas.getContext("2d");
  pen.lineCap = pen.lineJoin = "round";
  pen.strokeStyle = pen.fillStyle = signer.ink;
  for (const stroke of strokes) {
    const at = stroke.map(([x, y, w]) => [(x - dx) * scale, (y - dy) * scale, w * scale]);
    if (at.length === 1) { pen.beginPath(); pen.arc(at[0][0], at[0][1], at[0][2] * .8, 0, 7); pen.fill(); continue; }
    for (let n = 1; n < at.length; n++) {
      const [a, b, c] = [at[Math.max(0, n - 2)], at[n - 1], at[n]];
      pen.lineWidth = (b[2] + c[2]) / 2;
      pen.beginPath();
      pen.moveTo((a[0] + b[0]) / 2, (a[1] + b[1]) / 2);
      pen.quadraticCurveTo(b[0], b[1], n === at.length - 1 ? c[0] : (b[0] + c[0]) / 2, n === at.length - 1 ? c[1] : (b[1] + c[1]) / 2);
      pen.stroke();
    }
  }
}

function drawPad() {
  const pad = $("pad"), pen = pad.getContext("2d");
  pad.width = pad.offsetWidth * 2;
  pad.height = pad.offsetHeight * 2;
  if (signer.strokes.length) trace(pad, signer.strokes, 2);
  else if (signer.picture) {
    const img = signer.picture, scale = Math.min((pad.width - 30) / img.width, (pad.height - 24) / img.height);
    pen.drawImage(img, (pad.width - img.width * scale) / 2, (pad.height - img.height * scale) / 2, img.width * scale, img.height * scale);
  }
  $("padhint").hidden = signer.strokes.length || signer.picture;
  $("sclear").disabled = !signer.strokes.length && !signer.picture;
  drawMarks();
}

// Convierte los trazos en una imagen recortada; de ahí salen todas las firmas de la hoja.
function inkPicture() {
  const all = signer.strokes.flat();
  if (all.length < 2) return null;
  const x0 = Math.min(...all.map(p => p[0])) - 4, y0 = Math.min(...all.map(p => p[1])) - 4, x1 = Math.max(...all.map(p => p[0])) + 4, y1 = Math.max(...all.map(p => p[1])) + 4;
  const canvas = Object.assign(document.createElement("canvas"), { width: Math.ceil((x1 - x0) * 4), height: Math.ceil((y1 - y0) * 4) });
  trace(canvas, signer.strokes, 4, x0, y0);
  return canvas;
}

async function useSign(url, tint = true) {
  const img = new Image();
  img.src = url;
  await img.decode();
  const canvas = Object.assign(document.createElement("canvas"), { width: img.width, height: img.height }), pen = canvas.getContext("2d");
  pen.drawImage(img, 0, 0);
  if (tint) { pen.globalCompositeOperation = "source-in"; pen.fillStyle = signer.ink; pen.fillRect(0, 0, img.width, img.height); }
  signer.strokes = [];
  signer.picture = canvas;
}

function drawMarks() {
  const paper = $("spaper"), img = $("simg");
  paper.querySelectorAll(".mark").forEach(node => node.remove());
  const url = signer.picture?.toDataURL();
  for (const mark of signer.marks.filter(mark => mark.page === signer.page)) {
    const node = document.createElement("div"), high = mark.w * img.offsetWidth * signer.picture.height / signer.picture.width;
    node.className = "mark";
    node.tabIndex = 0;
    node.setAttribute("aria-label", t.signTitle);
    node.innerHTML = '<img alt="" draggable="false"><button class="off"><svg class="i"><use href="#i-x"/></svg></button><i></i>';
    node.firstChild.src = url;
    node.children[1].setAttribute("aria-label", t.remove);
    Object.assign(node.style, { left: `${img.offsetLeft + mark.x * img.offsetWidth}px`, top: `${img.offsetTop + mark.y * img.offsetHeight}px`, width: `${mark.w * img.offsetWidth}px`, height: `${high}px` });
    node.children[1].onclick = () => { signer.marks.splice(signer.marks.indexOf(mark), 1); drawMarks(); };
    node.onpointerdown = event => {
      if (event.target.closest(".off")) return;
      event.stopPropagation();
      const from = { x: event.clientX, y: event.clientY, ...mark }, size = event.target.tagName === "I", start = { mx: mark.x, my: mark.y, mw: mark.w };
      node.setPointerCapture(event.pointerId);
      node.onpointermove = move => {
        const dx = (move.clientX - event.clientX) / img.offsetWidth, dy = (move.clientY - event.clientY) / img.offsetHeight;
        if (size) mark.w = start.mw + dx; else { mark.x = start.mx + dx; mark.y = start.my + dy; }
        tidy(mark);
        const tall = mark.w * img.offsetWidth * signer.picture.height / signer.picture.width;
        Object.assign(node.style, { left: `${img.offsetLeft + mark.x * img.offsetWidth}px`, top: `${img.offsetTop + mark.y * img.offsetHeight}px`, width: `${mark.w * img.offsetWidth}px`, height: `${tall}px` });
      };
      node.onpointerup = () => { node.onpointermove = null; };
    };
    node.onkeydown = event => {
      const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[event.key], at = signer.marks.indexOf(mark);
      if (event.key === "Delete") signer.marks.splice(at, 1); else if (step) { event.preventDefault(); mark.x += step[0] * .005; mark.y += step[1] * .005; tidy(mark); } else return;
      drawMarks();
      paper.querySelector(".mark")?.focus();
    };
    paper.append(node);
  }
  $("ssave").disabled = !signer.marks.length;
  $("scount").textContent = !signer.picture ? t.signFirst : signer.marks.length ? t.signCount(signer.marks.length) : t.signPlace;
}

// Que no se salga de la hoja.
const tall = mark => mark.w * mark.sheet * signer.picture.height / signer.picture.width;  // `sheet`: ancho entre alto de su hoja
function tidy(mark) {
  mark.w = Math.min(.9, Math.max(.04, mark.w));
  mark.x = Math.min(1 - mark.w, Math.max(0, mark.x));
  mark.y = Math.min(Math.max(0, 1 - tall(mark)), Math.max(0, mark.y));
}

function watchSigner() {
  const pad = $("pad");
  let stroke = null;
  const at = event => { const box = pad.getBoundingClientRect(); return [event.clientX - box.x, event.clientY - box.y]; };
  pad.onpointerdown = event => {
    if (signer.picture && !signer.strokes.length) signer.picture = null;  // empieza una firma nueva
    pad.setPointerCapture(event.pointerId);
    stroke = [[...at(event), 2.2, event.timeStamp]];
    signer.strokes.push(stroke);
    drawPad();
  };
  pad.onpointermove = event => {
    if (!stroke) return;
    for (const one of event.getCoalescedEvents?.().length ? event.getCoalescedEvents() : [event]) {
      const [x, y] = at(one), last = stroke[stroke.length - 1], far = Math.hypot(x - last[0], y - last[1]);
      if (far < 1.5) continue;
      const speed = far / Math.max(1, one.timeStamp - last[3]);
      stroke.push([x, y, last[2] * .7 + Math.max(1.1, 3.1 - speed * 1.3) * .3, one.timeStamp]);
    }
    drawPad();
  };
  pad.onpointerup = pad.onpointercancel = () => { if (!stroke) return; stroke = null; signer.picture = inkPicture(); drawPad(); };
  $("sclear").onclick = () => { signer.strokes = []; signer.picture = null; signer.marks = []; drawPad(); };
  $("sphoto").onclick = async () => {
    const url = await api.sign_photo();
    if (url === null) return;
    if (!url) { $("scount").textContent = t.signNoInk; return; }
    await useSign(url);
    drawPad();
  };
  document.querySelector(".inks").onchange = async event => {
    signer.ink = event.target.value;
    if (signer.strokes.length) signer.picture = inkPicture(); else if (signer.picture) await useSign(signer.picture.toDataURL());
    drawPad();
  };
  $("simg").onclick = event => {
    if (!signer.picture) { $("scount").textContent = t.signFirst; return; }
    const box = $("simg").getBoundingClientRect(), mark = { page: signer.page, w: .24, sheet: box.width / box.height };
    mark.x = (event.clientX - box.x) / box.width - mark.w / 2;
    mark.y = (event.clientY - box.y) / box.height - tall(mark) / 2;
    tidy(mark);
    signer.marks.push(mark);
    drawMarks();
  };
  $("sprev").onclick = () => signPage(signer.page - 1);
  $("snext").onclick = () => signPage(signer.page + 1);
  $("skeep").onchange = () => { if (!$("skeep").checked) api.sign_forget(); };
  $("scancel").onclick = () => $("signer").close();
  $("signer").onclose = () => { if (signer.job) api.hide_close(); signer.job = null; };
  $("ssave").onclick = async () => {
    const id = signer.job.id, marks = signer.marks.map(mark => ({ page: mark.page, box: [mark.x, mark.y, mark.x + mark.w, mark.y + tall(mark)] }));
    signer.job = null;
    const picture = signer.picture.toDataURL();
    $("signer").close();
    await api.sign_save(id, picture, marks, $("skeep").checked);
    refresh();
  };
  addEventListener("resize", () => { if ($("signer").open) drawPad(); });
}

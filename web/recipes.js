// Las recetas de Calicó: varios pasos en un botón. Usa lo de app.js.
const STEPS = ["join", "zip", "number", "stamp", "lock"];
let chosen = null, draft = null, draftTimer, draftTurn = 0;
const recipe = () => settings.recipes.find(one => one.id === chosen);
const stepsOf = one => STEPS.filter(name => one[name]);
const grouping = () => ["pdf", "ppt", "join", "desk", "scan"].includes(task) || task === "recipe" && !!recipe()?.join;
const dot = name => `<span class="dot" data-step="${name}" style="--c:var(--${name})"><svg><use href="#t-${name}"/></svg></span>`;

function drawCooks() {
  const list = settings.recipes.map(one => {
    const label = document.createElement("label"), input = document.createElement("input"), face = document.createElement("span");
    Object.assign(input, { type: "radio", name: "task", value: one.id, checked: task === "recipe" && one.id === chosen });
    input.onchange = () => { chosen = one.id; choose("recipe"); showPanel(); };
    face.innerHTML = '<svg><use href="#t-recipe"/></svg>';
    face.append(one.name);
    label.append(input, face);
    return label;
  });
  const fresh = button("plus", t.cookNew, () => openCook());
  fresh.id = "cooknew";
  fresh.append(t.cookNew);
  fresh.hidden = list.length >= 6;
  $("cooks").replaceChildren(...list, fresh);
}

// Lo que se ve debajo al elegir una receta.
function recipePanel() {
  const one = recipe(), chain = document.createElement("div"), name = field("name", 100, t.fileName);
  chain.className = "chain";
  chain.innerHTML = stepsOf(one).map(dot).join('<svg class="i"><use href="#i-right"/></svg>');
  chain.title = stepsOf(one).map(step => t.ingredients[step][0]).join(" → ");
  chain.append(button("", t.cookEdit, () => openCook(one), true));
  name.placeholder = t.fileNameEx;
  const caption = Object.assign(document.createElement("span"), { textContent: t.fileName, className: "lab" });
  const nodes = [chain, caption, name];
  if (one.lock) {
    const key = field("key", 40, t.recipeKey);
    key.placeholder = t.recipeKey;
    key.autocomplete = "off";
    nodes.push(key);
  }
  return [preview(), stack(...nodes)];
}

// Mientras trabaja, se encienden los pasos uno por uno.
function drawChain(active) {
  const now = active.find(job => job.task === "recipe" && job.status === "working"), stage = now?.stage === "pdf" ? "join" : now?.stage;
  const dots = [...document.querySelectorAll("#extra .dot")], at = dots.findIndex(node => node.dataset.step === stage);
  dots.forEach((node, n) => { node.classList.toggle("on", !!now && n === at); node.classList.toggle("todo", !!now && n > at); });
}

// ---------- crear o cambiar una receta ----------
const FRESH = { zip: () => "medium", number: () => ({ place: "bottom", count: "plain", cover: "all" }), stamp: () => ({ text: "", look: "diagonal", strength: "soft" }), join: () => true, lock: () => true };

function openCook(one) {
  draft = one ? structuredClone(one) : { name: "", join: true, zip: null, number: null, stamp: null, lock: false };
  $("ckname").value = draft.name;
  $("ckname").placeholder = t.cookNameEx;
  $("ckdrop").hidden = !one;
  $("ckdrop").textContent = t.cookDrop;
  $("ckdrop").dataset.sure = "";
  $("ckwarn").textContent = "";
  $("cookpeek").innerHTML = '<figure class="peek big"><div><img alt=""></div><figcaption></figcaption></figure>';
  $("ingredients").replaceChildren(...STEPS.map(ingredient));
  $("cook").showModal();
  if (!one) $("ckname").focus();
  peekDraft();
}

function ingredient(name) {
  const row = document.createElement("section"), head = document.createElement("label"), box = document.createElement("input"), more = document.createElement("div");
  const [title, about] = t.ingredients[name];
  head.innerHTML = `${dot(name)}<span class="what"><b>${title}</b><small>${about}</small></span>`;
  Object.assign(box, { type: "checkbox", checked: !!draft[name], value: name });
  head.append(box);
  more.className = "stackof";
  const fill = () => {
    row.classList.toggle("on", !!draft[name]);
    more.replaceChildren();
    if (!draft[name]) return;
    if (name === "zip") more.append(pills("zip", t.zips, peekDraft, draft));
    if (name === "number") more.append(pills("place", t.places, peekDraft, draft.number), pills("count", t.counts, peekDraft, draft.number), pills("cover", t.covers, peekDraft, draft.number));
    if (name === "stamp") {
      const text = Object.assign(document.createElement("input"), { type: "text", id: "ckstamp", maxLength: 60, value: draft.stamp.text, placeholder: t.stampEx, spellcheck: false });
      text.setAttribute("aria-label", t.stampText);
      text.oninput = () => { draft.stamp.text = text.value; peekDraft(); };
      more.append(text, pills("look", t.looks, peekDraft, draft.stamp), pills("strength", t.strengths, peekDraft, draft.stamp));
    }
  };
  box.onchange = () => { draft[name] = box.checked ? FRESH[name]() : name === "join" || name === "lock" ? false : null; fill(); peekDraft(); if (name === "stamp" && box.checked) $("ckstamp").focus(); };
  fill();
  row.append(head, more);
  return row;
}

function peekDraft() {
  $("ckwarn").textContent = "";
  clearTimeout(draftTimer);
  draftTimer = setTimeout(async () => {
    const turn = ++draftTurn, job = ready().find(one => setup.accepts.recipe.includes(one.kind) && !one.locked);
    const answer = await api.sample("recipe", job?.id ?? null, "", draft), img = $("cookpeek").querySelector("img");
    if (turn !== draftTurn || !img || !answer) return;
    img.src = answer.url;
    $("cookpeek").querySelector("figcaption").textContent = answer.real ? t.seeReal : t.seeBlank;
  }, 120);
}

function watchCook() {
  $("ckname").oninput = () => { draft.name = $("ckname").value; $("ckwarn").textContent = ""; };
  $("ckcancel").onclick = () => $("cook").close();
  $("cook").onclose = drawCooks;  // si canceló, vuelve a marcarse lo que estaba
  $("ckdrop").onclick = async () => {
    if (!$("ckdrop").dataset.sure) { $("ckdrop").dataset.sure = "1"; $("ckdrop").textContent = t.cookSure; return; }
    settings.recipes = await api.recipe_remove(draft.id);
    $("cook").close();
    choose(task === "recipe" && !recipe() ? "word" : task);
  };
  $("cksave").onclick = async () => {
    const warn = !draft.name.trim() ? [t.cookNeed, "ckname"] : !stepsOf(draft).length ? [t.cookEmpty] : draft.stamp && !draft.stamp.text.trim() ? [t.cookText, "ckstamp"] : null;
    if (warn) { $("ckwarn").textContent = warn[0]; if (warn[1]) $(warn[1]).focus(); return; }
    const saved = await api.recipe_save(draft);
    if (!saved) return;
    settings.recipes = saved.recipes;
    chosen = saved.id;
    $("cook").close();
    choose("recipe");
    showPanel();
  };
}

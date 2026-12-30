const toast = document.getElementById("toast");

function showToast(text) {
  toast.textContent = text;
  toast.hidden = false;
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => { toast.hidden = true; }, 3500);
}

function getHtml(code) {
  return code.replace(/\[(\/?(?:table|tbody|tr|td|div|font|sup|img|b|i|u)(?: [^\]]*)?)\]/g, "<$1>").replaceAll("\n", "<br>");
}

async function copyPost(button) {
  try {
    let text = button.dataset.copyText;
    if (button.dataset.copyUrl) {
      const response = await fetch(button.dataset.copyUrl);
      if (!response.ok) throw new Error("The post couldn't be made");
      text = await response.text();
    }
    await navigator.clipboard.write([new ClipboardItem({
      "text/plain": new Blob([text], { type: "text/plain" }), // for the forum's BBCode tab
      "text/html": new Blob([getHtml(text)], { type: "text/html" }), // for its Preview tab
    })]);
    showToast("Copied.");
  } catch (error) {
    showToast(`Not copied: ${error.message}`);
  }
}

function signIn(response) {
  const form = document.getElementById("sign-in");
  form.elements.credential.value = response.credential;
  form.submit();
}

const hasReached = {
  day: () => true,
  "play-in": (day) => day.next_stage !== 0 && day.next_stage !== 1,
  champion: (day) => !day.next_date,
};

async function runSim(panel, target) {
  const status = panel.querySelector("[data-sim-status]");
  const stop = panel.querySelector("[data-sim-stop]");
  const isDone = hasReached[target] || ((day) => day.date >= target || !day.next_date);
  let day = null, played = 0, stopped = false;
  stop.onclick = () => { stopped = true; };
  stop.hidden = target === "day";
  status.parentElement.hidden = false;
  status.textContent = "Reading lineups from the sheet…";
  panel.querySelectorAll("button:not([data-sim-stop]), select").forEach((control) => { control.disabled = true; });
  try {
    do {
      const response = await fetch(panel.dataset.simUrl, { method: "POST" });
      const result = await response.json().catch(() => ({ error: `The site answered ${response.status}` }));
      if (!response.ok) throw new Error(result.error);
      day = result;
      status.textContent = `${++played} day${played > 1 ? "s" : ""} played, through ${day.title}`;
    } while (!stopped && !isDone(day));
  } catch (error) {
    status.textContent = `${error.message}. ${played} day${played === 1 ? "" : "s"} played and saved.`;
    stop.hidden = true;
    return;
  }
  location.href = panel.dataset.dayUrl.replace("DAY", day.date);
}

function sortTable(header) {
  const body = header.closest("table").tBodies[0], column = header.cellIndex;
  const isUp = header.getAttribute("aria-sort") === "descending";
  header.parentElement.querySelectorAll("th").forEach((other) => other.removeAttribute("aria-sort"));
  header.setAttribute("aria-sort", isUp ? "ascending" : "descending");
  const getValue = (row) => { const text = row.cells[column].textContent.trim(); if (text === "–") return -1; return text === "" || isNaN(text) ? text : Number(text); };
  const compare = (a, b) => (typeof a === "number" && typeof b === "number" ? b - a : String(a).localeCompare(String(b)));
  body.append(...[...body.rows].sort((a, b) => compare(getValue(a), getValue(b)) * (isUp ? -1 : 1)));
  [...body.rows].forEach((row, i) => { if (row.cells[0].matches(".rank")) row.cells[0].textContent = i + 1; });
}

const editor = document.getElementById("edit-rating");

function openEditor({ editRating, name, offense, defense }) {
  const fields = editor.querySelector("form").elements;
  editor.querySelector("h2").textContent = name;
  fields.player_id.value = editRating;
  fields.offense.value = offense;
  fields.defense.value = defense;
  fields.overall.value = Number(offense) + Number(defense) - 75;
  editor.showModal();
}

function balanceRating(field) {
  const { overall, offense, defense } = field.form.elements;
  const total = Number(offense.value) + Number(defense.value);
  if (field !== overall) { overall.value = total - 75; return; }
  const change = Number(overall.value) + 75 - total;
  const half = Math.trunc(change / 2);
  offense.value = Number(offense.value) + change - half;
  defense.value = Number(defense.value) + half;
}

if (editor) {
  editor.addEventListener("change", (event) => balanceRating(event.target));
  editor.querySelector("[data-close]").addEventListener("click", () => editor.close());
}

document.addEventListener("click", (event) => {
  const edit = event.target.closest("[data-edit-rating]");
  if (edit) openEditor(edit.dataset);
  const button = event.target.closest("[data-copy-url], [data-copy-text]");
  if (button) copyPost(button);
  const sim = event.target.closest("[data-sim]");
  if (sim && (!sim.dataset.confirm || confirm(sim.dataset.confirm))) {
    const panel = sim.closest(".sim-panel");
    runSim(panel, sim.dataset.sim === "day" ? "day" : panel.querySelector("[data-sim-target]").value);
  }
  const header = event.target.closest(".sortable thead tr:last-child th");
  if (header) sortTable(header);
});

document.addEventListener("change", (event) => { if (event.target.matches("[data-submit]")) event.target.form.submit(); });

async function checkTrade(form) {
  const choices = new URLSearchParams([...new FormData(form)].filter(([, value]) => value));
  const address = `${location.pathname}?${choices}`;
  history.replaceState(null, "", address);
  const response = await fetch(address);
  if (!response.ok || address !== location.pathname + location.search) return;
  const page = new DOMParser().parseFromString(await response.text(), "text/html");
  if (address === location.pathname + location.search) document.getElementById("trade-result").replaceWith(page.getElementById("trade-result"));
}

document.addEventListener("change", (event) => {
  const form = event.target.closest("[data-trade]");
  if (!form || event.target.matches("[data-submit]")) return;
  if (event.target.matches("[type=checkbox]")) event.target.closest("tr").querySelectorAll("select").forEach((select) => { select.disabled = !event.target.checked; });
  checkTrade(form);
});

document.addEventListener("input", (event) => {
  if (!event.target.matches("[data-filter]")) return;
  const words = event.target.value.toLowerCase();
  document.querySelectorAll(`${event.target.dataset.filter} tbody tr`).forEach((row) => { row.hidden = !row.textContent.toLowerCase().includes(words); });
});

document.addEventListener("submit", (event) => {
  const form = event.target;
  if (form.dataset.confirmForm && !confirm(form.dataset.confirmForm)) return event.preventDefault();
  if (form.dataset.busy) { const button = form.querySelector("button"); button.textContent = form.dataset.busy; setTimeout(() => { button.disabled = true; }); }
});

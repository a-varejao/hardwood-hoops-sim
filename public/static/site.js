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
    showToast("Copied. Paste it into the forum post.");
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
  const getValue = (row) => { const text = row.cells[column].textContent.trim(); return text === "" || isNaN(text) ? text : Number(text); };
  const compare = (a, b) => (typeof a === "number" && typeof b === "number" ? b - a : String(a).localeCompare(String(b)));
  body.append(...[...body.rows].sort((a, b) => compare(getValue(a), getValue(b)) * (isUp ? -1 : 1)));
}

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-copy-url], [data-copy-text]");
  if (button) copyPost(button);
  const sim = event.target.closest("[data-sim]");
  if (sim && (!sim.dataset.confirm || confirm(sim.dataset.confirm))) {
    const panel = sim.closest(".sim-panel");
    runSim(panel, sim.dataset.sim === "day" ? "day" : panel.querySelector("[data-sim-target]").value);
  }
  const header = event.target.closest(".sortable thead th");
  if (header) sortTable(header);
});

document.addEventListener("change", (event) => { if (event.target.matches("[data-submit]")) event.target.form.submit(); });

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

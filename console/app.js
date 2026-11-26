// Landing board: the engagements of one simulated estate, and the lab's results. No framework, no build step.
const main = document.querySelector("main");
const tip = document.querySelector(".tip");
const cache = {};
const WHO = { rendered: "We fix it in rendered config", customer: "Customer fixes it, with a runbook", ask: "We ask a targeted question" };
const STAGE = { pull: "Pull images", schedule: "Schedule pods", start: "Start containers", identity: "Sign in", serve: "Serve traffic" };
const TARGET = { eks: "AWS EKS", gke: "Google GKE", aks: "Azure AKS", stackit: "STACKIT SKE", onprem: "On-prem" };
let selected = null;

async function load(name) {
  if (!cache[name]) cache[name] = fetch(`data/${name}.json`).then((r) => {
    if (!r.ok) throw new Error(`data/${name}.json answered ${r.status}`);
    return r.json();
  }).catch((e) => { delete cache[name]; throw e; });
  return cache[name];
}

function el(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (k === "style") Object.assign(n.style, v);
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v);
  }
  for (const k of kids.flat()) if (k != null) n.append(k.nodeType ? k : document.createTextNode(String(k)));
  return n;
}

function renderLoading(target, rows = 8) {
  target.replaceChildren(el("div", { class: "skeleton", role: "status", "aria-label": "Loading" }, Array.from({ length: rows }, () => el("i"))));
}
function renderError(target, err, retry) {
  target.replaceChildren(el("div", { class: "state error", role: "alert" },
    el("b", {}, "The data did not load."),
    el("p", {}, `${err.message}. Run \`python -m lab report\` to write it, then retry.`),
    el("button", { onclick: retry }, "Retry")));
}
function renderEmpty(target, title, body) {
  target.replaceChildren(el("div", { class: "state" }, el("b", {}, title), el("p", {}, body)));
}

const pct = (x) => `${Math.round(x * 100)}%`;
const fmt = (x, d = 0) => Number(x).toLocaleString("en", { maximumFractionDigits: d, minimumFractionDigits: d });

function showTip(e, text) { tip.textContent = text; tip.hidden = false; tip.style.left = `${e.clientX + 12}px`; tip.style.top = `${e.clientY + 12}px`; }
function hideTip() { tip.hidden = true; }

// view: estate
async function estate() {
  renderLoading(main);
  let data;
  try { data = await load("estate"); } catch (err) { return renderError(main, err, estate); }
  const rows = data.customers || [];
  if (!rows.length) return renderEmpty(main, "No engagements in this estate yet", "Kick off an engagement and run the probe; it shows up here with its findings.");
  const all = rows.flatMap((c) => c.findings);
  const blockers = all.filter((f) => f.severity === "blocker");
  const live = rows.filter((c) => c.live != null);
  const days = live.map((c) => c.daysToLive).sort((a, b) => a - b);
  const median = days.length ? days[Math.floor(days.length / 2)] : null;
  const count = (k) => all.filter((f) => f.resolution === k).length;
  const span = data.horizonDays;
  const x = (d) => `${(100 * d) / span}%`;

  const lede = el("section", { class: "lede" },
    el("h1", {}, `${rows.length} engagements, ${live.length} live`),
    el("p", {}, "Median ", el("b", {}, `${median} days`), " from kickoff to live. The probe found ", el("b", {}, `${blockers.length} blockers`),
      " before install day: ", el("b", {}, `${count("rendered")} fixed in rendered config`), `, ${count("customer")} handed to customers with runbooks, and `,
      `${count("ask")} questions asked where the probe could not see.`));
  const key = el("div", { class: "key" },
    ...["rendered", "customer", "ask"].map((k) => el("span", {}, el("i", { class: `sw ${k}` }), WHO[k])),
    el("span", {}, "○ installed  ● live"));

  const weeks = el("div", { class: "weeks muted" }, ...Array.from({ length: Math.floor((span - 1) / 28) + 1 }, (_, i) => el("span", { style: { left: x(i * 28) } }, `week ${i * 4}`)));
  const board = el("div", { class: "board", role: "list" },
    el("div", { class: "row head" }, el("span", {}, "Customer"), weeks, el("span", { class: "days" }, "Days to live")));
  rows.forEach((c, i) => {
    const lane = el("div", { class: "lane", style: { "--i": i } });
    for (let w = 0; w <= span; w += 28) lane.append(el("i", { class: "grid-line", style: { left: x(w) } }));
    const end = c.live ?? span;
    lane.append(el("i", { class: "track", style: { left: x(c.kickoff), width: x(end - c.kickoff) } }));
    c.findings.forEach((f, k) => {
      const t = el("i", { class: `tick ${f.resolution}`, style: { left: `calc(${x(c.probe)} + ${(k % 6) * 9}px)`, top: k < 6 ? "2px" : "calc(100% - 9px)" } });
      t.addEventListener("mousemove", (e) => showTip(e, `${f.message} ${WHO[f.resolution]}.`));
      t.addEventListener("mouseleave", hideTip);
      lane.append(t);
    });
    lane.append(el("i", { class: "install", style: { left: x(c.installed) } }));
    if (c.live != null) lane.append(el("i", { class: "live", style: { left: x(c.live) } }));
    lane.addEventListener("mousemove", (e) => { if (e.target === lane) showTip(e, `Kickoff day ${c.kickoff}, installed day ${c.installed}, live ${c.live ?? "after the horizon"}`); });
    lane.addEventListener("mouseleave", hideTip);
    const row = el("button", { class: "row", role: "listitem", "aria-pressed": String(selected === c.id), onclick: () => { selected = c.id; estate(); } },
      el("span", { class: "who" }, el("b", {}, c.name), el("span", {}, `${TARGET[c.target]}${c.airgapped ? ", air-gapped" : ""}${c.gpus ? `, ${c.gpus} GPU` : ""}`)),
      lane,
      el("span", { class: "days num" }, c.daysToLive ?? "—"));
    board.append(row);
  });
  const panelHost = el("div");
  main.replaceChildren(lede, key, el("div", { class: "layout" }, board, panelHost),
    el("p", { class: "muted" }, `Seed ${data.seed}, design “${data.design}”, ${span} days.`));
  detail(panelHost, rows.find((c) => c.id === selected) || rows[0]);
}

// view: detail
function detail(host, c) {
  if (!c) return renderLoading(host, 4);
  if (!c.findings) return renderError(host, new Error("This engagement has no findings record"), () => detail(host, c));
  const panel = el("aside", { class: "panel", "aria-label": `${c.name} details` },
    el("div", {}, el("h2", {}, c.name), el("p", { class: "muted" }, `${TARGET[c.target]} (${c.distribution}), ${c.sector}${c.airgapped ? ", air-gapped" : ""}`)),
    el("div", { class: "facts" },
      el("div", {}, el("b", { class: "num" }, c.daysToLive ?? "—"), el("span", {}, "days to live")),
      el("div", {}, el("b", { class: "num" }, c.failedInstalls), el("span", {}, "failed installs")),
      el("div", {}, el("b", { class: "num" }, `${c.prevented}/${c.incidents}`), el("span", {}, "incidents prevented"))));
  if (!c.findings.length) {
    const empty = el("div");
    renderEmpty(empty, "The probe found nothing to fix", "Every check passed on the first probe; the install went ahead on the planned day.");
    panel.append(empty);
  } else {
    let last = null;
    for (const f of c.findings) {
      if (f.stage !== last) { panel.append(el("p", { class: "stage" }, STAGE[f.stage])); last = f.stage; }
      panel.append(el("div", { class: "finding" }, el("i", { class: `tick ${f.resolution}` }), el("b", {}, f.message),
        el("span", { class: `who-fixes ${f.resolution}` }, WHO[f.resolution]), el("p", {}, f.runbook)));
    }
  }
  host.replaceChildren(panel);
}

// view: results
async function results() {
  renderLoading(main, 10);
  let r;
  try { r = await load("results"); } catch (err) { return renderError(main, err, results); }
  if (!r.dev || !r.dev.designs) return renderEmpty(main, "No lab results yet", "Run `python -m lab dev` and `python -m lab report` to fill this page.");
  const d = r.dev.designs;
  const order = ["checklist", "agent_unchecked", "platform", "no_preflight", "no_render", "no_readiness", "all_at_once", "rca_unchecked"];
  const maxDays = Math.max(...order.map((k) => d[k].daysToLiveMedian));
  const maxMin = Math.max(...order.map((k) => d[k].incidentMinutesPerCustomerMonth));
  const table = el("table", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Design"), el("th", {}, "Median days to live"), el("th", { class: "n" }, "Known before install"),
      el("th", { class: "n" }, "Failed installs"), el("th", {}, "Incident minutes per customer-month"), el("th", { class: "n" }, "Bad-release hits"))),
    el("tbody", {}, order.map((k) => el("tr", { class: k === "platform" ? "ours" : "" },
      el("td", {}, r.dev.labels[k]),
      el("td", {}, el("span", { class: "bar" }, el("i", { style: { width: `${(8 * d[k].daysToLiveMedian) / maxDays}rem` } }), el("span", { class: "num" }, fmt(d[k].daysToLiveMedian)))),
      el("td", { class: "n num" }, pct(d[k].knownBeforeInstall)),
      el("td", { class: "n num" }, fmt(d[k].failedInstallsPerEngagement, 2)),
      el("td", {}, el("span", { class: "bar" }, el("i", { style: { width: `${(8 * d[k].incidentMinutesPerCustomerMonth) / maxMin}rem` } }), el("span", { class: "num" }, fmt(d[k].incidentMinutesPerCustomerMonth)))),
      el("td", { class: "n num" }, fmt(d[k].releaseHits, 1))))));
  const held = r.gates.heldout || [];
  const gates = el("table", {},
    el("thead", {}, el("tr", {}, el("th", {}, "Gate"), el("th", { class: "n" }, "Dev seeds"), el("th", { class: "n" }, "Held-out seeds"))),
    el("tbody", {}, r.gates.dev.map((g, i) => el("tr", {}, el("td", {}, g.text),
      el("td", { class: `n num ${g.pass ? "pass" : "fail"}` }, `${g.pass ? "✓" : "✕"} ${fmt(g.value, 2)}`),
      el("td", { class: `n num ${held[i] ? (held[i].pass ? "pass" : "fail") : "muted"}` }, held[i] ? `${held[i].pass ? "✓" : "✕"} ${fmt(held[i].value, 2)}` : "not run")))));
  main.replaceChildren(
    el("section", { class: "lede" }, el("h1", {}, "How the landing kit is measured"),
      el("p", {}, `Every design lands the same ${r.dev.perSeed.engagements} simulated customers per seed with the same luck: the same hidden blockers, fix times, incidents and releases. Seeds ${r.dev.seeds.join(", ")}.`)),
    el("section", { class: "section" }, el("h2", {}, "Every design"), table),
    el("section", { class: "section" }, el("h2", {}, "Gates"), el("p", {}, "Frozen before the held-out seeds ran once."), gates));
}

function route() {
  const view = location.hash === "#results" ? "results" : "estate";
  document.querySelectorAll("nav a").forEach((a) => { if (a.dataset.view !== view) a.removeAttribute("aria-current"); else a.setAttribute("aria-current", "page"); });
  (view === "results" ? results : estate)();
}
window.addEventListener("hashchange", route);
route();

/* Credit Ledger demo UI.
   Data comes from the live agents (/api/ledger) when the FastAPI server runs,
   otherwise from data/ledger.js, written by `python -m backend.run`. */
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const day = (s) => `${Number(s.slice(8, 10))} ${MONTHS[Number(s.slice(5, 7)) - 1]}`;
  const time = (s) => s.slice(11, 16);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  let D = null;
  let started = false, finished = false, timers = [];
  const shown = new Set();

  async function load() {
    if (location.protocol.startsWith("http")) {
      try {
        const r = await fetch("api/ledger", { cache: "no-store" });
        if (r.ok && (r.headers.get("content-type") || "").includes("json")) return await r.json();
      } catch (_) { /* no server: use the generated file */ }
    }
    return window.LEDGER;
  }

  function bind() {
    const s = D.subject, f = D.review_on_file;
    const vals = {
      name: s.name, first: s.name.split(" ")[0], team: s.team, manager: s.manager,
      closed: f.closed_items, rating: f.rating, note: f.manager_note,
      engine: `Orchestrated by ${D.meta.engine}. Model: ${D.meta.model}.`,
    };
    $$("[data-bind]").forEach((el) => { el.textContent = vals[el.dataset.bind]; });
    D.totals.kept = D.entries.filter((e) => e.status === "kept").length;
  }

  /* ---------- Chapters ---------- */
  function go(n) {
    $$(".chapter").forEach((c) => { c.hidden = c.dataset.ch !== String(n); });
    $$(".tab").forEach((t) => t.toggleAttribute("aria-current", t.dataset.go === String(n)));
    $$(".tab").forEach((t) => { if (t.dataset.go === String(n)) t.setAttribute("aria-current", "page"); });
    window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
    if (n === 2 && !started) start();
    if (n === 3) { if (!finished) skip(); renderStatement(); }
    if (n === 4) renderTeam();
  }

  /* ---------- II. Replay the agents' trace ---------- */
  const DELAY = { start: 700, tool: 950, skip: 750, found: 1100, link: 1400, drop: 1400, metric: 850, note: 700, done: 900 };

  function start() {
    started = true; finished = false;
    timers.forEach(clearTimeout); timers = [];
    shown.clear();
    $("#rows").innerHTML = ""; $("#log").innerHTML = "";
    $("#bookEmpty").hidden = false; $("#toStatement").hidden = true;
    $$("[data-t]").forEach((el) => { el.textContent = "0"; });
    $$(".pipeline li").forEach((li) => li.classList.remove("on", "done"));
    let t = 400;
    D.trace.forEach((ev, i) => {
      timers.push(setTimeout(() => step(ev, i), t));
      t += reduced ? 60 : (DELAY[ev.kind] || 800);
    });
    timers.push(setTimeout(finish, t + 200));
  }

  function setAgent(name) {
    let seen = false;
    $$(".pipeline li").forEach((li) => {
      const me = li.dataset.agent === name;
      if (me) seen = true;
      li.classList.toggle("on", me);
      li.classList.toggle("done", !seen);
    });
  }

  function step(ev, i) {
    setAgent(ev.agent);
    log(ev, true);
    if (ev.ref) addRow(D.entries.find((e) => e.id === ev.ref || (e.proofs || []).some((p) => p.id === ev.ref)), true);
    if (ev.agent === "Linker" && ev.kind === "found") {
      D.entries.filter((e) => e.kind === "answer").forEach((e, k) => {
        timers.push(setTimeout(() => addRow(e, true), reduced ? 0 : k * 22));
      });
    }
    if (ev.agent === "Impact" && D.trace[i - 1] && D.trace[i - 1].agent !== "Impact") countTotals();
  }

  function log(ev, fresh) {
    const li = document.createElement("li");
    if (fresh) li.className = "fresh";
    li.innerHTML = `<span class="who">${esc(ev.agent)}</span>` +
      (ev.call ? `<code>${esc(ev.call)}</code>` : "") +
      `<span class="k-${esc(ev.kind)}">${esc(ev.text)}</span>`;
    const list = $("#log");
    list.appendChild(li);
    list.scrollTop = list.scrollHeight;
  }

  function addRow(e, fresh) {
    if (!e || shown.has(e.id)) return;
    shown.add(e.id);
    $("#bookEmpty").hidden = true;
    const tr = document.createElement("tr");
    tr.className = `row ${e.status}${fresh && !reduced ? " new" : ""}`;
    tr.dataset.id = e.id; tr.dataset.date = e.date; tr.tabIndex = 0;
    tr.setAttribute("aria-label", `${e.text}, for ${e.who}. ${e.outcome}. Open evidence.`);
    tr.innerHTML =
      `<td class="d">${day(e.date)}</td>` +
      `<td class="entry"><span class="hl">${esc(e.text)}</span>${e.late ? '<span class="late">after 9 pm</span>' : ""}</td>` +
      `<td class="for">${esc(e.who)}${e.team && e.team !== "All" ? `<span class="team">${esc(e.team)}</span>` : ""}</td>` +
      `<td class="out">${esc(e.outcome)}</td>`;
    const body = $("#rows");
    const after = [...body.children].find((r) => r.dataset.date > e.date);
    body.insertBefore(tr, after || null);
    if (fresh && !reduced) tr.scrollIntoView({ block: "nearest" });
    const kept = $$("#rows .row.kept").length;
    $('[data-t="answers_linked"]').textContent = kept;
  }

  function countTotals() {
    $$("[data-t]").forEach((el) => {
      const key = el.dataset.t === "answers_linked" ? "kept" : el.dataset.t;
      countUp(el, D.totals[key]);
    });
  }

  function countUp(el, to) {
    const from = Number(el.textContent) || 0;
    if (reduced || from === to) { el.textContent = to; return; }
    const t0 = performance.now(), dur = 900;
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / dur);
      el.textContent = Math.round(from + (to - from) * (1 - Math.pow(1 - p, 3)));
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  function finish() {
    finished = true;
    $$(".pipeline li").forEach((li) => { li.classList.remove("on"); li.classList.add("done"); });
    D.entries.forEach((e) => addRow(e, false));
    $$("[data-t]").forEach((el) => {
      el.textContent = D.totals[el.dataset.t === "answers_linked" ? "kept" : el.dataset.t];
    });
    $("#toStatement").hidden = false;
  }

  function skip() {
    if (!started) { started = true; }
    timers.forEach(clearTimeout); timers = [];
    $("#log").innerHTML = "";
    D.trace.forEach((ev) => log(ev, false));
    finish();
  }

  /* ---------- Evidence slip ---------- */
  function openSlip(id) {
    const e = D.entries.find((x) => x.id === id) || D.entries.find((x) => x.proofs.some((p) => p.id === id));
    if (!e) return;
    const P = e.proofs;
    let html = `<h3>${esc(e.text)}</h3><p class="meta">For ${esc(e.who)}${e.team && e.team !== "All" ? `, ${esc(e.team)}` : ""}. ${day(e.date)} 2026.</p>`;
    const msg = (m, cls) => `<div class="ev ${cls}"><div class="ev-h"><span><b>${esc(m.author)}</b> in ${esc(m.channel)}</span><span>${day(m.ts)}, ${time(m.ts)}</span></div><p>${esc(m.text)}</p></div>`;
    if (e.kind === "answer") {
      html += msg(P[0], "") + msg(P[1], "reply");
      if (e.status === "kept") {
        const pr = P[2];
        html += `<div class="gap">${esc(e.outcome.replace(/^\S+ merged /, ""))}</div>` +
          `<div class="ev pr"><div class="ev-h"><span><b>${esc(pr.author)}</b> merged ${esc(pr.id)}</span><span>${day(pr.ts)}, ${time(pr.ts)}</span></div><p>${esc(pr.title)}</p></div>` +
          `<p class="verdict">Kept. The answer was followed by a merged change on the same topic, by the person who asked.</p>`;
      } else {
        html += `<div class="gap none">Nothing on this topic from ${esc(e.who.split(" ")[0])} in the next 72 hours</div>` +
          `<p class="verdict no">Dropped. There is no proof the reply led anywhere, so it earns no credit.</p>`;
      }
    } else if (e.kind === "review") {
      const r = P[0];
      html += `<div class="ev pr"><div class="ev-h"><span><b>${esc(r.author)}</b> opened ${esc(r.id)}</span></div><p>${esc(r.title)}</p></div>` +
        `<div class="ev reply"><div class="ev-h"><span><b>${esc(D.subject.name)}</b> reviewed</span><span>${day(r.ts)}, ${time(r.ts)}</span></div><p>${esc(r.text)}</p></div>` +
        `<p class="verdict">Kept. The change was fixed before release.</p>`;
    } else if (e.kind === "incident") {
      const x = P[0];
      html += `<div class="ev pr"><div class="ev-h"><span><b>${esc(x.id)}</b> acknowledged by ${esc(x.acknowledged_by)}</span></div><p>${esc(x.title)}</p></div>` +
        `<div class="gap">Resolved at ${time(x.ts)} by ${esc(x.author)}</div>` +
        `<div class="ev"><div class="ev-h"><span><b>The fix</b></span></div><p>${esc(x.text)}</p></div>` +
        `<p class="verdict">Kept. The incident record names the person who resolved it.</p>`;
    } else if (e.kind === "doc") {
      const x = P[0];
      html += `<div class="ev"><div class="ev-h"><span><b>${esc(x.author)}</b> wrote ${esc(x.id)}</span><span>${day(x.ts)}</span></div><p>${esc(x.title)}</p></div>` +
        `<div class="gap">Opened in their first week by</div>` +
        `<div class="ev"><p>${x.viewers.map(esc).join(", ")}</p></div>` +
        `<p class="verdict">Kept. Every new joiner this half used it.</p>`;
    }
    $("#slipBody").innerHTML = html;
    const slip = $("#slip");
    slip.hidden = false;
    slip.style.animation = "none"; void slip.offsetWidth; slip.style.animation = "";
    $(".slip-close").focus();
  }
  const closeSlip = () => { $("#slip").hidden = true; };

  /* ---------- III. Statement ---------- */
  let statementDone = false;
  function renderStatement() {
    $$("[data-t2]").forEach((el) => countUp(el, D.totals[el.dataset.t2 === "answers_linked" ? "kept" : el.dataset.t2]));
    if (statementDone) return;
    statementDone = true;
    $("#lines").innerHTML = D.statement.map((l) => {
      const refs = l.proofs.map((p) => `<button data-ref="${esc(p)}">${esc(p)}</button>`).join("");
      return `<li class="${l.private ? "private off" : ""}"><input type="checkbox" ${l.private ? "" : "checked"} aria-label="Include this line" data-line="${esc(l.id)}">` +
        `<div><span class="txt">${esc(l.text)}</span>` +
        (l.private ? `<span class="priv">Only you can see this line. It is never shared.</span>`
                   : `<span class="refs">Proof: ${refs}</span>`) + `</div></li>`;
    }).join("");
    $$('#lines li.private input').forEach((i) => { i.disabled = true; });
  }

  function share() {
    const btn = $('[data-action="share"]');
    const n = $$('#lines input:checked').length;
    const today = new Date();
    const stamp = $("#sharedStamp");
    stamp.textContent = `Shared with ${D.subject.manager}, ${today.getDate()} ${MONTHS[today.getMonth()]} ${today.getFullYear()}`;
    stamp.hidden = false; stamp.classList.remove("go"); void stamp.offsetWidth; stamp.classList.add("go");
    btn.hidden = true;
    $$('#lines input').forEach((i) => { i.disabled = true; });
    $("#shareHint").textContent = `Shared ${n} line${n === 1 ? "" : "s"}, each with its proof. The private line stayed with you.`;
  }

  /* ---------- IV. Team ---------- */
  const CONSENT = new Set(["ananya", "karthik", "sana"]);
  const CENTERS = { Payments: [250, 200], Checkout: [720, 170], Mobile: [800, 430], Risk: [480, 470], Data: [170, 440] };
  let teamDone = false, alias = {};

  function renderTeam() {
    const T = D.team;
    const ranked = [...T.nodes].sort((a, b) => b.given - a.given);
    alias = {}; ranked.forEach((n, i) => { alias[n.id] = `Person ${String.fromCharCode(65 + i)}`; });
    const label = (id) => ($("#names").checked && CONSENT.has(id)) ? T.nodes.find((n) => n.id === id).name : alias[id];
    $("#teamLede").textContent = `Three people give ${T.top3_share}% of the help that leads to a shipped change.`;

    const pos = {};
    Object.entries(CENTERS).forEach(([team, [cx, cy]]) => {
      const members = T.nodes.filter((n) => n.team === team);
      members.forEach((n, i) => {
        const a = (i / members.length) * Math.PI * 2 - Math.PI / 2;
        const r = members.length > 1 ? 74 : 0;
        pos[n.id] = [cx + Math.cos(a) * r, cy + Math.sin(a) * r * .8];
      });
    });
    const rad = (n) => 5 + Math.sqrt(n.given) * 4.2;
    const top = new Set(T.top3);
    let svg = `<title>Who helps whom</title>`;
    Object.entries(CENTERS).forEach(([team, [cx, cy]]) => {
      svg += `<text x="${cx}" y="${cy - 104}" text-anchor="middle" fill="#9A9AA6" font-size="15" font-weight="700">${team}</text>`;
    });
    T.edges.forEach((e) => {
      const [x1, y1] = pos[e.from], [x2, y2] = pos[e.to];
      const mx = (x1 + x2) / 2 + (y2 - y1) * .18, my = (y1 + y2) / 2 - (x2 - x1) * .18;
      const hot = top.has(e.from);
      svg += `<path d="M${x1.toFixed(1)} ${y1.toFixed(1)}Q${mx.toFixed(1)} ${my.toFixed(1)} ${x2.toFixed(1)} ${y2.toFixed(1)}" fill="none" stroke="${hot ? "#FFE600" : "#C4C4CD"}" stroke-opacity="${hot ? .38 : .16}" stroke-width="${(0.8 + e.n * .7).toFixed(1)}"/>`;
    });
    ranked.slice().reverse().forEach((n) => {
      const [x, y] = pos[n.id], r = rad(n), t = top.has(n.id);
      if (t) svg += `<circle cx="${x}" cy="${y}" r="${r + 8}" fill="none" stroke="#FFE600" stroke-opacity=".35" stroke-width="6"/>`;
      svg += `<circle cx="${x}" cy="${y}" r="${r}" fill="${t ? "#FFE600" : "#2E2E38"}" stroke="${t ? "#FFE600" : "#9A9AA6"}" stroke-width="1.5"><title>${esc(label(n.id))}: ${n.given} answers that led to an outcome</title></circle>`;
      if (n.given >= 3) svg += `<text x="${x}" y="${y + r + 20}" text-anchor="middle" fill="${t ? "#FFFFFF" : "#C4C4CD"}" font-size="${t ? 15 : 13}" font-weight="${t ? 700 : 400}">${esc(label(n.id))}</text>`;
    });
    const net = $("#net");
    net.setAttribute("viewBox", "0 0 980 590");
    net.innerHTML = svg;

    $("#risks").innerHTML = T.risks.slice(0, 6).map((r) =>
      `<tr><td>${esc(r.topic)}</td><td>${esc(label(r.person))}</td><td class="num">${r.share}%</td><td class="num">${r.answers}</td></tr>`).join("");
    teamDone = true;
  }

  /* ---------- Wiring ---------- */
  document.addEventListener("click", (ev) => {
    const g = ev.target.closest("[data-go]");
    if (g) { go(Number(g.dataset.go)); return; }
    const a = ev.target.closest("[data-action]");
    if (a) {
      const act = a.dataset.action;
      if (act === "run") go(2);
      if (act === "replay") start();
      if (act === "skip") skip();
      if (act === "share") share();
      if (act === "close") closeSlip();
      return;
    }
    const ref = ev.target.closest("[data-ref]");
    if (ref) { openSlip(ref.dataset.ref); return; }
    const row = ev.target.closest(".row");
    if (row) openSlip(row.dataset.id);
  });
  document.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape") closeSlip();
    if ((ev.key === "Enter" || ev.key === " ") && ev.target.classList && ev.target.classList.contains("row")) {
      ev.preventDefault(); openSlip(ev.target.dataset.id);
    }
  });
  document.addEventListener("change", (ev) => {
    if (ev.target.id === "names" && teamDone) renderTeam();
    if (ev.target.dataset && ev.target.dataset.line) ev.target.closest("li").classList.toggle("off", !ev.target.checked);
  });

  load().then((data) => {
    D = data;
    if (!D) { document.body.insertAdjacentHTML("afterbegin", "<p>Run <code>python -m backend.run</code> first to generate the ledger.</p>"); return; }
    bind();
  });
})();

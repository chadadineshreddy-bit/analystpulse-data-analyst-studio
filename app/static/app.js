const fmtUSD = (v) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(v || 0);
const fmtNum = (v) => new Intl.NumberFormat("en-US").format(v || 0);

let lastSqlResult = { columns: [], rows: [] };
let lastCsvState = { sampleKey: null, cleanedCsv: null };
let selectedEstimatorSkills = new Set(["SQL", "Python", "Power BI"]);

function switchTab(tabId) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tabId}`));
}

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

async function fetchJSON(url, options = {}) {
  const res = await fetch(url, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `Error ${res.status}`);
  return data;
}

async function initFilters() {
  const f = await fetchJSON("/api/filters");
  const addOpts = (id, items) => {
    const sel = document.getElementById(id);
    items.forEach((v) => {
      const o = document.createElement("option");
      o.value = v;
      o.textContent = v;
      sel.appendChild(o);
    });
  };
  addOpts("f-year", f.years);
  addOpts("f-role", f.roles);
  addOpts("f-seniority", f.seniorities);
  addOpts("f-mode", f.work_modes);
  addOpts("f-region", f.regions);

  ["f-year", "f-role", "f-seniority", "f-mode", "f-region"].forEach((id) => {
    document.getElementById(id).addEventListener("change", loadMarketDashboard);
  });
  document.getElementById("reset-filters-btn").addEventListener("click", () => {
    ["f-year", "f-role", "f-seniority", "f-mode", "f-region"].forEach((id) => (document.getElementById(id).value = "All"));
    loadMarketDashboard();
  });

  // Render skill chips in Estimator tab
  const chipsWrap = document.getElementById("est-skills-chips");
  chipsWrap.innerHTML = "";
  f.skills.forEach((sk) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `skill-chip ${selectedEstimatorSkills.has(sk) ? "selected" : ""}`;
    btn.textContent = sk;
    btn.onclick = () => {
      if (selectedEstimatorSkills.has(sk)) selectedEstimatorSkills.delete(sk);
      else selectedEstimatorSkills.add(sk);
      btn.classList.toggle("selected");
      runSalaryEstimate();
    };
    chipsWrap.appendChild(btn);
  });
}

function renderMonthlyChart(monthly) {
  const wrap = document.getElementById("monthly-chart");
  if (!monthly.length) {
    wrap.innerHTML = '<p class="muted">No postings match the current filters.</p>';
    return;
  }
  const w = 720, h = 265;
  const pad = { top: 24, right: 18, bottom: 38, left: 48 };
  const cw = w - pad.left - pad.right;
  const ch = h - pad.top - pad.bottom;
  const maxVal = Math.max(...monthly.map((m) => Math.max(m.postings, m.rolling_3m_postings || 0)), 1) * 1.15;
  const stepX = cw / monthly.length;
  const barW = Math.max(8, stepX * 0.62);
  const yPos = (v) => pad.top + ch - (v / maxVal) * ch;

  let grid = "", bars = "", labels = "", pts = [];
  for (let i = 0; i <= 4; i++) {
    const v = Math.round((maxVal / 4) * i);
    const y = yPos(v);
    grid += `<line x1="${pad.left}" y1="${y}" x2="${w - pad.right}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3 3"/>`;
    grid += `<text x="${pad.left - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">${v}</text>`;
  }

  monthly.forEach((m, i) => {
    const cx = pad.left + i * stepX + stepX / 2;
    const by = yPos(m.postings);
    bars += `<rect class="m-bar" data-idx="${i}" x="${cx - barW / 2}" y="${by}" width="${barW}" height="${pad.top + ch - by}" rx="3" fill="#0f766e" opacity="0.82"/>`;
    pts.push(`${cx},${yPos(m.rolling_3m_postings || m.postings)}`);
    if (monthly.length <= 14 || i % 2 === 0) {
      labels += `<text x="${cx}" y="${h - 12}" text-anchor="middle" font-size="10" fill="#64748b">${m.year_month.slice(2)}</text>`;
    }
  });

  wrap.innerHTML = `
    <div class="chart-tooltip" id="m-tip"></div>
    <svg viewBox="0 0 ${w} ${h}" style="width:100%;height:auto;display:block;">
      ${grid}
      ${bars}
      <polyline fill="none" stroke="#2563eb" stroke-width="2.5" points="${pts.join(" ")}"/>
      ${labels}
      <circle cx="${pad.left + 8}" cy="10" r="4" fill="#0f766e"/><text x="${pad.left + 16}" y="14" font-size="11" fill="#334155">Monthly Postings</text>
      <line x1="${pad.left + 128}" y1="10" x2="${pad.left + 148}" y2="10" stroke="#2563eb" stroke-width="2.5"/><text x="${pad.left + 154}" y="14" font-size="11" fill="#334155">3M Rolling Avg</text>
    </svg>
  `;

  const tip = document.getElementById("m-tip");
  wrap.querySelectorAll(".m-bar").forEach((bar) => {
    bar.addEventListener("mousemove", (e) => {
      const m = monthly[Number(bar.dataset.idx)];
      tip.style.display = "block";
      tip.innerHTML = `<strong>${m.year_month}</strong><br/>Postings: ${fmtNum(m.postings)} (3M Avg: ${m.rolling_3m_postings})<br/>Avg Pay: ${fmtUSD(m.avg_salary_usd)}`;
      const rect = wrap.getBoundingClientRect();
      tip.style.left = `${Math.min(rect.width - 170, Math.max(8, e.clientX - rect.left + 10))}px`;
      tip.style.top = `${Math.max(6, e.clientY - rect.top - 48)}px`;
    });
    bar.addEventListener("mouseleave", () => (tip.style.display = "none"));
  });
}

async function loadMarketDashboard() {
  const qs = new URLSearchParams({
    year: document.getElementById("f-year").value,
    role: document.getElementById("f-role").value,
    seniority: document.getElementById("f-seniority").value,
    work_mode: document.getElementById("f-mode").value,
    region: document.getElementById("f-region").value,
  });
  const d = await fetchJSON(`/api/market-dashboard?${qs.toString()}`);
  const k = d.kpis;

  document.getElementById("dq-banner-badge").innerHTML = `
    <div class="banner-stat">ETL QA: <strong>${d.dq_summary.status}</strong> (${d.dq_summary.issues_remediated} anomalies cleaned)</div>
    <div class="banner-stat">FK Violations: <strong>${d.dq_summary.fk_violations}</strong></div>
  `;

  document.getElementById("market-kpis").innerHTML = `
    <div class="kpi-card"><div class="k-title">Job Postings</div><div class="k-value">${fmtNum(k.total_postings)}</div><div class="k-sub">${fmtNum(k.hiring_companies)} companies</div></div>
    <div class="kpi-card"><div class="k-title">Avg Mid Salary</div><div class="k-value">${fmtUSD(k.avg_salary_usd)}</div><div class="k-sub">Annual USD</div></div>
    <div class="kpi-card"><div class="k-title">Python+SQL+PBI</div><div class="k-value">${k.core_stack_pct}%</div><div class="k-sub">${fmtNum(k.core_stack_jobs)} postings</div></div>
    <div class="kpi-card"><div class="k-title">Remote Share</div><div class="k-value">${k.remote_share_pct}%</div><div class="k-sub">Fully remote</div></div>
    <div class="kpi-card"><div class="k-title">Avg Applicants</div><div class="k-value">${k.avg_applicants}</div><div class="k-sub">Per posting</div></div>
    <div class="kpi-card"><div class="k-title">Skills Tracked</div><div class="k-value">${d.skills.length}</div><div class="k-sub">Star schema dims</div></div>
  `;

  renderMonthlyChart(d.monthly);

  document.getElementById("skills-bars").innerHTML = d.skills.slice(0, 9).map((s) => `
    <div>
      <div class="bar-head">
        <span><strong>${s.skill_name}</strong> <span class="muted">(${s.skill_category})</span></span>
        <span>${s.demand_pct}% • <strong>${fmtUSD(s.avg_salary_usd)}</strong></span>
      </div>
      <div class="bar-track"><div class="bar-fill" style="width:${Math.min(100, s.demand_pct)}%"></div></div>
    </div>
  `).join("");

  document.querySelector("#roles-table tbody").innerHTML = d.roles_matrix.map((r) => `
    <tr>
      <td><strong>${r.role_family}</strong></td>
      <td><span class="badge badge-teal">${r.seniority_level}</span></td>
      <td>${fmtNum(r.postings)}</td>
      <td>${fmtUSD(r.avg_min_salary)}</td>
      <td><strong>${fmtUSD(r.avg_mid_salary)}</strong></td>
      <td>${fmtUSD(r.avg_max_salary)}</td>
    </tr>
  `).join("");

  document.querySelector("#cities-table tbody").innerHTML = d.cities.map((c) => `
    <tr>
      <td><strong>${c.city}</strong>, ${c.country}</td>
      <td>${c.region}</td>
      <td>${fmtNum(c.postings)}</td>
      <td>${fmtUSD(c.avg_salary_usd)}</td>
      <td>${c.cost_index}x</td>
      <td><strong>${fmtUSD(c.col_adjusted_salary_usd)}</strong></td>
    </tr>
  `).join("");

  document.getElementById("industry-grid").innerHTML = d.industries.map((ind) => `
    <div class="industry-card">
      <div class="bar-head"><strong>${ind.industry}</strong><span class="badge badge-blue">${ind.remote_pct}% remote</span></div>
      <div style="font-size:19px;font-weight:800;margin:4px 0;">${fmtUSD(ind.avg_salary_usd)}</div>
      <div class="muted">${fmtNum(ind.postings)} open roles</div>
    </div>
  `).join("");
}

async function runSalaryEstimate() {
  const payload = {
    role_family: document.getElementById("est-role").value,
    seniority_level: document.getElementById("est-seniority").value,
    work_mode: document.getElementById("est-mode").value,
    region: document.getElementById("est-region").value,
    skills: Array.from(selectedEstimatorSkills),
  };
  const res = await fetchJSON("/api/salary-estimate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  document.getElementById("est-model-meta").textContent = `NumPy OLS Model R²: ${res.model_r2}`;
  document.getElementById("est-salary-val").textContent = fmtUSD(res.estimated_salary_usd);
  document.getElementById("est-band-val").textContent = `Expected Band: ${fmtUSD(res.band_low_usd)} – ${fmtUSD(res.band_high_usd)}`;

  const maxC = Math.max(...res.skill_contributions.map((x) => Math.abs(x.impact_usd)), 1);
  document.getElementById("est-contrib-list").innerHTML = res.skill_contributions.length
    ? res.skill_contributions.map((s) => `
      <div>
        <div class="bar-head"><span>${s.skill}</span><strong>${s.impact_usd >= 0 ? "+" : ""}${fmtUSD(s.impact_usd)}</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${(Math.abs(s.impact_usd) * 100) / maxC}%;background:${s.impact_usd >= 0 ? "#0f766e" : "#d97706"}"></div></div>
      </div>
    `).join("")
    : '<p class="muted">Select skills on the left to inspect contribution.</p>';

  const maxU = Math.max(...res.recommended_skills.map((x) => x.potential_uplift_usd), 1);
  document.getElementById("est-uplift-list").innerHTML = res.recommended_skills.length
    ? res.recommended_skills.map((s) => `
      <div>
        <div class="bar-head"><span>Add <strong>${s.skill}</strong></span><strong style="color:#059669;">+${fmtUSD(s.potential_uplift_usd)}</strong></div>
        <div class="bar-track"><div class="bar-fill" style="width:${(s.potential_uplift_usd * 100) / maxU}%;background:#2563eb;"></div></div>
      </div>
    `).join("")
    : '<p class="muted">All high-uplift skills selected!</p>';
}

["est-role", "est-seniority", "est-mode", "est-region"].forEach((id) => {
  document.getElementById(id).addEventListener("change", runSalaryEstimate);
});
document.getElementById("run-estimate-btn").addEventListener("click", runSalaryEstimate);

// --- Self-Service CSV Studio ---
function renderCsvProfile(p) {
  document.getElementById("csv-error").classList.add("hidden");
  document.getElementById("csv-results-area").classList.remove("hidden");
  document.getElementById("download-cleaned-csv-btn").classList.remove("hidden");

  document.getElementById("csv-kpis").innerHTML = `
    <div class="kpi-card"><div class="k-title">Dataset</div><div class="k-value" style="font-size:15px;">${p.dataset_name}</div><div class="k-sub">${p.columns_count} columns</div></div>
    <div class="kpi-card"><div class="k-title">Clean Rows</div><div class="k-value">${fmtNum(p.clean_rows)}</div><div class="k-sub">Raw: ${fmtNum(p.raw_rows)}</div></div>
    <div class="kpi-card"><div class="k-title">Dups Removed</div><div class="k-value">${fmtNum(p.duplicates_removed)}</div><div class="k-sub">Python deduped</div></div>
    <div class="kpi-card"><div class="k-title">Trimmed Cells</div><div class="k-value">${fmtNum(p.whitespace_trimmed)}</div><div class="k-sub">Whitespace fixed</div></div>
    <div class="kpi-card"><div class="k-title">Missing Values</div><div class="k-value">${fmtNum(p.total_nulls)}</div><div class="k-sub">Across all cols</div></div>
    <div class="kpi-card"><div class="k-title">Numeric Cols</div><div class="k-value">${p.numeric_columns.length}</div><div class="k-sub">Cat: ${p.categorical_columns.length}</div></div>
  `;

  document.querySelector("#csv-profile-table tbody").innerHTML = p.column_profiles.map((c) => {
    const summary = c.kind === "Numeric"
      ? `Mean: ${c.mean} | Range: ${c.min} – ${c.max}`
      : `Top: ${c.top_value}`;
    return `
      <tr>
        <td><code>${c.column}</code></td>
        <td><span class="badge ${c.kind === "Numeric" ? "badge-blue" : "badge-teal"}">${c.kind}</span></td>
        <td>${c.nulls} (${c.null_pct}%)</td>
        <td>${fmtNum(c.unique)}</td>
        <td>${summary}</td>
      </tr>
    `;
  }).join("");

  lastCsvState = { sampleKey: p.sample_key || null, cleanedCsv: p.cleaned_csv || null };
  document.getElementById("csv-dax-out").textContent = p.generated_dax;
  document.getElementById("csv-sql-editor").value = p.suggested_sql;
  runCsvSql();
}

document.getElementById("download-cleaned-csv-btn").addEventListener("click", (e) => {
  if (lastCsvState.cleanedCsv) {
    e.preventDefault();
    const blob = new Blob([lastCsvState.cleanedCsv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "cleaned_powerbi_ready.csv";
    a.click();
    URL.revokeObjectURL(url);
  }
});

async function analyzeSampleCsv(sampleKey) {
  try {
    const p = await fetchJSON("/api/csv/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sample: sampleKey }),
    });
    renderCsvProfile(p);
  } catch (e) {
    const err = document.getElementById("csv-error");
    err.textContent = e.message;
    err.classList.remove("hidden");
  }
}

document.getElementById("load-sample-jobs-btn").addEventListener("click", () => analyzeSampleCsv("job_postings"));
document.getElementById("load-sample-loc-btn").addEventListener("click", () => analyzeSampleCsv("locations"));

document.getElementById("analyze-csv-btn").addEventListener("click", async () => {
  const input = document.getElementById("csv-file-input");
  const err = document.getElementById("csv-error");
  err.classList.add("hidden");
  if (!input.files.length) {
    err.textContent = "Choose a .csv file or click one of the Sample buttons above.";
    err.classList.remove("hidden");
    return;
  }
  const fd = new FormData();
  fd.append("file", input.files[0]);
  try {
    const p = await fetchJSON("/api/csv/analyze", { method: "POST", body: fd });
    renderCsvProfile(p);
  } catch (e) {
    err.textContent = e.message;
    err.classList.remove("hidden");
  }
});

async function runCsvSql() {
  const err = document.getElementById("csv-sql-error");
  err.classList.add("hidden");
  try {
    const res = await fetchJSON("/api/csv/sql", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        sql: document.getElementById("csv-sql-editor").value,
        sample_key: lastCsvState.sampleKey,
        csv_text: lastCsvState.cleanedCsv,
      }),
    });
    document.querySelector("#csv-sql-results thead").innerHTML = `<tr>${res.columns.map((c) => `<th>${c}</th>`).join("")}</tr>`;
    document.querySelector("#csv-sql-results tbody").innerHTML = res.rows.map((r) => `<tr>${r.map((v) => `<td>${v ?? "NULL"}</td>`).join("")}</tr>`).join("");
  } catch (e) {
    err.textContent = e.message;
    err.classList.remove("hidden");
  }
}
document.getElementById("run-csv-sql-btn").addEventListener("click", runCsvSql);

// --- SQL Market Explorer ---
async function initSqlExplorer() {
  const data = await fetchJSON("/api/sql/presets");
  const list = document.getElementById("sql-presets-list");
  const editor = document.getElementById("sql-editor");
  list.innerHTML = "";
  data.presets.forEach((p, idx) => {
    const btn = document.createElement("button");
    btn.className = `preset-btn ${idx === 0 ? "active" : ""}`;
    btn.textContent = `${p.id}: ${p.title}`;
    btn.onclick = () => {
      document.querySelectorAll(".preset-btn").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      editor.value = p.sql;
      runMarketSql();
    };
    list.appendChild(btn);
  });
  if (data.presets.length) {
    editor.value = data.presets[0].sql;
    runMarketSql();
  }
  document.getElementById("sql-schema-list").innerHTML = data.schema_objects.map((o) => `
    <div class="schema-item" onclick="previewObject('${o.name}')">
      <span><code>${o.name}</code></span><span class="muted">${o.type}</span>
    </div>
  `).join("");

  document.getElementById("run-sql-btn").addEventListener("click", runMarketSql);
  editor.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      runMarketSql();
    }
  });
  document.getElementById("export-sql-csv-btn").addEventListener("click", () => {
    if (!lastSqlResult.columns.length) return;
    const esc = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`;
    const csv = [lastSqlResult.columns.map(esc).join(","), ...lastSqlResult.rows.map((r) => r.map(esc).join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "analystpulse_sql_export.csv";
    a.click();
    URL.revokeObjectURL(url);
  });
}

window.previewObject = (name) => {
  document.getElementById("sql-editor").value = `SELECT * FROM ${name} LIMIT 25;`;
  runMarketSql();
};

async function runMarketSql() {
  const err = document.getElementById("sql-error-box");
  err.classList.add("hidden");
  try {
    const res = await fetchJSON("/api/sql/execute", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sql: document.getElementById("sql-editor").value }),
    });
    lastSqlResult = { columns: res.columns, rows: res.rows };
    document.getElementById("sql-result-stats").textContent = `(${res.row_count} rows • ${res.elapsed_ms} ms)`;
    document.querySelector("#sql-results-table thead").innerHTML = `<tr>${res.columns.map((c) => `<th>${c}</th>`).join("")}</tr>`;
    document.querySelector("#sql-results-table tbody").innerHTML = res.rows.map((r) => `<tr>${r.map((v) => `<td>${v ?? "NULL"}</td>`).join("")}</tr>`).join("");
  } catch (e) {
    err.textContent = e.message;
    err.classList.remove("hidden");
  }
}

async function loadPowerBi() {
  const d = await fetchJSON("/api/powerbi/assets");
  document.getElementById("pbi-schema-grid").innerHTML = d.star_schema.tables.map((t) => `
    <div class="schema-card">
      <h5>${t.name}</h5>
      <div class="muted">${t.role} • PK: <code>${t.primary_key}</code></div>
      <div class="muted mt-8">${t.columns.join(", ")}</div>
    </div>
  `).join("");
  document.querySelector("#pbi-rel-table tbody").innerHTML = d.star_schema.relationships.map((r) => `
    <tr><td><code>${r.from}</code></td><td><code>${r.to}</code></td><td>${r.cardinality}</td><td>${r.cross_filter}</td></tr>
  `).join("");
  document.getElementById("pbi-dax-code").textContent = d.dax_measures;
  document.getElementById("pbi-m-code").textContent = d.power_query_m;
}

window.copyText = async (id, btn) => {
  await navigator.clipboard.writeText(document.getElementById(id).textContent);
  const old = btn.textContent;
  btn.textContent = "Copied!";
  setTimeout(() => (btn.textContent = old), 1400);
};

async function bootstrap() {
  await initFilters();
  await Promise.all([loadMarketDashboard(), runSalaryEstimate(), initSqlExplorer(), loadPowerBi()]);
}

bootstrap();

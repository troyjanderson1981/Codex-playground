async function fetchSummary() {
  const res = await fetch('/summary');
  if (!res.ok) throw new Error('Failed loading summary');
  return await res.json();
}

async function fetchInsights() {
  const res = await fetch('/insights');
  if (!res.ok) throw new Error('Failed loading insights');
  return await res.json();
}

function drawBarChart(canvasId, labels, values, color) {
  const canvas = document.getElementById(canvasId);
  const ctx = canvas.getContext('2d');
  const W = canvas.width;
  const H = canvas.height;
  const pad = 36;

  ctx.clearRect(0, 0, W, H);
  ctx.fillStyle = '#0f172a';
  ctx.font = '12px sans-serif';

  if (!values.length) {
    ctx.fillText('No data yet', 12, 20);
    return;
  }

  const maxVal = Math.max(...values, 1);
  const chartW = W - pad * 2;
  const chartH = H - pad * 2;
  const barW = Math.max(14, chartW / values.length - 10);

  values.forEach((v, i) => {
    const x = pad + i * (chartW / values.length) + 4;
    const h = (v / maxVal) * (chartH - 18);
    const y = H - pad - h;

    ctx.fillStyle = color;
    ctx.fillRect(x, y, barW, h);

    ctx.fillStyle = '#111827';
    ctx.fillText(labels[i], x, H - 12);
    ctx.fillText(`$${v.toFixed(0)}`, x, y - 4);
  });
}

function renderList(listId, items) {
  const el = document.getElementById(listId);
  if (!items || items.length === 0) {
    el.innerHTML = '<li>None yet</li>';
    return;
  }
  el.innerHTML = items.map((item) => `<li>${item}</li>`).join('');
}

function renderInsights(insights) {
  renderList('recurringList', (insights.recurring_charges || []).map(
    (r) => `${r.merchant}: $${r.typical_amount} across ${r.months.length} months (${r.label})`
  ));

  renderList('spikesList', (insights.spend_spikes || []).map(
    (s) => `${s.category} ${s.month}: $${s.amount} (mean $${s.trailing_mean}, std $${s.trailing_std})`
  ));

  renderList('topMerchantsList', (insights.top_merchants || []).map(
    (m) => `${m.merchant}: $${m.spend}`
  ));

  renderList('cashflowList', (insights.cashflow || []).map(
    (c) => `${c.month} → income $${c.income}, expenses $${c.expenses}, net $${c.net}`
  ));
}

function renderFileResults(results) {
  const box = document.getElementById('fileResults');
  if (!results || !results.length) {
    box.innerHTML = '';
    return;
  }

  const rows = results.map((r) => `
    <tr>
      <td>${r.file}</td>
      <td>${r.importer || 'No match'}</td>
      <td>${r.would_import || 0}</td>
      <td>${r.inserted || 0}</td>
      <td>${r.skipped || 0}</td>
      <td>${r.error || ''}</td>
    </tr>
  `).join('');

  box.innerHTML = `
    <table>
      <thead>
        <tr><th>File</th><th>Importer</th><th>Would Import</th><th>Inserted</th><th>Skipped</th><th>Error</th></tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function refresh() {
  const summary = await fetchSummary();
  const insights = await fetchInsights();

  drawBarChart(
    'monthlyChart',
    summary.monthly.map(r => r.month),
    summary.monthly.map(r => Number(r.spend || 0)),
    '#2563eb'
  );

  drawBarChart(
    'categoryChart',
    summary.categories.slice(0, 10).map(r => r.category),
    summary.categories.slice(0, 10).map(r => Number(r.spend || 0)),
    '#16a34a'
  );

  renderInsights(insights);
}

document.getElementById('ingestBtn').addEventListener('click', async () => {
  const folderPath = document.getElementById('folderPath').value.trim();
  const dryRun = document.getElementById('dryRun').checked;
  const status = document.getElementById('status');
  if (!folderPath) {
    status.textContent = 'Enter a folder path first.';
    return;
  }

  status.textContent = dryRun ? 'Dry run in progress...' : 'Ingesting...';
  try {
    const res = await fetch('/ingest', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_path: folderPath, dry_run: dryRun })
    });
    const body = await res.json();
    if (!res.ok) throw new Error(body.detail || 'Ingest failed');

    status.textContent = dryRun
      ? `Dry run done. Files: ${body.files_processed}/${body.files_found}, would import: ${body.would_import}, skipped: ${body.skipped}`
      : `Done. Files: ${body.files_processed}/${body.files_found}, inserted: ${body.inserted}, skipped: ${body.skipped}`;
    renderFileResults(body.files || []);

    if (!dryRun) {
      await refresh();
    }
  } catch (e) {
    status.textContent = `Error: ${e.message}`;
  }
});

document.getElementById('deleteDataBtn').addEventListener('click', async () => {
  const status = document.getElementById('status');
  const confirmed = window.confirm('Delete all transaction data from local database?');
  if (!confirmed) return;

  status.textContent = 'Deleting data...';
  try {
    const res = await fetch('/data', { method: 'DELETE' });
    const body = await res.json();
    if (!res.ok) throw new Error(body.detail || 'Delete failed');
    status.textContent = `Deleted ${body.rows_deleted} rows.`;
    renderFileResults([]);
    await refresh();
  } catch (e) {
    status.textContent = `Error: ${e.message}`;
  }
});

refresh().catch(() => {});

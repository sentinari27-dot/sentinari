<script>
/**
 * Planetary Threat Matrix report controls.
 * Collects live state from the workspace, requests the full Planetary Threat
 * Report (JSON + HTML) from /api/planetary-threat/report, opens it in a new
 * tab, and lets the report tab download the visual PDF from
 * /api/planetary-threat/report.pdf.
 */
function collectPlanetaryMatrixPayload() {
  // 1. Read the scenario input (workspace id first, then legacy placeholders)
  const promptInput = document.querySelector(
    '#gemmaConsoleInput, #showroomNotes, textarea[placeholder*="threat scenario"], input[placeholder*="threat scenario"], textarea[placeholder*="COVID"], input[placeholder*="COVID"]'
  );
  const scenarioPrompt = promptInput ? promptInput.value.trim() : '';

  const scenarioTitle = scenarioPrompt
    ? `Planetary Threat & Early-Warning Synthesis: ${scenarioPrompt.slice(0, 75)}${scenarioPrompt.length > 75 ? '...' : ''}`
    : 'Sovereign Multi-Crisis Early-Warning & TDA Assessment';

  // 2. Read Dynamic Gaussian sliders (Severity Scalar S & Dispersion Sigma)
  const severityEl = document.querySelector('#severityScalarInput, input[name="severity_scalar"]');
  const sigmaEl = document.querySelector('#dispersionSigmaInput, input[name="dispersion_sigma"]');
  const severityScalar = severityEl ? parseFloat(severityEl.value) : 0.65;
  const dispersionSigma = sigmaEl ? parseFloat(sigmaEl.value) : 1.25;

  // 3. Read Pillar Scores (P1 - P6) from UI badges/bars or fallback to active defaults
  const pillarScores = {
    P1: parseFloat(document.querySelector('[data-pillar="P1"]')?.dataset.score || 89.0),
    P2: parseFloat(document.querySelector('[data-pillar="P2"]')?.dataset.score || 74.0),
    P3: parseFloat(document.querySelector('[data-pillar="P3"]')?.dataset.score || 68.0),
    P4: parseFloat(document.querySelector('[data-pillar="P4"]')?.dataset.score || 62.0),
    P5: parseFloat(document.querySelector('[data-pillar="P5"]')?.dataset.score || 85.0),
    P6: parseFloat(document.querySelector('[data-pillar="P6"]')?.dataset.score || 54.0),
  };

  // 4. Read ISO-3166 Country Rupture Matrix rows
  const countryRuptures = {};
  document.querySelectorAll('[data-iso-row]').forEach((row) => {
    const iso = row.getAttribute('data-iso-row');
    if (!iso) return;
    countryRuptures[iso] = {
      theater: row.getAttribute('data-theater') || iso,
      rupture_score: parseFloat(row.getAttribute('data-rupture') || 0),
      delta: row.getAttribute('data-delta') || '0.0%',
      status: row.getAttribute('data-status') || 'Monitored',
    };
  });

  // Fallback if data-iso-row attributes aren't attached yet
  if (Object.keys(countryRuptures).length === 0) {
    Object.assign(countryRuptures, {
      UKR: { theater: 'Ukraine / Eastern Front', rupture_score: 89, delta: '+14.8%', status: 'Critical / Structural Rupture' },
      ISR: { theater: 'Levant / Middle East Corridor', rupture_score: 85, delta: '+11.7%', status: 'Severe / Escalating Flashpoint' },
      SUD: { theater: 'Sudan / Sahel Rift', rupture_score: 81, delta: '+4.2%', status: 'Severe / High Volatility' },
      TWN: { theater: 'Taiwan Strait / INDOPACOM', rupture_score: 78, delta: '+4.5%', status: 'High Risk / Strategic Strain' },
      ZAF: { theater: 'Southern Africa Critical Minerals', rupture_score: 48, delta: '+2.1%', status: 'Guarded / Asset Vulnerability' },
    });
  }

  return {
    scenario_title: scenarioTitle,
    scenario_prompt: scenarioPrompt || 'Cross-pillar systemic risk and national DRM readiness evaluation.',
    pillar_scores: pillarScores,
    country_ruptures: countryRuptures,
    severity_scalar: Number.isFinite(severityScalar) ? severityScalar : 0.65,
    dispersion_sigma: Number.isFinite(dispersionSigma) && dispersionSigma > 0 ? dispersionSigma : 1.25,
  };
}

let _lastThreatPayload = null;

function buildThreatActionBar(report, payload) {
  const eti = report && report.math_metrics ? report.math_metrics.eti_pct : '';
  const payloadJson = JSON.stringify(payload).replace(/</g, '\\u003c');
  return `
    <div class="no-print" style="position:sticky;top:0;z-index:9999;background:#0f172a;border-bottom:1px solid #334155;padding:12px 24px;display:flex;justify-content:space-between;align-items:center;gap:12px;box-shadow:0 4px 12px rgba(0,0,0,0.4);">
      <div style="font-weight:700;font-size:13px;color:#38bdf8;">
        SENTINARI SOVEREIGN BRIEFING READY &middot; ETI: ${eti}%
      </div>
      <div style="display:flex;gap:10px;">
        <button id="downloadThreatPdfBtn" onclick="triggerThreatPdfDownload()" style="background:#059669;color:#fff;border:none;padding:8px 16px;border-radius:8px;font-weight:700;font-size:12.5px;cursor:pointer;">
          &#11015; Download Full Visual PDF
        </button>
        <button onclick="window.print()" style="background:#334155;color:#f8fafc;border:1px solid #475569;padding:8px 14px;border-radius:8px;font-weight:600;font-size:12.5px;cursor:pointer;">
          &#128424; Print
        </button>
      </div>
    </div>
    <script>
      window.__threatPayload = ${payloadJson};
      window.triggerThreatPdfDownload = async function () {
        const btn = document.getElementById('downloadThreatPdfBtn');
        if (btn) { btn.disabled = true; btn.textContent = 'Rendering PDF...'; }
        try {
          const resp = await fetch('/api/planetary-threat/report.pdf', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(window.__threatPayload),
          });
          if (!resp.ok) {
            let detail = 'HTTP ' + resp.status;
            try { const j = await resp.json(); detail = j.detail || detail; } catch (e) {}
            throw new Error(detail);
          }
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = 'sentinari_planetary_threat_' + Date.now() + '.pdf';
          document.body.appendChild(a);
          a.click();
          document.body.removeChild(a);
          setTimeout(() => URL.revokeObjectURL(url), 3000);
        } catch (err) {
          alert('PDF Download Error: ' + err.message);
        } finally {
          if (btn) { btn.disabled = false; btn.innerHTML = '&#11015; Download Full Visual PDF'; }
        }
      };
    <\/script>
  `;
}

async function mobilizeGemmaIntervention(btnEl) {
  const payload = collectPlanetaryMatrixPayload();
  _lastThreatPayload = payload;

  const originalText = btnEl ? btnEl.innerHTML : 'Mobilize Gemma Strategic Intervention';
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.innerHTML = '⏳ Running TDA Filtration &amp; Gemma Synthesis...';
  }

  try {
    const resp = await fetch('/api/planetary-threat/report', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    let data = null;
    try { data = await resp.json(); } catch (e) { data = null; }
    if (!resp.ok || !data || !data.ok) {
      throw new Error((data && data.detail) || ('Failed to generate Planetary Threat Report (HTTP ' + resp.status + ').'));
    }

    const actionBar = buildThreatActionBar(data.report, payload);
    const fullHtml = data.html.replace('<body>', '<body>' + actionBar);

    const previewWin = window.open('', '_blank');
    if (previewWin) {
      previewWin.document.open();
      previewWin.document.write(fullHtml);
      previewWin.document.close();
    } else {
      alert('Pop-up blocked: please allow pop-ups for Sentinari to preview the report.');
    }
  } catch (err) {
    alert('Gemma Intervention Error: ' + (err.message || err));
  } finally {
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.innerHTML = originalText;
    }
  }
}

async function downloadThreatReportPdf(customPayload) {
  const payload = customPayload || _lastThreatPayload || collectPlanetaryMatrixPayload();
  const pdfBtn = document.getElementById('downloadThreatPdfBtn');
  if (pdfBtn) {
    pdfBtn.disabled = true;
    pdfBtn.textContent = '⏳ Rendering Chromium PDF...';
  }

  try {
    const resp = await fetch('/api/planetary-threat/report.pdf', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!resp.ok) {
      let detail = 'PDF generation endpoint returned HTTP ' + resp.status;
      try { const j = await resp.json(); detail = j.detail || detail; } catch (e) {}
      throw new Error(detail);
    }

    const blob = await resp.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `sentinari_planetary_threat_${Date.now()}.pdf`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 3000);
  } catch (err) {
    alert('PDF Download Error: ' + (err.message || err));
  } finally {
    if (pdfBtn) {
      pdfBtn.disabled = false;
      pdfBtn.innerHTML = '&#11015; Download Full Visual PDF';
    }
  }
}
</script>

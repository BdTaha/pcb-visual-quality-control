const form = document.querySelector('#inspection-form');
const input = document.querySelector('#image');
const preview = document.querySelector('#preview');
const result = document.querySelector('#result');
const button = document.querySelector('#submit');
const category = document.querySelector('#category');
let previewUrl;
let renderedInspectionId = null;
let partClassifierReady = false;
const decisionNames = {accept: 'Accepted', reject: 'Rejected', needs_review: 'Needs further review'};
const defectNames = {unspecified: 'Not classified', scratch: 'Scratch', bent: 'Bent part', extra_component: 'Extra component', burnt: 'Burn mark', melt: 'Melting', crack: 'Crack', missing_component: 'Missing component', misplacement: 'Misplacement', contamination: 'Contamination', other: 'Other'};
const severityNames = {unspecified: 'Not assigned', minor: 'Minor', major: 'Major', critical: 'Critical'};
const uploadBatch = document.querySelector('#upload-batch');
category.addEventListener('change', () => result.replaceChildren());
fetch('/api/health').then(response => {
  if (!response.ok) throw new Error('Health check failed');
  return response.json();
}).then(data => {
  partClassifierReady = Boolean(data.part_classifier && data.part_classifier !== 'none');
  document.querySelector('#model-status').textContent = data.available_categories.length
    ? `Active detector: ${data.active_detector || 'exp01'}. Damage classifier: ${data.damage_classifier || 'none'}. Localization: ${data.localization_detector || 'none'}. Board classifier: ${data.board_classifier || 'none'}. Component classifier: ${data.part_classifier || 'none'}. Category references: ${data.available_categories.map(name => name.toUpperCase()).join(', ')}.`
    : 'No baseline loaded. Image validation remains available; no prediction will be made.';
}).catch(() => {
  document.querySelector('#model-status').textContent = 'Model availability could not be checked. Retry when the service is available.';
});
input.addEventListener('change', () => {
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  const file = input.files[0];
  document.querySelector('#filename').textContent = file ? file.name : 'No image selected';
  preview.hidden = true;
  preview.removeAttribute('src');
  result.replaceChildren();
  if (file && ['image/jpeg', 'image/png'].includes(file.type) && file.size <= 5 * 1024 * 1024) {
    previewUrl = URL.createObjectURL(file);
    preview.src = previewUrl;
    preview.hidden = false;
  }
});
form.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = input.files[0];
  if (!file || !category.value) return;
  result.replaceChildren();
  if (file.size > 5 * 1024 * 1024) {
    showError('Choose an image no larger than 5 MiB.');
    return;
  }
  button.disabled = true;
  input.disabled = true;
  category.disabled = true;
  button.textContent = 'Inspecting…';
  try {
    const body = new FormData();
    body.append('file', file);
    body.append('category', category.value);
    if (uploadBatch.value) body.append('batch_id', uploadBatch.value);
    const response = await fetch('/api/inspect', {method: 'POST', body, signal: AbortSignal.timeout(30000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Choose a valid PCB category and image.');
    renderInspection(data);
    await loadHistory(0);
    await loadQuality();
  } catch (error) {
    showError(error instanceof TypeError ? 'Cannot reach the service. Check that the application is running and try again.' : error.message);
  } finally {
    button.disabled = false; input.disabled = false; category.disabled = false;
    button.textContent = 'Inspect board';
  }
});
function showError(message) {
  const text = document.createElement('p'); text.className = 'error'; text.textContent = message;
  result.replaceChildren(text);
}

function modelSummary(data) {
  const assessment = data.assessment;
  if (!assessment) {
    if (data.anomaly_detected === null) return 'No prediction';
    return data.anomaly_detected ? 'Above normal threshold' : 'Within normal threshold';
  }
  if (!assessment.damage_detected) return 'No damage detected';
  return 'Damage suspected · ' + (defectNames[assessment.suggested_type] || 'Type uncertain');
}

function renderInspection(data) {
    renderedInspectionId = data.inspection_id;
    const damaged = Boolean(data.anomaly_detected || data.assessment?.damage_detected);
    const zones = damaged ? (data.localization?.regions || []) : [];
    const defect = data.assessment?.suggested_type;
    const tag = document.createElement('p');
    tag.className = 'tag';
    tag.textContent = data.human_decision ? `Human decision: ${decisionNames[data.human_decision]}` : 'Awaiting human review';

    // 1. Verdict in one line.
    const outcome = document.createElement('p');
    outcome.className = 'outcome ' + (data.anomaly_detected === null && !data.assessment ? '' : damaged ? 'suspect' : 'clear');
    if (data.anomaly_detected === null && !data.assessment) outcome.textContent = 'No prediction available for this image.';
    else if (!damaged) outcome.textContent = 'No damage found.';
    else outcome.textContent = `Damage found · ${zones.length ? `${zones.length} zone${zones.length > 1 ? 's' : ''}` : 'zone could not be localized'}` +
      (defect ? ` · likely ${defectNames[defect] || defect}` : '');
    const board = document.createElement('p');
    board.textContent = `Board: ${data.category.toUpperCase()}` + (data.category_classification
      ? ` (recognized by our board model, ${(data.category_classification.confidence * 100).toFixed(1)}%)`
      : data.category_source === 'automatic' ? ' (estimated)' : ' (selected manually)');
    result.replaceChildren(tag, outcome, board);

    // 2. Photo with the damaged zones outlined and numbered.
    if (zones.length) {
      const visual = document.createElement('div'); visual.className = 'zone-visual';
      const photo = document.createElement('img');
      if (previewUrl && !preview.hidden) { photo.src = previewUrl; photo.alt = 'Uploaded PCB with damaged zones outlined'; }
      else { photo.src = data.localization.heatmap_data_url; photo.alt = 'Anomaly heatmap (original photo not retained) with damaged zones outlined'; }
      visual.append(photo);
      const list = document.createElement('ol'); list.className = 'zone-list';
      zones.forEach((zone, index) => {
        const box = document.createElement('div'); box.className = 'zone-box';
        Object.assign(box.style, {left: `${zone.x * 100}%`, top: `${zone.y * 100}%`, width: `${zone.width * 100}%`, height: `${zone.height * 100}%`});
        box.dataset.zone = String(index + 1); visual.append(box);
        const item = document.createElement('li');
        const name = zone.component === 'background' ? 'bare board or background' : (partNames[zone.component] || zone.component);
        const confidence = `${((zone.component_confidence || 0) * 100).toFixed(0)}%`;
        const part = !zone.component ? 'component classifier unavailable'
          : zone.component_confidence >= .5 ? `on ${name} (${confidence})` : `component uncertain (best guess: ${name}, ${confidence})`;
        item.textContent = `Zone ${index + 1}: ${part}` + (defect ? ` · suggested defect: ${defectNames[defect] || defect}` : '');
        list.append(item);
      });
      const heading = document.createElement('h3'); heading.textContent = 'Damaged zones';
      result.append(heading, visual, list);
    } else if (damaged) {
      const note = document.createElement('p'); note.className = 'muted';
      note.textContent = 'The board looks damaged but no zone crossed the localization threshold. Inspect the whole board.';
      result.append(note);
    }

    // 3. Everything else stays available but folded away.
    const more = document.createElement('details'); more.className = 'more-details';
    const summary = document.createElement('summary'); summary.textContent = 'Technical details';
    const message = document.createElement('p'); message.textContent = `Model note: ${data.message}`;
    if (data.assessment && data.assessment.damage_detected !== data.anomaly_detected) {
      message.textContent += ' The RGB threshold and damage network disagree. Inspect the board closely.';
    }
    const details = document.createElement('dl');
    const fields = [
      ['Recorded', new Date(data.created_at).toLocaleString()],
      ['Model', data.model_version || 'Unavailable'],
      ['Damage network', data.assessment ? `${data.assessment.version} · score ${data.assessment.damage_score.toFixed(3)}` : 'Unavailable for this inspection'],
      ['RGB / anomaly alert', data.anomaly_detected === null ? 'Unavailable' : data.anomaly_detected ? 'Above threshold' : 'Within threshold'],
      ['Anomaly score / threshold', data.defect_score === null ? 'Unavailable' : `${data.defect_score.toPrecision(6)} / ${data.threshold.toPrecision(6)}`],
      ['Localization', data.localization ? `${(data.localization.flagged_area_fraction * 100).toFixed(2)}% of the map above pixel threshold` : 'Unavailable for this detector'],
      ['Human decision', decisionNames[data.human_decision] || 'Not recorded'],
      ['Reviewed', data.reviewed_at ? new Date(data.reviewed_at).toLocaleString() : 'Not yet reviewed'],
      ['Review comment', data.review_comment || 'No comment'],
      ['Operator defect type', defectNames[data.defect_type] || 'Not classified'],
      ['Operator severity', severityNames[data.severity] || 'Not assigned'],
      ['Simulated batch', batchNames.get(data.batch_id) || data.batch_id || 'Unassigned'],
      ['Image', `${data.width} × ${data.height} · ${data.format}`],
      ['Processing time', `${data.elapsed_ms} ms`],
      ['Inspection ID', data.inspection_id],
    ];
    for (const [label, value] of fields) {
      const term = document.createElement('dt'); term.textContent = label;
      const description = document.createElement('dd'); description.textContent = value;
      details.append(term, description);
    }
    more.append(summary, message, details);
    if (data.localization) {
      const map = document.createElement('img'); map.className = 'heatmap'; map.src = data.localization.heatmap_data_url;
      map.alt = 'Anomaly heatmap: warmer colors indicate larger deviations from normal patches';
      const note = document.createElement('p'); note.className = 'muted'; note.textContent = data.localization.notice;
      more.append(map, note);
    }
    result.append(more);
    if (previewUrl && !preview.hidden && partClassifierReady) {
      const manual = document.createElement('details'); manual.className = 'more-details';
      const title = document.createElement('summary'); title.textContent = 'Identify another component by clicking';
      manual.append(title, createPartInspector());
      result.append(manual);
    }
    result.append(createReviewForm(data), createDecisionHistory(data.inspection_id));
}

function createReviewForm(inspection) {
  const reviewForm = document.createElement('form'); reviewForm.className = 'review-form';
  const title = document.createElement('h3'); title.textContent = 'Record your decision';
  const note = document.createElement('p'); note.className = 'muted';
  note.textContent = 'Confirm the board category and your inspection before saving. This is your decision, separate from the model score.';
  const label = document.createElement('label'); label.className = 'category'; label.htmlFor = 'human-decision';
  label.textContent = 'Human decision';
  const select = document.createElement('select'); select.id = 'human-decision'; select.required = true;
  const empty = document.createElement('option'); empty.value = ''; empty.textContent = 'Choose a decision'; empty.disabled = true;
  select.append(empty);
  for (const [value, name] of Object.entries(decisionNames)) {
    const option = document.createElement('option'); option.value = value; option.textContent = name; select.append(option);
  }
  select.value = inspection.human_decision || '';
  label.append(select);
  const commentLabel = document.createElement('label'); commentLabel.className = 'category'; commentLabel.htmlFor = 'review-comment';
  commentLabel.textContent = 'Comment (optional, up to 1,000 characters)';
  const comment = document.createElement('textarea'); comment.id = 'review-comment'; comment.maxLength = 1000; comment.rows = 3;
  comment.value = inspection.review_comment || ''; commentLabel.append(comment);
  function operatorSelect(id, title, names, current) {
    const label = document.createElement('label'); label.className = 'category'; label.htmlFor = id; label.textContent = title;
    const select = document.createElement('select'); select.id = id;
    for (const [value, text] of Object.entries(names)) { const option = document.createElement('option'); option.value = value; option.textContent = text; select.append(option); }
    select.value = current || 'unspecified'; label.append(select); return {label, select};
  }
  const defect = operatorSelect('operator-defect', 'Defect type (operator assessment)', defectNames, inspection.defect_type);
  reviewForm.append(title, note, label, defect.label);
  const suggestion = inspection.assessment?.suggested_type;
  if (suggestion && defectNames[suggestion]) {
    const use = document.createElement('button');
    use.type = 'button';
    use.textContent = 'Use suggested type: ' + defectNames[suggestion];
    use.addEventListener('click', () => { defect.select.value = suggestion; });
    reviewForm.append(use);
  }
  const severity = operatorSelect('operator-severity', 'Severity (operator assessment)', severityNames, inspection.severity);
  const save = document.createElement('button'); save.type = 'submit'; save.textContent = 'Save human decision';
  const status = document.createElement('p'); status.setAttribute('role', 'status');
  reviewForm.append(severity.label, commentLabel, save, status);
  reviewForm.addEventListener('submit', async (event) => {
    event.preventDefault();
    if (!select.value) return;
    save.disabled = true; select.disabled = true; comment.disabled = true;
    status.classList.remove('error'); status.textContent = 'Saving decision…';
    try {
      const response = await fetch(`/api/inspections/${encodeURIComponent(inspection.inspection_id)}/reviews`, {
        method: 'POST', headers: {'Content-Type': 'application/json'}, signal: AbortSignal.timeout(15000),
        body: JSON.stringify({human_decision: select.value, review_comment: comment.value, expected_revision: inspection.review_revision, defect_type: defect.select.value, severity: severity.select.value}),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Decision could not be saved. Check your input.');
      if (renderedInspectionId === inspection.inspection_id && reviewForm.isConnected) {
        renderInspection(data);
        const saved = document.createElement('p'); saved.setAttribute('role', 'status'); saved.textContent = 'Human decision saved.';
        result.prepend(saved);
      }
      await loadHistory(historyOffset);
      await loadQuality();
    } catch (error) {
      status.classList.add('error');
      status.textContent = error instanceof TypeError ? 'Cannot reach the service. Reopen the inspection to check whether the decision was saved before retrying.' : error.message;
    } finally { save.disabled = false; select.disabled = false; comment.disabled = false; }
  });
  return reviewForm;
}

function createDecisionHistory(inspectionId) {
  const panel = document.createElement('details'); panel.className = 'decision-history';
  const summary = document.createElement('summary'); summary.textContent = 'Decision history';
  const status = document.createElement('p'); status.textContent = 'Loading decisions…';
  const list = document.createElement('ol');
  const more = document.createElement('button'); more.type = 'button'; more.textContent = 'Load older decisions'; more.hidden = true;
  let offset = 0;
  async function loadDecisions() {
    more.disabled = true;
    try {
      const response = await fetch(`/api/inspections/${encodeURIComponent(inspectionId)}/reviews?limit=20&offset=${offset}`, {signal: AbortSignal.timeout(15000)});
      const data = await response.json();
      if (!response.ok) throw new Error('Decision history could not be loaded.');
      for (const review of data.items) {
        const item = document.createElement('li');
        item.textContent = `Revision ${review.revision} · ${new Date(review.reviewed_at).toLocaleString()} · ${decisionNames[review.human_decision]} · ${defectNames[review.defect_type] || 'Not classified'} · ${severityNames[review.severity] || 'Not assigned'}${review.review_comment ? ` — ${review.review_comment}` : ''}`;
        list.append(item);
      }
      offset += data.items.length;
      status.textContent = data.total ? `${offset} of ${data.total} decisions. Newest first.` : 'No human decisions recorded.';
      more.hidden = offset >= data.total;
    } catch (error) { status.textContent = error.message; more.hidden = false; }
    finally { more.disabled = false; }
  }
  more.addEventListener('click', loadDecisions);
  panel.append(summary, status, list, more);
  loadDecisions();
  return panel;
}

const historyCategory = document.querySelector('#history-category');
const historyStatus = document.querySelector('#history-status');
const historyTable = document.querySelector('#history-table');
const historyBody = document.querySelector('#history-body');
const historyPrevious = document.querySelector('#history-previous');
const historyNext = document.querySelector('#history-next');
const historyRefresh = document.querySelector('#refresh-history');
const historyPageSize = 20;
let historyOffset = 0;
let historyRequest = 0;
historyCategory.addEventListener('change', () => loadHistory(0));
historyRefresh.addEventListener('click', () => loadHistory(historyOffset));
historyPrevious.addEventListener('click', () => loadHistory(Math.max(0, historyOffset - historyPageSize)));
historyNext.addEventListener('click', () => loadHistory(historyOffset + historyPageSize));

async function loadHistory(offset) {
  const request = ++historyRequest;
  historyPrevious.disabled = true;
  historyNext.disabled = true;
  historyRefresh.disabled = true;
  historyStatus.textContent = 'Loading saved inspections…';
  historyStatus.classList.remove('error');
  historyTable.hidden = true;
  try {
    const parameters = new URLSearchParams({limit: String(historyPageSize), offset: String(offset)});
    if (historyCategory.value) parameters.set('category', historyCategory.value);
    const response = await fetch(`/api/inspections?${parameters}`, {signal: AbortSignal.timeout(15000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Could not load inspection history.');
    if (request !== historyRequest) return;
    historyOffset = offset;
    historyBody.replaceChildren();
    for (const inspection of data.items) {
      const row = document.createElement('tr');
      const values = [
        new Date(inspection.created_at).toLocaleString(),
        `${inspection.category.toUpperCase()} · ${inspection.category_source === 'automatic' ? 'auto' : 'manual'}`,
        inspection.defect_score === null ? 'No prediction' : `${inspection.defect_score.toPrecision(6)} / ${inspection.threshold.toPrecision(6)}`,
        modelSummary(inspection),
        decisionNames[inspection.human_decision] || 'Awaiting review',
        inspection.model_version || 'Unavailable',
      ];
      for (const value of values) {
        const cell = document.createElement('td'); cell.textContent = value; row.append(cell);
      }
      const cell = document.createElement('td');
      const open = document.createElement('button'); open.type = 'button'; open.textContent = 'View';
      open.setAttribute('aria-label', `View ${inspection.category.toUpperCase()} inspection ${inspection.inspection_id}`);
      open.addEventListener('click', async () => {
        open.disabled = true;
        try {
          const response = await fetch(`/api/inspections/${encodeURIComponent(inspection.inspection_id)}`, {signal: AbortSignal.timeout(15000)});
          const detail = await response.json();
          if (!response.ok) throw new Error('Could not load this saved inspection.');
          if (previewUrl) URL.revokeObjectURL(previewUrl);
          preview.hidden = true;
          preview.removeAttribute('src');
          input.value = '';
          document.querySelector('#filename').textContent = 'Saved inspection — image not retained';
          renderInspection(detail);
          result.scrollIntoView({behavior: 'smooth', block: 'start'});
        } catch (error) {
          showError(error instanceof TypeError ? 'Cannot reach the service. Try again.' : error.message);
        } finally { open.disabled = false; }
      });
      cell.append(open); row.append(cell); historyBody.append(row);
    }
    historyTable.hidden = data.items.length === 0;
    historyStatus.textContent = data.total === 0
      ? (historyCategory.value ? 'No saved inspections for this category.' : 'No saved inspections yet. Submit a board to create the first record.')
      : `${offset + 1}–${offset + data.items.length} of ${data.total} saved inspections. Times shown in your local timezone.`;
    historyPrevious.disabled = offset === 0;
    historyNext.disabled = offset + data.items.length >= data.total;
  } catch (error) {
    if (request !== historyRequest) return;
    historyStatus.classList.add('error');
    historyStatus.textContent = error instanceof TypeError ? 'Cannot reach inspection history. Use Refresh to retry.' : error.message;
  } finally {
    if (request === historyRequest) historyRefresh.disabled = false;
  }
}

loadHistory(0);
const batchNames = new Map();
const qualityBatch = document.querySelector('#quality-batch');
const qualityCategory = document.querySelector('#quality-category');
const qualityStatus = document.querySelector('#quality-status');
let qualityRequest = 0;
async function loadBatches() {
  const response = await fetch('/api/batches');
  const data = await response.json();
  if (!response.ok) throw new Error('Simulated batches could not be loaded.');
  for (const select of [uploadBatch, qualityBatch]) {
    const current = select.value;
    while (select.options.length > 1) select.remove(1);
    for (const batch of data.items) {
      batchNames.set(batch.batch_id, batch.name);
      const option = document.createElement('option'); option.value = batch.batch_id; option.textContent = `${batch.name} (simulated)`; select.append(option);
    }
    select.value = current;
  }
}
const batchForm = document.querySelector('#batch-form');
batchForm.addEventListener('submit', async event => {
  event.preventDefault();
  const status = document.querySelector('#batch-status');
  const button = batchForm.querySelector('button'); button.disabled = true;
  try {
    const response = await fetch('/api/batches', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({name:document.querySelector('#batch-name').value}), signal:AbortSignal.timeout(15000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Check the batch name.');
    await loadBatches(); uploadBatch.value = data.batch_id; qualityBatch.value = data.batch_id;
    status.textContent = `Simulated batch created: ${data.name}. New uploads will use this batch.`;
    document.querySelector('#batch-name').value = ''; await loadQuality();
  } catch(error) { status.textContent = error.message; }
  finally {button.disabled = false;}
});
document.querySelector('#quality-form').addEventListener('submit', event => {event.preventDefault(); loadQuality();});
qualityBatch.addEventListener('change', loadQuality);
qualityCategory.addEventListener('change', loadQuality);
function rate(value) {return value === null ? '—' : `${(value * 100).toFixed(1)}%`;}
async function loadQuality() {
  const currentRequest = ++qualityRequest;
  qualityStatus.textContent = 'Loading statistics…';
  try {
    const parameters = new URLSearchParams({minimum:document.querySelector('#quality-minimum').value, limit:String(Number(document.querySelector('#quality-limit').value)/100), increase:String(Number(document.querySelector('#quality-increase').value)/100)});
    if (qualityBatch.value) parameters.set('batch_id',qualityBatch.value);
    if (qualityCategory.value) parameters.set('category',qualityCategory.value);
    const response = await fetch(`/api/quality?${parameters}`,{signal:AbortSignal.timeout(15000)});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Statistics could not be loaded. Check alert settings.');
    if (currentRequest !== qualityRequest) return;
    const summary = data.summary;
    const cards = document.querySelector('#quality-cards'); cards.replaceChildren();
    for (const [label,value] of [['Inspections',summary.total],['Accepted',summary.accepted],['Rejected',summary.rejected],['Awaiting a decision',summary.pending],['Further review',summary.needs_review],['Human rejection rate',rate(summary.rejection_rate)],['Anomaly alerts / scored',`${summary.model_alerts} / ${summary.scored}`],['Anomaly alert rate',rate(summary.model_alert_rate)]]) {
      const card = document.createElement('div');card.className='metric';const number=document.createElement('strong');number.textContent=String(value);const title=document.createElement('span');title.textContent=label;card.append(number,title);cards.append(card);
    }
    const categoryBody=document.querySelector('#quality-category-body');categoryBody.replaceChildren();
    for(const [category,group] of Object.entries(data.by_category)) {
      const row=document.createElement('tr');for(const value of [category.toUpperCase(),group.total,group.accepted,group.rejected,group.needs_review,group.pending,`${group.model_alerts} / ${group.scored}`]) {const cell=document.createElement('td');cell.textContent=String(value);row.append(cell);}categoryBody.append(row);
    }
    const batchBody=document.querySelector('#quality-batch-body');batchBody.replaceChildren();
    const alerts=document.querySelector('#quality-alerts');alerts.replaceChildren();
    let count=0;
    for(const batch of data.batches) {
      const row=document.createElement('tr');for(const value of [batch.name,batch.total,rate(batch.rejection_rate),rate(batch.model_alert_rate),batch.alerts.length]) {const cell=document.createElement('td');cell.textContent=String(value);row.append(cell);}batchBody.append(row);
      for(const alert of batch.alerts) {
        count++;const item=document.createElement('p');item.className='alert-item';
        const metric=alert.metric==='rejection_rate'?'Human rejection rate':'Anomaly alert rate';
        item.textContent=`${batch.name} (simulated) · ${alert.category.toUpperCase()} · ${metric}: ${rate(alert.current_rate)} ${alert.kind==='increase'?`increased from ${rate(alert.reference_rate)} in the previous simulated batch`:`exceeds the ${rate(alert.reference_rate)} alert limit`}. Sample: ${alert.sample_size}.`;
        alerts.append(item);
      }
    }
    if(!count) {const item=document.createElement('p');item.className='muted';item.textContent=`No threshold alert. At least ${data.alert_policy.minimum_per_category} relevant samples per category are required; this is not proof that quality is satisfactory.`;alerts.append(item);}
    qualityStatus.textContent='Human rejection rate = rejected / (accepted + rejected). Anomaly alert rate = flagged / scored inspections using the original anomaly threshold, independent of the damage classifier. Pending and further-review cases are excluded from final human decisions. Simulated sequence only.';
  } catch(error) {if(currentRequest===qualityRequest) qualityStatus.textContent=error.message;}
}
loadBatches().then(loadQuality).catch(error=>{qualityStatus.textContent=error.message;});


const partNames = {background: 'No component (bare board / background)', capacitor: 'Capacitor', crystal: 'Crystal oscillator', ic: 'Integrated circuit (IC)', led: 'SMD LED', mounting_hole: 'Mounting hole', pin_header: 'Pin header', potentiometer: 'Potentiometer', resistor: 'Resistor', through_hole_led: 'Through-hole LED / IR diode', ultrasonic_transducer: 'Ultrasonic transducer', usb_connector: 'USB connector'};

function cropBlob(image, x, y, side) {
  // Square crop in original-image pixels; areas outside the photo stay black, as in training.
  const canvas = document.createElement('canvas'); canvas.width = 128; canvas.height = 128;
  const context = canvas.getContext('2d'); context.fillStyle = '#000'; context.fillRect(0, 0, 128, 128);
  context.drawImage(image, x - side / 2, y - side / 2, side, side, 0, 0, 128, 128);
  return new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
}

async function classifyBlob(blob) {
  const body = new FormData(); body.append('file', blob, 'part.png');
  const response = await fetch('/api/parts/classify', {method: 'POST', body, signal: AbortSignal.timeout(15000)});
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Component could not be classified.');
  return data;
}

function topParts(data, count = 3) {
  return Object.entries(data.probabilities).sort((a, b) => b[1] - a[1]).slice(0, count)
    .map(([name, p]) => `${partNames[name] || name} ${(p * 100).toFixed(1)}%`).join(' · ');
}

function createPartInspector() {
  const section = document.createElement('section'); section.className = 'part-inspector';
  const note = document.createElement('p'); note.className = 'muted';
  note.textContent = 'Click a component on the photo. Our component CNN names it. It was trained on the four VisA board designs only, so treat answers on other boards as guesses.';
  const sizeLabel = document.createElement('label'); sizeLabel.className = 'category'; sizeLabel.htmlFor = 'part-size';
  sizeLabel.textContent = 'Selection size';
  const size = document.createElement('input'); size.type = 'range'; size.id = 'part-size'; size.min = '3'; size.max = '30'; size.value = '9';
  sizeLabel.append(size);
  const stage = document.createElement('div'); stage.className = 'part-stage';
  const photo = document.createElement('img'); photo.src = previewUrl; photo.alt = 'Uploaded PCB: click a component to identify it';
  const marker = document.createElement('div'); marker.className = 'part-marker'; marker.hidden = true;
  stage.append(photo, marker);
  const answer = document.createElement('p'); answer.className = 'outcome'; answer.setAttribute('role', 'status');
  answer.textContent = 'No component selected yet.';
  const correction = document.createElement('div'); correction.className = 'inline-controls'; correction.hidden = true;
  const correctLabel = document.createElement('label'); correctLabel.className = 'category'; correctLabel.htmlFor = 'part-correct';
  correctLabel.textContent = 'Correct component type';
  const correct = document.createElement('select'); correct.id = 'part-correct';
  for (const [value, text] of Object.entries(partNames)) { const o = document.createElement('option'); o.value = value; o.textContent = text; correct.append(o); }
  correctLabel.append(correct);
  const saveExample = document.createElement('button'); saveExample.type = 'button'; saveExample.textContent = 'Save as training example';
  const saveStatus = document.createElement('p'); saveStatus.setAttribute('role', 'status');
  correction.append(correctLabel, saveExample);
  let lastBlob = null;
  photo.addEventListener('click', async (event) => {
    const bounds = photo.getBoundingClientRect();
    const fx = (event.clientX - bounds.left) / bounds.width, fy = (event.clientY - bounds.top) / bounds.height;
    const side = Math.max(photo.naturalWidth, photo.naturalHeight) * Number(size.value) / 100;
    marker.style.left = `${fx * 100}%`; marker.style.top = `${fy * 100}%`;
    marker.style.width = `${side / photo.naturalWidth * 100}%`; marker.style.height = `${side / photo.naturalHeight * 100}%`;
    marker.hidden = false;
    answer.className = 'outcome'; answer.textContent = 'Classifying…'; saveStatus.textContent = '';
    try {
      lastBlob = await cropBlob(photo, fx * photo.naturalWidth, fy * photo.naturalHeight, side);
      const data = await classifyBlob(lastBlob);
      answer.textContent = `${partNames[data.label] || data.label} — ${(data.confidence * 100).toFixed(1)}% confidence. Alternatives: ${topParts(data)}`;
      answer.classList.add(data.confidence >= .6 ? 'clear' : 'suspect');
      correct.value = data.label; correction.hidden = false;
    } catch (error) { answer.textContent = error instanceof TypeError ? 'Cannot reach the service.' : error.message; }
  });
  saveExample.addEventListener('click', async () => {
    if (!lastBlob) return;
    saveExample.disabled = true; saveStatus.textContent = 'Saving…';
    try {
      const body = new FormData(); body.append('file', lastBlob, 'part.png'); body.append('label', correct.value);
      const response = await fetch('/api/parts/labels', {method: 'POST', body, signal: AbortSignal.timeout(15000)});
      const data = await response.json();
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Example could not be saved.');
      saveStatus.textContent = `Saved. ${data.examples_for_label} labelled example(s) for ${partNames[data.label] || data.label}; they are used the next time the component CNN is retrained.`;
    } catch (error) { saveStatus.textContent = error instanceof TypeError ? 'Cannot reach the service.' : error.message; }
    finally { saveExample.disabled = false; }
  });
  section.append(note, sizeLabel, stage, answer, correction, saveStatus);
  return section;
}

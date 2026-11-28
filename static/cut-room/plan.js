const $ = selector => document.querySelector(selector);
const roomId = location.pathname.split('/')[2] || '';
const groupEndpoint = '/groups/' + encodeURIComponent(roomId);
const planPath = id => '/plan/' + encodeURIComponent(id);
$('#invite-link').value = roomId ? new URL(planPath(roomId), location.origin).href : '';
const dateFormat = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'full', timeStyle: 'short',
});
$('#timezone').textContent = dateFormat.resolvedOptions().timeZone;
const endpoint = groupEndpoint + '/plan';
let token;
let saving = false;
let planVersion = 0;
let currentPlan;
let futureSlotCount;

async function api(path, method = 'GET', body) {
  const headers = {};
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  const response = await fetch('/api' + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    const message = typeof data.detail === 'string' ? data.detail : data.detail?.[0]?.msg;
    throw Object.assign(new Error(message || 'Could not complete the request. Try again.'), {status: response.status});
  }
  return data;
}

function button(text, action, pressed) {
  const control = document.createElement('button');
  control.type = 'button';
  control.textContent = text;
  if (pressed !== undefined) control.setAttribute('aria-pressed', String(pressed));
  control.addEventListener('click', action);
  return control;
}

function render(plan) {
  const eligible = plan.slots.filter(slot => new Date(slot.starts_at).getTime() > Date.now());
  if (futureSlotCount === eligible.length && JSON.stringify(plan) === JSON.stringify(currentPlan)) return;
  futureSlotCount = eligible.length;
  currentPlan = plan;
  const active = document.activeElement;
  const activeSlot = active.closest('#slots li')?.dataset.slot;
  const activeAction = active.dataset.action;
  const chosen = plan.slots.find(slot => slot.confirmed);
  $('#room-name').textContent = plan.title;
  $('#room-name').hidden = false;
  $('#intro').textContent = 'Compare availability with your friends and settle on a time.';
  $('#entry').hidden = true;
  $('#planner').hidden = false;
  $('#propose').hidden = !plan.is_host || !!chosen;
  $('#reopen').hidden = !plan.is_host || !chosen;
  $('#empty').hidden = !!plan.slots.length;
  const confirmed = $('#confirmed');
  confirmed.hidden = !chosen;
  $('#confirmed-time').textContent = chosen ? dateFormat.format(new Date(chosen.starts_at)) : '';

  const highest = Math.max(0, ...eligible.map(slot => slot.available_count));
  $('#slots').replaceChildren(...plan.slots.map(slot => {
    const item = document.createElement('li');
    item.dataset.slot = slot.id;
    const heading = document.createElement('h3');
    const startsAt = new Date(slot.starts_at);
    const past = startsAt.getTime() <= Date.now();
    heading.textContent = dateFormat.format(startsAt);
    const availability = document.createElement('p');
    availability.className = 'availability';
    const leading = !chosen && !past && highest > 0 && slot.available_count === highest;
    item.dataset.leading = String(leading);
    availability.textContent = slot.available_count + ' of ' + plan.member_count + ' available'
      + (slot.confirmed ? ' · Confirmed' : leading ? ' · Most available' : past ? ' · Past' : '');
    if (slot.available_names?.length) availability.textContent += ' (' + slot.available_names.join(', ') + ')';
    const actions = document.createElement('div');
    actions.className = 'plan-actions';
    function addAction(text, name, action, pressed) {
      const control = button(text, action, pressed);
      control.dataset.action = name;
      actions.append(control);
    }
    if (!chosen && !past) {
      addAction('I can make it', 'availability', () =>
        update('/' + slot.id + '/availability', 'PUT', {available: !slot.available}), slot.available);
      if (plan.is_host) addAction('Confirm time', 'confirm', () => update('/' + slot.id + '/confirm', 'PUT'));
    }
    if (!chosen && plan.is_host) addAction('Remove time', 'remove', () => update('/' + slot.id, 'DELETE'));
    item.append(heading, availability, actions);
    return item;
  }));
  if (activeSlot && activeAction) {
    $('#slots').querySelector('[data-slot="' + activeSlot + '"] [data-action="' + activeAction + '"]')?.focus();
  }
}

async function refresh() {
  const version = ++planVersion;
  try {
    const plan = await api(endpoint);
    if (version === planVersion) {
      render(plan);
    }
  } catch (error) {
    if (version !== planVersion) return;
    if (error.status === 401) {
      token = null;
      $('#planner').hidden = true;
      await showEntry();
      return;
    }
    $('#notice').textContent = error.message;
  }
}

async function update(path, method, body) {
  if (saving) return false;
  saving = true;
  ++planVersion;
  try {
    render(await api(endpoint + path, method, body));
    $('#notice').textContent = '';
    return true;
  } catch (error) {
    $('#notice').textContent = error.message;
    return false;
  } finally {
    saving = false;
  }
}

$('#propose').addEventListener('submit', async event => {
  event.preventDefault();
  const input = $('#starts-at');
  const chosen = new Date(input.value);
  if (Number.isNaN(chosen.getTime())) return;
  if (await update('', 'POST', {starts_at: chosen.toISOString()})) input.value = '';
});
$('#reopen').addEventListener('click', () => update('/reopen', 'POST'));
try {
  token = JSON.parse(sessionStorage.getItem('wt:' + roomId))?.token;
} catch {
  token = null;
}
function recentPlans() {
  try {
    return JSON.parse(sessionStorage.getItem('wt:recent-plans')) || [];
  } catch {
    return [];
  }
}

async function showEntry() {
  if (!roomId) {
    $('#entry').hidden = false;
    for (const plan of recentPlans()) {
      const item = document.createElement('li');
      const link = document.createElement('a');
      link.href = planPath(plan.id);
      link.textContent = plan.title;
      item.append(link);
      $('#recent-list').append(item);
    }
    $('#recent').hidden = !$('#recent-list').children.length;
    return;
  }
  try {
    const group = await api(groupEndpoint);
    $('#room-name').textContent = group.title;
    $('#room-name').hidden = false;
    $('#intro').textContent = 'You have an invitation to help choose when your friends get together.';
    $('#entry-title').textContent = 'Join this plan';
    $('#entry-submit').textContent = 'Join plan';
    $('#title-field').hidden = true;
    $('#title-field input').disabled = true;
    $('#entry').hidden = false;
  } catch (error) {
    $('#notice').textContent = error.message;
  }
}

$('#entry-form').addEventListener('submit', async event => {
  event.preventDefault();
  const submit = $('#entry-submit');
  submit.disabled = true;
  const values = Object.fromEntries(new FormData(event.currentTarget));
  try {
    const result = roomId
      ? await api(groupEndpoint + '/members', 'POST', values)
      : await api('/groups', 'POST', values);
    sessionStorage.setItem('wt:' + result.group_id, JSON.stringify({
      token: result.token, member_id: result.member_id,
    }));
    const title = roomId ? $('#room-name').textContent : values.title.trim();
    const plans = recentPlans().filter(plan => plan.id !== result.group_id);
    sessionStorage.setItem('wt:recent-plans', JSON.stringify([{id: result.group_id, title}, ...plans].slice(0, 12)));
    location.assign(planPath(result.group_id));
  } catch (error) {
    $('#notice').textContent = error.message;
    submit.disabled = false;
  }
});

$('#copy').addEventListener('click', async () => {
  const link = $('#invite-link');
  try {
    await navigator.clipboard.writeText(link.value);
    $('#notice').textContent = 'Invitation copied.';
  } catch {
    link.focus();
    link.select();
    $('#notice').textContent = 'Copy the selected invitation link.';
  }
});

$('#calendar').addEventListener('click', () => {
  const slot = currentPlan?.slots.find(item => item.confirmed);
  if (!slot) return;
  const calendarDate = date => date.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z');
  const calendarText = value => value.replace(/\\/g, '\\\\').replace(/\r\n|\r|\n/g, '\\n').replace(/([;,])/g, '\\$1');
  const lines = [
    'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//WatchTogether//Movie Night//EN', 'BEGIN:VEVENT',
    'UID:' + roomId + '-' + slot.id + '@' + location.hostname,
    'DTSTAMP:' + calendarDate(new Date()), 'DTSTART:' + calendarDate(new Date(slot.starts_at)),
    'SUMMARY:' + calendarText(currentPlan.title),
    'URL:' + $('#invite-link').value,
    'END:VEVENT', 'END:VCALENDAR', '',
  ];
  const url = URL.createObjectURL(new Blob([lines.join('\r\n')], {type: 'text/calendar;charset=utf-8'}));
  const link = document.createElement('a');
  link.href = url;
  link.download = 'watchtogether-movie-night.ics';
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

if (token && roomId) {
  refresh();
  setInterval(() => { if (token && !saving && !document.hidden) refresh(); }, 3500);
} else {
  showEntry();
}

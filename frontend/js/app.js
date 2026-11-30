const DURATION_CONFIG = {
  washer: [{ mins: 30, label: '30分' }, { mins: 35, label: '35分' }, { mins: 40, label: '40分' }, { mins: 45, label: '45分' }, { mins: 50, label: '50分' }],
  dryer: [{ mins: 20, label: '20分' }, { mins: 40, label: '40分' }, { mins: 60, label: '1小時' }, { mins: 80, label: '80分鐘' }, { mins: 120, label: '2小時' }]
};
const MAX_QUEUE_SIZE = 5;
const BED_NUMBER_PATTERN = /^\d{3}-\d$/;
let machines = [];
let lastEventId = Number(localStorage.getItem('laundry-last-event') || 0);
let polling = false;

function machineTokenKey(id) { return `laundry-machine-token:${id}`; }
function queueTokenKey(id) { return `laundry-queue-token:${id}`; }
function machineToken(id) { return sessionStorage.getItem(machineTokenKey(id)); }
function isValidBedNumber(bed) { return BED_NUMBER_PATTERN.test(bed); }

function playNotificationSound() {
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    const ctx = new AudioCtx();
    [659.25, 880].forEach((frequency, index) => {
      const start = ctx.currentTime + index * 0.16;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = 'sine'; osc.frequency.setValueAtTime(frequency, start);
      gain.gain.setValueAtTime(0.18, start); gain.gain.exponentialRampToValueAtTime(0.001, start + 0.42);
      osc.connect(gain); gain.connect(ctx.destination); osc.start(start); osc.stop(start + 0.42);
    });
  } catch (_) { /* 瀏覽器未允許音效時仍顯示畫面通知 */ }
}

function enableAudio() { playNotificationSound(); showToast('提示音已啟用', '衣服洗好或烘好時將會播放提示音並跳出通知。', 'info'); }

function showToast(title, message, type = 'success', durationMs = 7000) {
  const toast = document.createElement('div');
  toast.className = 'pointer-events-auto bg-white border-l-4 rounded-xl shadow-lg p-4 flex items-start gap-3 toast-enter border border-slate-100';
  toast.classList.add(type === 'pickup' ? 'border-l-amber-500' : type === 'queue' ? 'border-l-teal-500' : 'border-l-sky-500');
  const icon = type === 'pickup' ? '🧺' : type === 'queue' ? '📣' : '🔔';
  const iconEl = document.createElement('div'); iconEl.className = 'text-xl mt-0.5'; iconEl.textContent = icon;
  const content = document.createElement('div'); content.className = 'flex-1 min-w-0';
  const heading = document.createElement('h4'); heading.className = 'text-sm font-bold text-slate-800'; heading.textContent = title;
  const body = document.createElement('p'); body.className = 'text-xs text-slate-600 mt-1 leading-relaxed'; body.textContent = message;
  content.append(heading, body);
  const close = document.createElement('button'); close.className = 'text-slate-400 hover:text-slate-600 text-lg leading-none'; close.textContent = '×'; close.onclick = () => toast.remove();
  toast.append(iconEl, content, close); document.getElementById('toast-container').appendChild(toast);
  setTimeout(() => { if (toast.isConnected) toast.remove(); }, durationMs);
}

function updateDurationOptions() {
  const machine = machines.find(m => m.machine_id === document.getElementById('select-machine').value);
  const isDryer = machine ? machine.machine_type === 'dryer' : document.getElementById('select-machine').value === 'dryer1';
  const defaults = isDryer ? DURATION_CONFIG.dryer : DURATION_CONFIG.washer;
  const selected = isDryer ? 60 : 40;
  document.getElementById('duration-label').textContent = isDryer ? '2. 烘乾機運轉時間' : '2. 洗衣機運轉時間';
  document.getElementById('selected-duration').value = selected;
  document.getElementById('duration-buttons').innerHTML = defaults.map(opt => `<button type="button" data-min="${opt.mins}" onclick="selectDuration(${opt.mins})" class="duration-btn py-2 px-1 rounded-xl border ${opt.mins === selected ? 'border-teal-600 bg-teal-600 text-white' : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'} text-xs font-semibold transition truncate">${opt.label}</button>`).join('');
}

function selectDuration(minutes) {
  document.getElementById('selected-duration').value = minutes;
  document.querySelectorAll('.duration-btn').forEach(button => {
    const selected = Number(button.dataset.min) === minutes;
    button.className = `duration-btn py-2 px-1 rounded-xl border ${selected ? 'border-teal-600 bg-teal-600 text-white' : 'border-slate-200 bg-slate-50 text-slate-700'} text-xs font-semibold transition truncate`;
  });
}

function renderMachines() {
  const grid = document.getElementById('machines-grid');
  grid.replaceChildren();
  for (const machine of machines) {
    const washer = machine.machine_type === 'washer';
    const queue = machine.queue || [];
    const reservation = machine.reservation_deadline && queue.length > 0;
    let statusBadge, border, body;
    if (machine.status === 'idle') {
      if (reservation) {
        statusBadge = '<span class="px-2.5 py-1 rounded-full text-xs font-semibold bg-violet-100 text-violet-700">● 保留給排隊者</span>'; border = 'border-violet-300';
        body = `<div class="my-5 py-5 rounded-xl bg-violet-50 border border-violet-100 text-center"><p class="text-sm font-semibold text-violet-800">通知床號 ${queue[0].bed_no} 前來使用</p><p class="text-xs text-violet-700 mt-1">保留倒數：<strong>${formatTime(secondsUntil(machine.reservation_deadline))}</strong></p><p class="text-[11px] text-violet-600 mt-1">逾時將自動通知下一順位</p></div>`;
      } else {
        statusBadge = '<span class="px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-700">● 閒置中・可使用</span>'; border = 'border-emerald-200';
        body = '<div class="my-5 py-6 rounded-xl bg-emerald-50/60 border border-emerald-100 text-center"><p class="text-sm font-semibold text-emerald-800">目前無人使用</p><p class="text-xs text-emerald-600 mt-1">可直接在下方表單登記啟動</p></div>';
      }
    } else if (machine.status === 'running') {
      const remaining = secondsUntil(machine.end_time);
      const total = Math.max(1, Math.round((new Date(machine.end_time) - new Date(machine.start_time)) / 1000));
      const percent = Math.max(0, Math.min(100, Math.round(((total - remaining) / total) * 100)));
      statusBadge = '<span class="px-2.5 py-1 rounded-full text-xs font-semibold bg-sky-100 text-sky-700">● 使用中</span>'; border = 'border-sky-200';
      const demo = machineToken(machine.machine_id) ? `<button onclick="fastForwardFinish('${machine.machine_id}')" class="text-sky-600 hover:text-sky-800 underline">模擬快轉至完工</button>` : '<span>倒數由後端時間計算</span>';
      body = `<div class="my-4 p-4 rounded-xl bg-sky-50/70 border border-sky-100"><div class="flex items-center justify-between text-xs text-slate-500 mb-1"><span>目前使用者</span><span class="font-bold text-slate-800 text-sm bg-white px-2 py-0.5 rounded-md border border-slate-200">床號 ${machine.current_bed}</span></div><div class="text-center my-3"><div class="text-xs text-sky-700 font-medium mb-0.5">剩餘時間</div><div class="text-3xl font-bold tracking-wider text-sky-900 font-mono">${formatTime(remaining)}</div></div><div class="w-full bg-sky-200/70 rounded-full h-2 overflow-hidden"><div class="bg-sky-500 h-2 rounded-full" style="width:${percent}%"></div></div><div class="mt-2.5 flex items-center justify-end text-[11px] text-slate-500">${demo}</div></div>`;
    } else {
      statusBadge = '<span class="px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-100 text-amber-800 animate-pulse">● 衣服好了・待取衣</span>'; border = 'border-amber-400 animate-pickup';
      const owned = machineToken(machine.machine_id);
      const pickupElapsed = machine.pickup_started_at ? Math.floor((Date.now() - new Date(machine.pickup_started_at).getTime()) / 1000) : machine.pickup_elapsed_seconds;
      body = `<div class="my-4 p-4 rounded-xl bg-amber-50 border border-amber-200 text-center"><p class="text-xs font-semibold text-amber-800">請床號 <span class="text-base font-bold underline">${machine.current_bed}</span> 前往拿衣服！</p><p class="text-[11px] text-amber-700 mt-1">已等待取衣：${formatTime(pickupElapsed)}</p>${owned ? `<button onclick="releaseMachine('${machine.machine_id}')" class="mt-3.5 w-full py-2 px-3 rounded-lg bg-amber-500 hover:bg-amber-600 text-white text-xs font-bold shadow-xs transition">✓ 已取衣 / 釋出機器</button>` : '<p class="mt-3 text-xs text-slate-500">請由登記此機器的瀏覽器確認取衣</p>'}</div>`;
    }
    const queueHtml = queue.length ? `<div class="flex flex-wrap gap-1.5 mt-2">${queue.map((item, index) => {
      const token = sessionStorage.getItem(queueTokenKey(item.queue_id));
      return `<span class="inline-flex items-center gap-1 text-xs bg-slate-100 text-slate-700 px-2.5 py-1 rounded-lg border border-slate-200 font-medium"><span class="text-[10px] font-bold text-teal-600">#${index + 1}</span>${item.bed_no}${token ? `<button onclick="cancelQueue('${item.queue_id}')" title="取消排隊" class="text-slate-400 hover:text-rose-500 ml-0.5">&times;</button>` : ''}</span>`;
    }).join('')}</div>` : '<p class="text-xs text-slate-400 mt-1.5">目前無人排隊</p>';
    const card = document.createElement('div');
    card.className = `bg-white rounded-2xl p-5 shadow-sm border ${border} flex flex-col justify-between transition-all`;
    card.innerHTML = `<div><div class="flex items-center justify-between gap-2"><div class="flex items-center gap-2.5"><div class="w-9 h-9 rounded-xl ${washer ? 'bg-teal-50 text-teal-600' : 'bg-orange-50 text-orange-600'} flex items-center justify-center font-bold text-sm">${washer ? '洗' : '烘'}</div><div><h3 class="font-bold text-slate-800 text-base">${machine.machine_name}</h3><span class="text-[11px] text-slate-400">${washer ? '滾筒洗衣機 (30~50分)' : '熱風烘乾機 (20分~2小時)'}</span></div></div>${statusBadge}</div>${body}</div><div class="pt-3 border-t border-slate-100"><div class="flex items-center justify-between"><span class="text-xs font-semibold text-slate-600">線上排隊名單（${queue.length}/${MAX_QUEUE_SIZE} 人）</span><button onclick="openQueueModal('${machine.machine_id}')" class="text-xs font-semibold text-teal-600 hover:text-teal-700 bg-teal-50 hover:bg-teal-100 px-2.5 py-1 rounded-lg transition">+ 我要排隊這台</button></div>${queueHtml}</div>`;
    grid.appendChild(card);
  }
}

async function loadMachines() {
  try { machines = await api.machines(); renderMachines(); document.getElementById('form-error').classList.add('hidden'); }
  catch (error) { const el = document.getElementById('form-error'); el.textContent = `無法連線到後端：${error.message}。請確認 FastAPI 與 MySQL 已啟動。`; el.classList.remove('hidden'); }
}

async function pollEvents() {
  try {
    const events = await api.events(lastEventId);
    for (const event of events) {
      lastEventId = Math.max(lastEventId, event.event_id);
      if (['pickup', 'queue_turn', 'reservation_expired'].includes(event.event_type)) {
        if (event.event_type === 'pickup' || event.event_type === 'queue_turn') playNotificationSound();
        showToast(event.event_type === 'pickup' ? `衣服好了（${event.machine_id}）` : `排隊通知（${event.machine_id}）`, event.message, event.event_type === 'pickup' ? 'pickup' : 'queue', 9000);
      }
    }
    localStorage.setItem('laundry-last-event', String(lastEventId));
  } catch (_) { /* 狀態輪詢下次再試 */ }
}

async function handleStartMachine(event) {
  event.preventDefault();
  const errorEl = document.getElementById('form-error'); errorEl.classList.add('hidden');
  const id = document.getElementById('select-machine').value;
  const minutes = Number(document.getElementById('selected-duration').value);
  const bed = document.getElementById('input-bed').value.trim().toUpperCase();
  if (!isValidBedNumber(bed)) { errorEl.textContent = '床號格式錯誤，請輸入三位數-一位數，例如 123-1。'; errorEl.classList.remove('hidden'); return; }
  try {
    const result = await api.start(id, bed, minutes);
    sessionStorage.setItem(machineTokenKey(id), result.operation_token);
    document.getElementById('input-bed').value = '';
    const machine = machines.find(m => m.machine_id === id);
    showToast(`已開始使用 ${machine?.machine_name || id}`, `床號 ${bed} 已登記使用 ${minutes} 分鐘，剩餘時間由伺服器計算。`, 'info');
    await loadMachines();
  } catch (error) { errorEl.textContent = error.message; errorEl.classList.remove('hidden'); await loadMachines(); }
}

async function releaseMachine(id) {
  try { await api.release(id, machineToken(id)); sessionStorage.removeItem(machineTokenKey(id)); showToast('機器已釋出', '已確認取衣，後端會依排隊順序保留機器。', 'info'); await loadMachines(); }
  catch (error) { showToast('無法釋出機器', error.message, 'info'); }
}

async function fastForwardFinish(id) {
  try { await api.fastForward(id, machineToken(id)); await loadMachines(); showToast('模擬快轉', '後端已將結束時間提前，約 3 秒後會進入取衣狀態。', 'info'); }
  catch (error) { showToast('無法快轉', error.message, 'info'); }
}

function openQueueModal(id) {
  const machine = machines.find(m => m.machine_id === id); if (!machine) return;
  document.getElementById('queue-machine-id').value = id;
  document.getElementById('queue-modal-title').textContent = `排隊預約：${machine.machine_name}`;
  document.getElementById('queue-modal-desc').textContent = machine.queue.length ? `目前已有 ${machine.queue.length}/${MAX_QUEUE_SIZE} 人排隊（${machine.queue.map(q => q.bed_no).join(' → ')}），輸入床號即可線上卡位。` : `目前你是「${machine.machine_name}」的第一位排隊者，登記後不用抱著衣服在現場乾等。`;
  document.getElementById('queue-bed-input').value = '';
  const modal = document.getElementById('queue-modal'); modal.classList.remove('hidden'); modal.classList.add('flex');
  setTimeout(() => document.getElementById('queue-bed-input').focus(), 50);
}

function closeQueueModal() { const modal = document.getElementById('queue-modal'); modal.classList.add('hidden'); modal.classList.remove('flex'); }

async function submitQueue(event) {
  event.preventDefault();
  const id = document.getElementById('queue-machine-id').value;
  const bed = document.getElementById('queue-bed-input').value.trim().toUpperCase();
  if (!isValidBedNumber(bed)) { alert('床號格式錯誤，請重新輸入三位數-一位數，例如 123-1。'); return; }
  try {
    const result = await api.joinQueue(id, bed);
    sessionStorage.setItem(queueTokenKey(result.queue_id), result.operation_token);
    closeQueueModal(); showToast(`已加入排隊`, `床號 ${bed} 目前排在第 ${result.position} 順位。`, 'queue'); await loadMachines();
  } catch (error) { alert(error.message); }
}

async function cancelQueue(id) {
  const token = sessionStorage.getItem(queueTokenKey(id));
  if (!token) {
    showToast('無法取消排隊', '只有建立這筆排隊的瀏覽器分頁可以取消。', 'info');
    return;
  }
  try { await api.cancelQueue(id, token); sessionStorage.removeItem(queueTokenKey(id)); await loadMachines(); }
  catch (error) { showToast('無法取消排隊', error.message, 'info'); }
}

document.addEventListener('DOMContentLoaded', async () => {
  document.getElementById('select-machine').addEventListener('change', updateDurationOptions);
  document.getElementById('start-form').addEventListener('submit', handleStartMachine);
  document.querySelector('#queue-modal form').addEventListener('submit', submitQueue);
  updateDurationOptions(); await loadMachines(); await pollEvents();
  setInterval(loadMachines, 3000);
  setInterval(pollEvents, 3000);
  setInterval(() => { if (!polling) { polling = true; renderMachines(); polling = false; } }, 1000);
});

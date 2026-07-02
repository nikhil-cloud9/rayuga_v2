/* ==========================================================================
   Rayuga Smart Factory IoT Platform — Shared front-end helpers
   ========================================================================== */

function statusPillHTML(status) {
  const map = {
    "Online": "status-online",
    "Offline": "status-offline",
    "Maintenance": "status-maintenance",
  };
  const cls = map[status] || "status-offline";
  return `<span class="status-pill ${cls}"><span class="led ${status === 'Online' ? 'led-live' : ''}"></span>${status}</span>`;
}

function alertPillHTML(alert) {
  const map = {
    "Critical": "alert-critical",
    "Warning": "alert-warning",
    "Low Battery": "alert-low-battery",
    "Normal": "alert-normal",
    "Offline": "status-offline",
  };
  const cls = map[alert] || "alert-normal";
  return `<span class="status-pill ${cls}"><span class="led ${alert === 'Critical' ? 'led-live' : ''}"></span>${alert}</span>`;
}

function startLiveClock(elementId) {
  const el = document.getElementById(elementId);
  if (!el) return;
  function tick() {
    const now = new Date();
    el.textContent = now.toLocaleString('en-IN', {
      day: '2-digit', month: 'short', year: 'numeric',
      hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: true
    });
  }
  tick();
  setInterval(tick, 1000);
}

function timeAgo(timestampStr) {
  const then = new Date(timestampStr.replace(' ', 'T'));
  const diffMs = Date.now() - then.getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} hr ago`;
  return `${Math.floor(hrs / 24)} d ago`;
}

document.addEventListener('DOMContentLoaded', () => startLiveClock('liveClock'));

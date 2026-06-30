const $ = (s) => document.querySelector(s);
const api = (p, opts) => fetch(p, opts).then(async r => {
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.status);
  return r.json();
});
let ME = null, CATALOG = [];

async function init() {
  ME = await api("/api/me");
  $("#user-name").textContent = ME.display_name;
  $("#user-email").textContent = ME.email || "";
  $("#hero-name").textContent = ME.display_name ? ", " + ME.display_name.split(" ")[0] : "";
  const badge = $("#role-badge");
  badge.textContent = ME.is_admin ? "DPO / Admin" : "Employee";
  badge.className = "role " + (ME.is_admin ? "admin" : "consumer");

  if (ME.is_admin) {
    $("#switch").style.display = "flex";
    document.querySelectorAll(".seg").forEach(s => s.onclick = () => switchView(s.dataset.view));
  }
  CATALOG = await api("/api/consent-catalog");
  await loadConsent();
}

function switchView(v) {
  document.querySelectorAll(".seg").forEach(s => s.classList.toggle("active", s.dataset.view === v));
  $("#view-consent").classList.toggle("active", v === "consent");
  $("#view-admin").classList.toggle("active", v === "admin");
  if (v === "admin") loadAdmin();
}

async function loadConsent() {
  const cur = await api("/api/consent");
  const state = cur.state || {};
  const row = (c) => {
    const granted = c.mandatory || state[c.code] === "granted";
    const tags = (c.mandatory ? `<span class="tag req">Required</span>` : "")
               + (c.domain ? `<span class="tag pii">Affects your data visibility</span>` : "");
    return `<div class="consent-row">
      <div class="meta"><div class="name">${c.name}${tags}</div><div class="desc">${c.desc}</div></div>
      <label class="switch">
        <input type="checkbox" data-code="${c.code}" ${granted ? "checked" : ""} ${c.mandatory ? "disabled" : ""}>
        <span class="slider"></span>
      </label>
    </div>`;
  };
  $("#consent-mandatory").innerHTML = CATALOG.filter(c => c.mandatory).map(row).join("");
  $("#consent-optional").innerHTML = CATALOG.filter(c => !c.mandatory).map(row).join("");
}

$("#save-consent").onclick = async () => {
  const grants = {};
  document.querySelectorAll('#consent-optional input[type=checkbox]').forEach(cb => grants[cb.dataset.code] = cb.checked);
  const msg = $("#save-msg");
  msg.textContent = "Saving…"; msg.className = "msg";
  try {
    await api("/api/consent", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({grants})});
    msg.textContent = "✓ Your privacy choices have been saved and applied.";
    msg.className = "msg ok";
  } catch (e) { msg.textContent = "Could not save: " + e.message; msg.className = "msg err"; }
};

// Erasure modal
$("#open-erasure").onclick = () => { $("#erasure-result").textContent = ""; $("#erasure-modal").style.display = "flex"; };
$("#cancel-erasure").onclick = () => $("#erasure-modal").style.display = "none";
$("#erasure-modal").onclick = (e) => { if (e.target.id === "erasure-modal") $("#erasure-modal").style.display = "none"; };
$("#confirm-erasure").onclick = async () => {
  const r = $("#erasure-result");
  r.textContent = "Submitting your request…"; r.className = "msg";
  try {
    const res = await api("/api/erasure", {method: "POST"});
    r.textContent = `✓ Request #${res.request_id} submitted. Your Data Protection Officer has been notified for approval.`;
    r.className = "msg ok";
    $("#confirm-erasure").disabled = true;
    setTimeout(() => { $("#erasure-modal").style.display = "none"; $("#confirm-erasure").disabled = false; }, 3500);
  } catch (e) { r.textContent = "Could not submit: " + e.message; r.className = "msg err"; }
};

// ---------- Admin ----------
async function loadAdmin() {
  try {
    const mon = await api("/api/admin/downstream");
    $("#monitor tbody").innerHTML = mon.map(r => `<tr>
      <td class="mono">${r.principal_id}</td><td>${r.domain}</td>
      <td class="mono">${r.email_seen}</td>
      <td><span class="pill ${r.is_masked ? "masked" : "clear"}">${r.is_masked ? "MASKED" : "VISIBLE"}</span></td>
    </tr>`).join("") || `<tr><td colspan="4" class="muted">No downstream activity yet.</td></tr>`;

    const alerts = await api("/api/alerts");
    $("#alerts").innerHTML = alerts.map(a => `<div class="alert ${a.acknowledged ? "ack" : ""}">
      <strong>${a.severity}</strong> · ${a.alert_type} — ${a.message}</div>`).join("")
      || `<div class="muted">No alerts.</div>`;

    const reqs = await api("/api/erasure/requests");
    $("#requests tbody").innerHTML = reqs.map(r => `<tr>
      <td>${r.id}</td><td class="mono">${r.principal_id}</td>
      <td><span class="pill ${r.status}">${r.status}</span></td>
      <td>${(r.requested_at || "").replace("T", " ").slice(0, 19)}</td>
      <td>${r.status === "PENDING" ? `<button class="btn-approve" data-id="${r.id}">Approve &amp; erase</button>` : "—"}</td>
    </tr>`).join("") || `<tr><td colspan="5" class="muted">No requests.</td></tr>`;

    document.querySelectorAll(".btn-approve").forEach(b => b.onclick = async () => {
      b.disabled = true; b.textContent = "Erasing…";
      try {
        const res = await api(`/api/erasure/${b.dataset.id}/approve`, {method: "POST"});
        alert(`Erasure pipeline ${res.pipeline.result}. ${res.principal_id} deleted from all domain tables.`);
        loadAdmin();
      } catch (e) { b.disabled = false; b.textContent = "Retry"; alert("Error: " + e.message); }
    });
  } catch (e) {
    $("#monitor tbody").innerHTML = `<tr><td colspan="4" class="msg err">${e.message}</td></tr>`;
  }
}
$("#refresh-monitor").onclick = loadAdmin;

init();

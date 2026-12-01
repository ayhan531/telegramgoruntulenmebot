"""Dark-mode HTML/JS control panel for the Telegram View Booster Bot."""

PANEL_HTML = """<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Telegram Görüntülenme Paneli</title>
<style>
  :root { --bg:#0f172a; --card:#1e293b; --border:#334155; --text:#f8fafc; --muted:#94a3b8; --accent:#3b82f6; --green:#22c55e; --red:#ef4444; }
  * { box-sizing:border-box; font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif; }
  body { margin:0; background:var(--bg); color:var(--text); padding:20px; }
  .wrap { max-width:1100px; margin:0 auto; }
  h1 { font-size:22px; margin:0 0 18px; }
  .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:12px; margin-bottom:20px; }
  .stat { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; }
  .stat .label { color:var(--muted); font-size:12px; }
  .stat .val { font-size:26px; font-weight:700; margin-top:4px; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; margin-bottom:16px; }
  .card h2 { font-size:16px; margin:0 0 12px; }
  .row { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
  input, button { padding:9px 12px; border-radius:8px; border:1px solid var(--border); background:#0f172a; color:var(--text); font-size:14px; }
  input { flex:1; min-width:200px; }
  button { background:var(--accent); border:none; cursor:pointer; font-weight:600; }
  button:hover { opacity:.9; }
  button.green { background:var(--green); color:#052e16; }
  button.red { background:var(--red); }
  button.sec { background:#334155; }
  .list { margin-top:12px; display:flex; flex-direction:column; gap:8px; max-height:320px; overflow:auto; }
  .item { display:flex; justify-content:space-between; align-items:center; background:#0f172a; border:1px solid var(--border); padding:8px 12px; border-radius:8px; font-size:13px; gap:8px; }
  .qr-box { margin-top:12px; text-align:center; }
  .qr-box img { background:#fff; padding:8px; border-radius:8px; max-width:220px; }
  .msg { font-size:13px; color:var(--green); margin-top:8px; min-height:18px; }
</style>
</head>
<body>
<div class="wrap">
  <h1>Telegram Görüntülenme Kontrol Paneli</h1>
  <div class="grid">
    <div class="stat"><div class="label">Aktif Hesap</div><div class="val" id="s-acc">0</div></div>
    <div class="stat"><div class="label">İzlenen Grup/Kanal</div><div class="val" id="s-chats">0</div></div>
    <div class="stat"><div class="label">İşlenen Mesaj</div><div class="val" id="s-msg">0</div></div>
    <div class="stat"><div class="label">Artırılan Görüntülenme</div><div class="val" id="s-views">0</div></div>
  </div>

  <div class="card">
    <h2>Görüntülenme Sayısı Ayarı</h2>
    <div class="row">
      <input type="number" id="view-limit" min="1" placeholder="Mesaj başına kaç hesap okusun? (örn: 50)" />
      <button onclick="saveLimit()">Kaydet</button>
    </div>
    <div class="msg" id="limit-msg"></div>
  </div>

  <div class="card">
    <h2>Grup / Kanal Ekle (Davet Linki veya ID/@kullaniciadi)</h2>
    <div class="row">
      <input type="text" id="chat-input" placeholder="https://t.me/+... veya -100... veya @kanal" />
      <button class="green" onclick="addChat()">Gruba Katıl ve İzle</button>
    </div>
    <div class="msg" id="chat-msg"></div>
    <div class="list" id="chat-list"></div>
  </div>

  <div class="card">
    <h2>Hesap Ekle (QR Kod veya StringSession)</h2>
    <div class="row" style="margin-bottom:10px;">
      <button onclick="startQR()">QR Kod ile Hesap Ekle</button>
    </div>
    <div class="qr-box" id="qr-box"></div>
    <div class="row">
      <input type="text" id="sess-phone" placeholder="Etiket / Telefon (örn: +90555...)" style="max-width:220px;" />
      <input type="text" id="sess-str" placeholder="Telethon StringSession yapıştır..." />
      <button onclick="addSession()">Session Ekle</button>
    </div>
    <div class="msg" id="acc-msg"></div>
    <div class="list" id="acc-list"></div>
  </div>
</div>

<script>
async function api(path, method="GET", body=null) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const r = await fetch(path, opts);
  return r.json();
}

async function refresh() {
  const d = await api("/api/status");
  document.getElementById("s-acc").textContent = d.active_accounts;
  document.getElementById("s-chats").textContent = d.chats.length;
  document.getElementById("s-msg").textContent = d.messages_processed;
  document.getElementById("s-views").textContent = d.views_incremented;
  if (!document.getElementById("view-limit").matches(":focus")) {
    document.getElementById("view-limit").value = d.view_limit;
  }
  const cl = document.getElementById("chat-list");
  cl.innerHTML = d.chats.map(c => `
    <div class="item">
      <span><b>${c.title || c.target}</b> (${c.target})</span>
      <div class="row">
        <button class="sec" onclick="boostNow('${c.target}')">Son 5 Mesajı Kas</button>
        <button class="red" onclick="removeChat('${c.target}')">Çıkar</button>
      </div>
    </div>
  `).join("");

  const al = document.getElementById("acc-list");
  al.innerHTML = d.accounts.map(a => `
    <div class="item">
      <span>${a.phone} (ID: ${a.user_id || "-"})</span>
      <button class="red" onclick="removeAcc('${a.phone}')">Listeden Çıkar</button>
    </div>
  `).join("");
}

async function saveLimit() {
  const val = parseInt(document.getElementById("view-limit").value || "50", 10);
  const r = await api("/api/limit", "POST", { view_limit: val });
  document.getElementById("limit-msg").textContent = r.message || "Kaydedildi";
  refresh();
}

async function addChat() {
  const target = document.getElementById("chat-input").value.trim();
  if (!target) return;
  document.getElementById("chat-msg").textContent = "Hesaplar gruba katılıyor, bekleyin...";
  const r = await api("/api/chats", "POST", { target });
  document.getElementById("chat-msg").textContent = r.message || "Eklendi";
  document.getElementById("chat-input").value = "";
  refresh();
}

async function removeChat(target) {
  await api("/api/chats", "DELETE", { target });
  refresh();
}

async function boostNow(target) {
  document.getElementById("chat-msg").textContent = "Son 5 mesaj kasılıyor...";
  const r = await api("/api/boost", "POST", { target });
  document.getElementById("chat-msg").textContent = r.message || "Tamamlandı";
  refresh();
}

async function addSession() {
  const phone = document.getElementById("sess-phone").value.trim() || "custom";
  const session = document.getElementById("sess-str").value.trim();
  if (!session) return;
  const r = await api("/api/accounts", "POST", { phone, session });
  document.getElementById("acc-msg").textContent = r.message || "Eklendi";
  document.getElementById("sess-str").value = "";
  refresh();
}

async function removeAcc(phone) {
  await api("/api/accounts", "DELETE", { phone });
  refresh();
}

let qrTimer = null;
async function startQR() {
  const box = document.getElementById("qr-box");
  box.innerHTML = "QR kod oluşturuluyor...";
  const r = await api("/api/qr/start", "POST");
  if (!r.qr_id) { box.innerHTML = r.error || "Hata"; return; }
  box.innerHTML = `<img src="${r.qr_data_url}" /><div style="font-size:12px;color:#94a3b8;margin-top:6px;">Telegram -> Ayarlar -> Cihazlar -> Masaüstü Cihaz Bağla ile okutun</div>`;
  if (qrTimer) clearInterval(qrTimer);
  qrTimer = setInterval(async () => {
    const st = await api("/api/qr/status?qr_id=" + encodeURIComponent(r.qr_id));
    if (st.status === "ok") {
      clearInterval(qrTimer);
      box.innerHTML = `<span style="color:#22c55e;">Hesap eklendi: ${st.phone}</span>`;
      refresh();
    } else if (st.status === "error") {
      clearInterval(qrTimer);
      box.innerHTML = `<span style="color:#ef4444;">Hata: ${st.error}</span>`;
    }
  }, 2000);
}

refresh();
setInterval(refresh, 5000);
</script>
</body>
</html>
"""

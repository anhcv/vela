"""Render the Collabs apply dashboard as one self-contained HTML file.

The page is generated from SQLite, so it works offline and can be opened from
disk. Every number is a button: it opens the exact brand list behind that count.
"""

import argparse
import html
import json
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ap import config, state  # noqa: E402
from vela import applystore  # noqa: E402

TEMPLATE = """<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Vela · Collabs Apply Dashboard</title>
<style>
  :root { --bg:#f4f6f8; --card:#fff; --ink:#16202a; --muted:#66788a; --line:#dde4ea;
          --blue:#2457c5; --green:#16794a; --amber:#9a6400; --red:#b02a2a; --violet:#5b3fa8; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--bg); color:var(--ink);
         font:14px/1.5 -apple-system,"Segoe UI",Roboto,Arial,sans-serif; }
  header { padding:22px 28px 6px; }
  h1 { margin:0; font-size:22px; letter-spacing:-.2px; }
  .sub { color:var(--muted); margin-top:4px; font-size:12.5px; }
  main { padding: 8px 28px 48px; max-width:1440px; }
  .cards { display:grid; grid-template-columns:repeat(8,minmax(0,1fr)); gap:10px; margin:16px 0 8px; }
  @media (max-width:1100px){ .cards{grid-template-columns:repeat(4,minmax(0,1fr));} }
  @media (max-width:640px){ .cards{grid-template-columns:repeat(2,minmax(0,1fr));} main{padding:8px 14px 40px;} header{padding:18px 14px 4px;} }
  .card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 13px;
          cursor:pointer; text-align:left; transition:transform .08s ease, box-shadow .08s ease; }
  .card:hover { transform:translateY(-1px); box-shadow:0 4px 14px rgba(20,40,60,.08); }
  .card.active { outline:2px solid var(--blue); outline-offset:-1px; }
  .card .n { font-size:21px; font-weight:650; letter-spacing:-.4px; }
  .card .l { color:var(--muted); font-size:11.5px; text-transform:uppercase; letter-spacing:.4px; margin-top:3px; }
  .card .h { color:var(--muted); font-size:11.5px; margin-top:5px; }
  .card.green .n { color:var(--green); } .card.amber .n { color:var(--amber); }
  .card.red .n { color:var(--red); } .card.blue .n { color:var(--blue); }
  .card.violet .n { color:var(--violet); }
  section.box { background:var(--card); border:1px solid var(--line); border-radius:10px;
                margin-top:14px; overflow:hidden; }
  section.box > h2 { margin:0; padding:13px 16px; font-size:13.5px; letter-spacing:.2px;
                     border-bottom:1px solid var(--line); display:flex; gap:10px; align-items:center;
                     justify-content:space-between; }
  .tools { display:flex; gap:8px; align-items:center; }
  input[type=search] { border:1px solid var(--line); border-radius:7px; padding:6px 9px; font:13px inherit;
                       width:230px; background:#fbfcfd; }
  table { width:100%; border-collapse:collapse; font-size:13px; }
  th, td { text-align:left; padding:8px 12px; border-bottom:1px solid var(--line); vertical-align:top; }
  th { color:var(--muted); font-weight:600; font-size:11.5px; text-transform:uppercase; letter-spacing:.4px; }
  tbody tr { cursor:pointer; } tbody tr:hover { background:#f7fafc; }
  tr.flat { cursor:default; } tr.flat:hover { background:transparent; }
  .pill { display:inline-block; padding:1px 7px; border-radius:999px; font-size:11px; border:1px solid var(--line);
          color:var(--muted); white-space:nowrap; }
  .pill.ok { color:var(--green); border-color:#bfe3cf; background:#f1faf5; }
  .pill.warn { color:var(--amber); border-color:#eedcb2; background:#fdf8ec; }
  .pill.bad { color:var(--red); border-color:#f0c9c9; background:#fdf2f2; }
  .muted { color:var(--muted); } .num { text-align:right; font-variant-numeric:tabular-nums; }
  .empty { padding:22px 16px; color:var(--muted); }
  .detail { margin-top:14px; }
  .detail h2 { margin:0 0 8px; font-size:15px; }
  .account-meta { color:var(--muted); font-size:12.5px; margin-bottom:10px; }
  .cols { display:grid; grid-template-columns:1fr 1fr; gap:14px; }
  @media (max-width:900px){ .cols{grid-template-columns:1fr;} }
  code { background:#f1f4f7; padding:1px 4px; border-radius:4px; font-size:12px; }
  a { color:var(--blue); text-decoration:none; } a:hover { text-decoration:underline; }
  .footer { color:var(--muted); font-size:12px; margin-top:18px; }
</style>
</head>
<body>
<header>
  <h1>Vela · Collabs Apply</h1>
  <div class="sub">Tạo lúc __GENERATED__ · dữ liệu SQLite local · bấm mỗi số để xem danh sách brand</div>
</header>
<main>
  <div class="cards" id="cards"></div>
  <section class="box">
    <h2>Tài khoản Collabs <span class="muted" id="accountsHint"></span></h2>
    <table><thead><tr>
      <th>ID</th><th>Instagram</th><th>IG stage</th><th>Persona</th><th class="num">Quota tuần</th>
      <th class="num">Đã gửi</th><th class="num">Được duyệt</th><th class="num">Link</th><th>Trạng thái</th>
    </tr></thead><tbody id="accounts"></tbody></table>
  </section>
  <section class="box">
    <h2>Theo tuần <span class="muted">cohort gửi application · recycle khi hết pool</span></h2>
    <table><thead><tr><th>Tuần</th><th class="num">Application</th><th class="num">Brand</th>
      <th class="num">Được duyệt</th><th class="num">Từ chối</th></tr></thead>
    <tbody id="cohorts"></tbody></table>
  </section>
  <section class="box detail" id="panel" hidden>
    <h2><span id="panelTitle">Danh sách</span>
      <span class="tools"><input type="search" id="filter" placeholder="Lọc theo tên brand..."></span></h2>
    <div id="panelBody"></div>
  </section>
  <section class="box">
    <h2>Hoạt động gần nhất <span class="muted">survey · draft · apply · sync</span></h2>
    <table><thead><tr><th>Lúc</th><th>ID</th><th>Brand</th><th>Bước</th><th>Kết quả</th><th>Chi tiết</th></tr></thead>
    <tbody id="attempts"></tbody></table>
  </section>
  <div class="footer">Nguồn: <code>.local/vela.sqlite3</code> · policy __POLICY__ · quota là cửa sổ 7 ngày
    (API submittedApplications + đếm local, lấy mức cao hơn) · brand đã recycle: <span id="recycled">0</span>
    · brand lỗi form: <span id="closedCount">0</span> closed, <span id="invalidCount">0</span> invalid,
    <span id="mismatchCount">0</span> mismatch.</div>
</main>
<script>
const DATA = __DATA__;
const el = (id) => document.getElementById(id);
const fmt = (n) => (n === null || n === undefined) ? '—' : Number(n).toLocaleString('vi-VN');
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let currentRows = [], currentKind = 'brand';

function pill(status) {
  const s = String(status || '').toLowerCase();
  const cls = s.includes('approv') || s === 'submitted' ? 'ok' : (s.includes('declin') ? 'bad' : (s.includes('survey') ? '' : 'warn'));
  return `<span class="pill ${cls}">${esc(status || '—')}</span>`;
}

const CARDS = [
  {k:'all', label:'Tổng brand', cls:'', value: d=>d.summary.brands, hint:'catalog gốc'},
  {k:'eligible', label:'Pool apply', cls:'blue', value: d=>d.summary.eligible, hint:'allowed only'},
  {k:'restricted', label:'Cần review', cls:'amber', value: d=>d.summary.restricted, hint:'policy restricted'},
  {k:'prohibited', label:'Đã loại', cls:'red', value: d=>d.summary.prohibited, hint:'Google Ads prohibited'},
  {k:'surveyed', label:'Đã khảo sát', cls:'violet', value: d=>d.summary.surveyed, hint:'đã đọc form'},
  {k:'sent', label:'Application đã gửi', cls:'blue', value: d=>d.summary.sent, hint:'tổng đã nộp'},
  {k:'approved', label:'Đã được duyệt', cls:'green', value: d=>d.summary.approved, hint:'brand đã duyệt'},
  {k:'links', label:'Có affiliate link', cls:'green', value: d=>d.summary.with_link, hint:'sẵn sàng chạy ads'},
];

function renderCards() {
  el('cards').innerHTML = CARDS.map(c => `
    <div class="card ${c.cls}" data-view="${c.k}">
      <div class="n">${fmt(c.value(DATA))}</div>
      <div class="l">${esc(c.label)}</div>
      <div class="h">${esc(c.hint)}</div>
    </div>`).join('');
  el('cards').querySelectorAll('.card').forEach(card => {
    card.onclick = () => { setActive(card); openView(card.dataset.view); };
  });
}
function setActive(node) {
  el('cards').querySelectorAll('.card').forEach(c => c.classList.remove('active'));
  if (node) node.classList.add('active');
}

function normalize(row) {
  if (row.brand_id) return row;
  return {brand_id: row.id, name: row.name, product_category: row.product_category,
          policy_status: row.policy_status,
          state: row.state || (row.approved_accounts ? 'approved' : row.survey_state) || '',
          accounts: row.accounts ?? '—', link: row.link || '',
          updated_at: row.updated_at || row.submitted_at || row.survey_at || ''};
}

function brandRows(input) {
  const rows = input.map(normalize);
  currentKind = 'brand'; currentRows = rows;
  if (!rows.length) return '<div class="empty">Chưa có brand nào trong nhóm này.</div>';
  return `<table><thead><tr><th>Brand</th><th>Ngành</th><th>Policy</th><th>Trạng thái</th>
    <th class="num">Tài khoản</th><th>Link</th><th>Cập nhật</th></tr></thead><tbody>
    ${rows.map(r => `<tr class="flat">
      <td>${esc(r.name)}${r.brand_id ? `<div class="muted"><code>${esc(r.brand_id)}</code></div>` : ''}</td>
      <td>${esc(r.product_category || '—')}</td>
      <td>${pill(r.policy_status || '')}</td>
      <td>${pill(r.state || '')}${r.reason ? `<div class="muted">${esc(r.reason)}</div>` : ''}</td>
      <td class="num">${r.accounts ?? '—'}</td>
      <td>${r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener">mở link</a>` : '—'}</td>
      <td class="muted">${esc((r.updated_at || r.submitted_at || r.survey_at || '').slice(0, 19))}</td>
    </tr>`).join('')}</tbody></table>`;
}

function openView(view) {
  let title = '', body = '';
  if (view === 'all') {
    title = 'Brand theo ngành hàng';
    const rows = DATA.categories;
    body = `<div class="muted" style="padding:0 16px 10px">Bảng phân bố ngành hàng. Bấm một dòng để lọc brand theo ngành.</div>
      <table><thead><tr><th>Ngành</th><th>Policy</th><th class="num">Brand</th></tr></thead><tbody>
      ${rows.map(r => `<tr data-cat="${esc(r.category)}"><td>${esc(r.category)}</td><td>${pill(r.policy_status)}</td><td class="num">${fmt(r.brands)}</td></tr>`).join('')}
      </tbody></table>`;
  } else if (view === 'eligible') {
    title = 'Pool apply · allowed và chưa có account nào nộp';
    body = brandRows(DATA.catalog.filter(r => r.policy_status === 'allowed'
      && !r.applied && !r.approved));
  } else if (view === 'restricted' || view === 'prohibited' || view === 'unknown') {
    title = view === 'restricted' ? 'Brand cần review policy (không nằm trong pool apply)'
      : (view === 'prohibited' ? 'Brand đã loại (Google Ads prohibited)' : 'Brand chưa rõ ngành');
    body = brandRows(DATA.catalog.filter(r => r.policy_status === view));
  } else if (view === 'surveyed') {
    title = 'Brand đã khảo sát form';
    body = brandRows(DATA.surveyed_brands.map(r => ({...r, state: 'surveyed'})));
  } else if (view === 'sent') {
    title = 'Brand đã gửi application';
    body = brandRows(DATA.applied_brands);
  } else if (view === 'approved') {
    title = 'Brand đã được duyệt';
    body = brandRows(DATA.applied_brands.filter(r => (r.approved_accounts || 0) > 0));
  } else if (view === 'links') {
    title = 'Brand có affiliate link';
    body = brandRows(DATA.applied_brands.filter(r => r.link));
  }
  el('panelTitle').textContent = title;
  el('panelBody').innerHTML = body;
  el('panel').hidden = false;
  el('filter').value = '';
  if (view === 'all') {
    el('panelBody').querySelectorAll('tr[data-cat]').forEach(row => {
      row.onclick = () => {
        const category = row.dataset.cat;
        el('panelTitle').textContent = 'Brand · ' + category;
        el('panelBody').innerHTML = brandRows(DATA.catalog.filter(r => r.product_category === category));
        el('filter').value = '';
      };
    });
  }
  el('panel').scrollIntoView({behavior: 'smooth', block: 'start'});
}

function openAccount(account) {
  const q = account.quota || {};
  el('panelTitle').textContent = `Tài khoản ${String(account.identity_id).padStart(4, '0')} · @${account.handle}`;
  const sent = account.submitted_brands || [];
  const approved = account.approved_brands || [];
  const row = (r) => `<tr class="flat"><td>${esc(r.name)}</td><td>${esc(r.product_category || '—')}</td>
      <td>${pill(r.state || 'approved')}</td><td>${r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener">link</a>` : '—'}</td>
      <td class="muted">${esc((r.submitted_at || r.updated_at || '').slice(0, 19))}</td></tr>`;
  el('panelBody').innerHTML = `
    <div class="account-meta">IG ${esc(account.ig_stage || '—')} · persona ${esc(account.persona_key || '—')} ·
      quota ${fmt(q.remaining)}/${fmt(q.limit)} · đã gửi ${fmt(account.applications)} · duyệt ${fmt(account.approved)}</div>
    <div class="cols">
      <div><h2>Đã gửi application (${sent.length})</h2>
        ${sent.length ? `<table><thead><tr><th>Brand</th><th>Ngành</th><th>Trạng thái</th><th>Link</th><th>Ngày</th></tr></thead><tbody>${sent.map(row).join('')}</tbody></table>` : '<div class="empty">Chưa gửi brand nào.</div>'}
      </div>
      <div><h2>Đã được duyệt (${approved.length})</h2>
        ${approved.length ? `<table><thead><tr><th>Brand</th><th>Ngành</th><th>Trạng thái</th><th>Link</th><th>Ngày</th></tr></thead><tbody>${approved.map(row).join('')}</tbody></table>` : '<div class="empty">Chưa có brand nào duyệt.</div>'}
      </div>
    </div>`;
  el('panel').hidden = false;
  el('filter').value = '';
  el('panel').scrollIntoView({behavior: 'smooth', block: 'start'});
}

function renderAccounts() {
  const rows = DATA.accounts;
  el('accountsHint').textContent = `${rows.length} tài khoản đã đồng bộ`;
  el('accounts').innerHTML = rows.map(a => {
    const q = a.quota || {};
    const status = a.incident ? `<span class="pill bad">${esc(a.incident.reason)}</span>`
      : (a.ig_stage === 'waitlist_ineligible' ? '<span class="pill ok">IG connected</span>'
      : `<span class="pill warn">${esc(a.ig_stage || 'chưa rõ')}</span>`);
    return `<tr data-id="${a.identity_id}">
      <td><code>${String(a.identity_id).padStart(4, '0')}</code></td>
      <td>@${esc(a.handle || '—')}</td><td>${esc(a.ig_stage || '—')}</td>
      <td class="muted">${esc(a.persona_key || '—')}</td>
      <td class="num">${fmt(q.remaining)}/${fmt(q.limit)}</td>
      <td class="num">${fmt(a.applications)}</td><td class="num">${fmt(a.approved)}</td>
      <td class="num">${fmt(a.with_link)}</td><td>${status}</td></tr>`;
  }).join('');
  el('accounts').querySelectorAll('tr[data-id]').forEach(row => {
    row.onclick = () => {
      const account = DATA.accounts.find(a => String(a.identity_id) === row.dataset.id);
      openAccount(account);
    };
  });
}

function renderAttempts() {
  el('attempts').innerHTML = (DATA.attempts || []).slice(0, 40).map(a => `<tr class="flat">
    <td class="muted">${esc((a.at || '').replace('T', ' ').slice(0, 19))}</td>
    <td>${String(a.identity_id).padStart(4, '0')}</td>
    <td>${esc(a.brand_name || a.brand_id || '—')}</td>
    <td>${esc(a.action)}</td><td>${pill(a.outcome === 'ok' ? 'ok' : a.outcome)}</td>
    <td class="muted">${esc((a.detail || a.reason || '').slice(0, 90))}</td></tr>`).join('')
    || '<tr class="flat"><td colspan="6" class="muted">Chưa có hoạt động.</td></tr>';
}

function renderCohorts() {
  const rows = DATA.cohorts || [];
  el('cohorts').innerHTML = rows.map(r => `<tr class="flat">
    <td><code>${esc(r.cohort_week)}</code></td>
    <td class="num">${fmt(r.sent)}</td><td class="num">${fmt(r.brands)}</td>
    <td class="num">${fmt(r.approved)}</td><td class="num">${fmt(r.declined)}</td>
    </tr>`).join('') || '<tr class="flat"><td colspan="5" class="muted">Chưa có application theo tuần.</td></tr>';
}

el('filter').addEventListener('input', (event) => {
  const text = event.target.value.trim().toLowerCase();
  if (!text || currentKind !== 'brand') return;
  const filtered = currentRows.filter(row => JSON.stringify(row).toLowerCase().includes(text));
  const holder = document.createElement('div');
  holder.innerHTML = brandRows(filtered);
  el('panelBody').innerHTML = holder.innerHTML;
});

renderCards(); renderAccounts(); renderCohorts(); renderAttempts();
document.getElementById('recycled').textContent = fmt((DATA.summary || {}).recycled_brands || 0);
document.getElementById('closedCount').textContent = fmt((DATA.summary || {}).closed || 0);
document.getElementById('invalidCount').textContent = fmt((DATA.summary || {}).invalid || 0);
document.getElementById('mismatchCount').textContent = fmt((DATA.summary || {}).mismatch || 0);
</script>
</body>
</html>
"""


def build(db, live=False):
    data = applystore.dashboard(db)
    json_text = json.dumps(data, ensure_ascii=False, default=str)
    json_text = json_text.replace("</", "<\\/")
    page = (TEMPLATE.replace("__DATA__", json_text)
            .replace("__GENERATED__", html.escape(data["generated_at"]))
            .replace("__POLICY__", "2026-11-30"))
    if live:
        page = page.replace(
            "</body>",
            "<script>setTimeout(function(){location.reload();},45000);</script></body>")
        page = page.replace("bấm mỗi số để xem danh sách brand",
                            "live · tự làm mới mỗi 45 giây · bấm mỗi số để xem danh sách brand")
    return data, page


class Handler(BaseHTTPRequestHandler):
    """Read-only local dashboard; binds to 127.0.0.1 only."""

    def _send(self, code, body, content_type):
        payload = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        try:
            if path in {"/", "/index.html"}:
                with state.open_catalog() as db:
                    _, page = build(db, live=True)
                self._send(200, page, "text/html; charset=utf-8")
            elif path == "/api/summary.json":
                with state.open_catalog() as db:
                    data = applystore.dashboard(db)
                payload = {"generated_at": data["generated_at"], "summary": data["summary"],
                           "accounts": [{key: value for key, value in account.items()
                                         if key not in {"submitted_brands", "approved_brands"}}
                                        for account in data["accounts"]]}
                self._send(200, json.dumps(payload, ensure_ascii=False), "application/json")
            elif path == "/api/dashboard.json":
                with state.open_catalog() as db:
                    data = applystore.dashboard(db)
                self._send(200, json.dumps(data, ensure_ascii=False), "application/json")
            else:
                self._send(404, "not found", "text/plain; charset=utf-8")
        except Exception as error:  # noqa: BLE001 - report, never leak a traceback page
            self._send(500, f"dashboard error: {type(error).__name__}",
                       "text/plain; charset=utf-8")

    def log_message(self, *args):
        return


def serve(port=8788, open_browser=False):
    server = ThreadingHTTPServer(("127.0.0.1", int(port)), Handler)
    url = f"http://127.0.0.1:{int(port)}/"
    print(json.dumps({"serving": url, "mode": "live", "refresh_seconds": 45}))
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=config.REPORTS_DIR / "dashboard.html")
    parser.add_argument("--json-output", type=Path, default=config.REPORTS_DIR / "dashboard.json")
    parser.add_argument("--serve", action="store_true",
                        help="serve a live dashboard on 127.0.0.1 (refresh every 45s)")
    parser.add_argument("--port", type=int, default=8788)
    parser.add_argument("--open", action="store_true", help="open the page in the default browser")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    if args.serve:
        return serve(args.port, args.open)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    with state.open_catalog() as db:
        data, page = build(db)
    args.json_output.parent.mkdir(parents=True, exist_ok=True)
    args.json_output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    args.output.write_text(page, encoding="utf-8")
    if args.open:
        webbrowser.open(args.output.resolve().as_uri())
    if not args.quiet:
        summary = data["summary"]
        print(json.dumps({
            "html": str(args.output), "json": str(args.json_output),
            "brands": summary["brands"], "eligible": summary["eligible"],
            "prohibited": summary["prohibited"], "surveyed": summary["surveyed"],
            "sent": summary["sent"], "approved": summary["approved"],
            "with_link": summary["with_link"], "accounts": summary["creators"],
        }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

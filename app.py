import os
import time
from flask import Flask, request, jsonify

app = Flask(__name__)
messages = []
next_id = 1

PAGE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>شات مفتوح</title>
<style>body{font-family:sans-serif;max-width:700px;margin:20px auto;padding:0 12px;background:#f5f5f5}#msgs{background:#fff;border:1px solid #ddd;height:60vh;overflow:auto;padding:10px;border-radius:8px}.m{margin:8px 0}.n{font-weight:bold;color:#2563eb}input{padding:10px;border:1px solid #ccc;border-radius:6px}#text{flex:1}button{padding:10px 18px;background:#2563eb;color:#fff;border:0;border-radius:6px;cursor:pointer}.row{margin-top:10px;display:flex;gap:8px}</style>
</head><body>
<h2>💬 شات مفتوح</h2>
<div id="msgs"></div>
<div class="row"><input id="name" placeholder="اسمك" maxlength="50"><input id="text" placeholder="اكتب رسالتك..." maxlength="2000"><button id="send">إرسال</button></div>
<script>
let last = 0;
const msgs = document.getElementById('msgs');
async function load() {
  try {
    const r = await fetch('/api/messages?after=' + last);
    const d = await r.json();
    for (const m of d.messages) {
      last = Math.max(last, m.id);
      const div = document.createElement('div'); div.className = 'm';
      const n = document.createElement('span'); n.className = 'n'; n.textContent = m.name + ': ';
      const t = document.createElement('span'); t.textContent = m.text;
      div.appendChild(n); div.appendChild(t); msgs.appendChild(div);
    }
    if (d.messages.length) msgs.scrollTop = msgs.scrollHeight;
  } catch (e) {}
}
async function send() {
  const name = document.getElementById('name').value.trim() || 'زائر';
  const textEl = document.getElementById('text');
  const text = textEl.value.trim();
  if (!text) return;
  textEl.value = '';
  await fetch('/api/messages', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: name, text: text})});
  load();
}
document.getElementById('send').onclick = send;
document.getElementById('text').addEventListener('keydown', e => { if (e.key === 'Enter') send(); });
load();
setInterval(load, 2000);
</script></body></html>"""


@app.route('/')
def index():
    return PAGE


@app.route('/api/messages', methods=['GET'])
def get_messages():
    try:
        after = int(request.args.get('after', 0))
    except (TypeError, ValueError):
        after = 0
    return jsonify(messages=[m for m in messages if m['id'] > after])


@app.route('/api/messages', methods=['POST'])
def post_message():
    global next_id
    data = request.get_json(silent=True) or {}
    name = str(data.get('name') or 'زائر')[:50]
    text = str(data.get('text') or '')[:2000]
    if not text.strip():
        return jsonify(ok=False, error='empty'), 400
    msg = {'id': next_id, 'name': name, 'text': text, 'ts': time.time()}
    next_id += 1
    messages.append(msg)
    del messages[:-500]
    return jsonify(ok=True, message=msg)


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 10000)))

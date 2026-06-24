import urllib.request, json

req = urllib.request.Request('http://127.0.0.1:8765/api/status')
with urllib.request.urlopen(req) as resp:
    data = json.loads(resp.read().decode('utf-8'))
    logs = data.get('recent_logs', [])
    print('=== 最近日志 ===')
    for log in logs[-20:]:
        print(log['time'] + ' - ' + log['msg'])

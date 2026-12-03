"""Standalone fake `codex app-server`: reads JSON-RPC requests on stdin, writes schema-shaped
responses on stdout. Used only by tests/test_codex_adapter.py — never spawned by the real app."""
import json
import sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    method, req_id = req['method'], req['id']
    if method == 'account/read':
        result = {'account': {'id': 'acct_fake', 'plan': 'chatgpt-plus'}}
    elif method == 'account/rateLimits/read':
        result = {'rateLimits': {'primary': {'usedPercent': 12, 'resetsAt': '2026-12-04T00:00:00Z'}}}
    elif method == 'thread/start':
        result = {'threadId': 'thread_fake_1'}
    elif method == 'turn/start':
        result = {'turnId': 'turn_fake_1'}
    elif method == 'turn/interrupt':
        result = {'status': 'interrupted'}
    elif method == 'slow/method':
        continue  # deliberately never respond, to exercise the client's timeout path
    else:
        print(json.dumps({'jsonrpc': '2.0', 'id': req_id, 'error': {'code': -32601, 'message': 'method not found'}}), flush=True)
        continue
    print(json.dumps({'jsonrpc': '2.0', 'id': req_id, 'result': result}), flush=True)

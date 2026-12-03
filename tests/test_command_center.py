"""V60 HTTP/security/data regressions; synthetic workspace, no inference."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import studio as S
import command_center as C

assert C.redact({'access_token': 'secret', 'note': 'password=secret Bearer abc sk-abcdefghijk'}) == {
    'access_token': '[redacted]', 'note': 'password=[redacted] Bearer [redacted] [redacted]'}
with patch.object(C.shutil, 'which', return_value=None), patch.object(C, '_find_codex', return_value=None):
    C._accounts = None
    assert all(a['status'] == 'unknown' for a in C.account_status())
with patch.object(C.shutil, 'which', return_value='native.exe'), patch.object(C, '_find_codex', return_value='native.exe'), \
     patch.object(C.subprocess, 'run', side_effect=subprocess.TimeoutExpired('native', 8)) as call:
    C._accounts = None
    assert all(a['status'] == 'unknown' for a in C.account_status())
    C.account_status()
    assert call.call_count == 2  # cached failures, no subprocess storm
    assert all(not x.kwargs['shell'] for x in call.call_args_list)
for malformed in ('[]', 'null', 'not json'):
    with patch.object(C.shutil, 'which', return_value='native.exe'), patch.object(C, '_find_codex', return_value='native.exe'), \
         patch.object(C.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, malformed, '')):
        C._accounts = None
        assert C.account_status()[1]['status'] == 'unknown'
# _find_codex itself: must not touch shutil.which's mock-ability for 'claude', and must resolve
# only existing files without ever touching PATH.
with patch.object(C.shutil, 'which', return_value=None), patch.object(C.Path, 'home', return_value=Path('/does/not/exist')), \
     patch.dict(C.os.environ, {'LOCALAPPDATA': '/does/not/exist/either'}):
    assert C._find_codex() is None
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    S.ROOT = root; S.CAMPAIGNS = root / 'campaigns'; S.RUNS = root / 'work/runs'
    cfg = S.CAMPAIGNS / 'demo/config'; cfg.mkdir(parents=True)
    (cfg / 'campaign.json').write_text(json.dumps({'id':'demo','name':'Example','status':'ACTIVE','production_allowed':False,'mode':'CONTROLLED PILOT','payout':{'per_1k_eligible_views':.5},'pilot':{'max_outputs':2},'api_key':'secret'}))
    (cfg / 'clips.json').write_text('[]')
    assets = cfg.parent / 'assets'; assets.mkdir()
    (assets / 'source.zip.crdownload').write_bytes(b'incomplete')
    run = S.RUNS / 'example'; (run / 'polished').mkdir(parents=True)
    (run / 'run.json').write_text('{"campaign":"demo"}')
    (run / 'polished/review.mp4').write_bytes(b'0123456789')
    (root / 'V58-TYR-HANDOFF.md').write_text('Checkpoint')
    original = (cfg / 'campaign.json').read_bytes()
    with patch.object(S.os, 'startfile') as opened:
        assert S.open_folder({'campaign':'demo','which':'campaign'}) is None
        assert opened.call_count == 1
        assert S.open_folder({'campaign':'../outside','which':'campaign'})
        assert S.open_folder({'campaign':'demo','which':'arbitrary'})
        assert opened.call_count == 1
    result = C.snapshot(root, [], [run])
    assert result['campaigns'][0]['production_allowed'] is False
    assert result['history'][0]['candidates'] is None
    assert result['history'][0]['drafts'] == 1
    assert result['campaigns'][0]['manifest'] is None
    assert result['campaigns'][0]['pending_downloads'] == 1
    assert result['campaigns'][0]['local_assets'] == []
    assert 'secret' not in json.dumps(result)
    assert C.document(root, '../outside') is None
    with S.ThreadingHTTPServer((S.HOST, 0), S.Handler) as server:
        S.PORT = server.server_port
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        base = f'http://{S.HOST}:{S.PORT}'
        def request(path, body=None, headers=None):
            data = json.dumps(body).encode() if body is not None else None
            try:
                with urlopen(Request(base+path,data=data,headers=headers or {})) as r:
                    return r.status, r.read()
            except HTTPError as e:
                return e.code, e.read()
        try:
            assert request('/api/command-center')[0] == 200
            assert request('/api/command-center', headers={'Host':'evil.example'})[0] == 403
            assert request('/api/command-center', headers={'Sec-Fetch-Site':'cross-site'})[0] == 403
            assert request('/api/command-center', headers={'Origin':'https://evil.example'})[0] == 403
            assert request('/.env')[0] == 404
            assert request('/command-center.js')[0] == 200
            assert request('/command-center.css')[0] == 200
            assert request('/run/example/polished/%2e%2e/.env')[0] == 404
            payload={'run':'example','file':'/run/example/polished/review.mp4','note':'A real edit request'}
            headers={'Content-Type':'application/json'}
            assert request('/api/edit-request',payload,headers)[0] == 403
            headers['X-Studio-Session']=S.SESSION
            assert request('/api/edit-request',payload,{**headers,'X-Studio-Session':'old-session'})[0] == 403
            assert request('/api/edit-request',payload,{**headers,'Origin':'https://evil.example'})[0] == 403
            assert request('/api/edit-request',payload,headers)[0] == 201
            assert request('/api/edit-request',[],headers)[0] == 400
            assert request('/api/execute',payload,headers)[0] == 403
            assert request('/api/publish',payload,headers)[0] == 403
            assert json.loads((run/'edit-requests.jsonl').read_text())['note']==payload['note']
            status,body=request('/run/example/polished/review.mp4',headers={'Range':'bytes=2-5'})
            assert status==206 and body==b'2345'
            assert (cfg/'campaign.json').read_bytes()==original
        finally:
            server.shutdown();thread.join()
print('Command Center data, account failure/cache, CSRF, origin, path, media, edit requests and no-execution checks passed')

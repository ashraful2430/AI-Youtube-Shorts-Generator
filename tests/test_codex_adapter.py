"""Gate B: codex_adapter.py exercised against a fake stdio process only. No real codex binary is
spawned by this test, and codex_adapter is not imported by command_center.py or studio.py yet."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import codex_adapter as A

FAKE = [sys.executable, str(Path(__file__).resolve().parent / 'fixtures' / 'fake_app_server.py')]

proc = A.CodexProcess(FAKE[0], args=FAKE[1:], timeout=3)
proc.start()
try:
    method, params = A.account_read()
    result = proc.request(method, params)
    assert result['account']['plan'] == 'chatgpt-plus'

    method, params = A.account_rate_limits_read()
    result = proc.request(method, params)
    assert result['rateLimits']['primary']['usedPercent'] == 12

    method, params = A.thread_start('/tmp/example')
    result = proc.request(method, params)
    thread_id = result['threadId']
    assert thread_id == 'thread_fake_1'

    method, params = A.turn_start(thread_id, 'summarize the campaign brief')
    result = proc.request(method, params)
    turn_id = result['turnId']
    assert turn_id == 'turn_fake_1'

    method, params = A.turn_interrupt(thread_id, turn_id)
    result = proc.request(method, params)
    assert result['status'] == 'interrupted'

    # unknown method -> JSON-RPC error surfaces as CodexProtocolError, not a silent None
    try:
        proc.request('not/a/real/method', {})
        raise AssertionError('expected CodexProtocolError')
    except A.CodexProtocolError:
        pass

    # a request the fake server never answers must time out, not hang forever
    try:
        proc.request('slow/method', {})
        raise AssertionError('expected TimeoutError')
    except TimeoutError:
        pass
finally:
    proc.stop()

assert proc._proc is None, 'stop() must actually release the child process'
print('codex adapter checks passed against a fake app-server (no real codex process spawned)')

"""Gate B scaffolding only: a thin JSON-RPC client for the Codex app-server protocol.

Method names (thread/start, thread/resume, turn/start, turn/interrupt, account/read,
account/rateLimits/read) are verified against the real installed 0.167.0-alpha.4.1 binary's own
`codex app-server generate-json-schema` output, not assumed from any brief. See
work/runs/v61b-ui-fixes-20261203/analysis/codex-schema/ for the generated schema this was checked
against.

Nothing here spawns a real `codex app-server` process from Studio yet — command_center.py doesn't
import this module. Exercise it with tests/test_codex_adapter.py's fake stdio process only. Enabling
real task submission from the UI is a separate, later change.
"""
import json
import queue
import subprocess
import threading
import time


class CodexProtocolError(RuntimeError):
    pass


class CodexProcess:
    """Owns one `codex app-server` child process over stdio JSONL. The caller decides when to
    start/stop it; nothing here runs automatically on import."""

    def __init__(self, binary, args=('app-server',), timeout=10):
        self.binary = binary
        self.args = args
        self.timeout = timeout
        self._proc = None
        self._reader = None
        self._pending = {}
        self._lock = threading.Lock()
        self._next_id = 1
        self.notifications = queue.Queue()

    def start(self):
        if self._proc is not None:
            raise CodexProtocolError('already started')
        self._proc = subprocess.Popen(
            [self.binary, *self.args],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, bufsize=1, shell=False,
            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
        )
        self._reader = threading.Thread(target=self._read_loop, daemon=True)
        self._reader.start()

    def _read_loop(self):
        proc = self._proc
        for line in iter(proc.stdout.readline, ''):
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if 'id' in msg and ('result' in msg or 'error' in msg):
                with self._lock:
                    fut = self._pending.pop(msg['id'], None)
                if fut is not None:
                    fut.put(msg)
            elif 'method' in msg and 'id' not in msg:
                self.notifications.put(msg)
            # requests FROM the server (approvals) aren't handled by this scaffold yet.

    def request(self, method, params=None):
        if self._proc is None:
            raise CodexProtocolError('process not started')
        req_id = self._next_id
        self._next_id += 1
        fut = queue.Queue(maxsize=1)
        with self._lock:
            self._pending[req_id] = fut
        payload = {'jsonrpc': '2.0', 'id': req_id, 'method': method, 'params': params or {}}
        self._proc.stdin.write(json.dumps(payload) + '\n')
        self._proc.stdin.flush()
        try:
            msg = fut.get(timeout=self.timeout)
        except queue.Empty:
            with self._lock:
                self._pending.pop(req_id, None)
            raise TimeoutError(f'{method} timed out after {self.timeout}s')
        if 'error' in msg:
            raise CodexProtocolError(f"{method} -> {msg['error']}")
        return msg['result']

    def stop(self):
        if self._proc is None:
            return
        try:
            self._proc.stdin.close()
        except (OSError, ValueError):
            pass
        try:
            self._proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.wait(timeout=5)
        if self._reader:
            self._reader.join(timeout=2)
        self._proc = None


# Thin request builders — kept separate from CodexProcess so they're trivially unit-testable
# without a subprocess at all, and so a future real UI call site has one obvious place to build
# a request body consistently.

def account_read():
    return 'account/read', {}


def account_rate_limits_read():
    return 'account/rateLimits/read', {}


def thread_start(cwd):
    return 'thread/start', {'cwd': cwd}


def thread_resume(thread_id):
    return 'thread/resume', {'threadId': thread_id}


def turn_start(thread_id, input_text):
    return 'turn/start', {'threadId': thread_id, 'input': [{'type': 'input_text', 'text': input_text}]}


def turn_interrupt(thread_id, turn_id):
    return 'turn/interrupt', {'threadId': thread_id, 'turnId': turn_id}

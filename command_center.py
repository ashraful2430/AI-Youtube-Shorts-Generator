"""Read-only Command Center data. No model calls or campaign writes."""
import ctypes
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

_accounts = None
_checked = 0
_lock = threading.Lock()


def _find_codex():
    """codex isn't on PATH on this machine (verified 2026-12-03); it's installed but only
    reachable via its known native-app and app-server-plugin locations. Read-only resolution,
    no PATH changes, no reinstall."""
    on_path = shutil.which('codex')
    if on_path:
        return on_path
    home = Path.home()
    candidates = [home / '.codex' / 'plugins' / '.plugin-appserver' / 'codex.exe']
    local_app_data = os.environ.get('LOCALAPPDATA')
    if local_app_data:
        candidates += sorted(Path(local_app_data).glob('OpenAI/Codex/bin/*/codex.exe'))
    for c in candidates:
        if c.is_file():
            return str(c)
    return None


def redact(value):
    if isinstance(value, dict):
        return {k: ('[redacted]' if re.search(r'token|secret|password|api.?key|authorization|cookie|email', k, re.I) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value[:200]]
    if isinstance(value, str):
        value = re.sub(r'(?i)(bearer\s+)[\w.\-]+', r'\1[redacted]', value)
        value = re.sub(r'\b(?:sk-[\w-]{8,}|eyJ[\w-]+\.[\w-]+\.[\w-]+)\b', '[redacted]', value)
        value = re.sub(r'(?i)((?:api[_-]?key|access[_-]?token|refresh[_-]?token|password|secret)\s*[=:]\s*)[^\s,;]+', r'\1[redacted]', value)
        return value[:32000]
    return value


def read_json(path, default=None):
    try:
        if path.stat().st_size > 2_000_000:
            return default
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return default


def document(root, relative):
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()):
        return None
    try:
        with path.open('r', encoding='utf-8-sig') as f:
            return redact(f.read(32000))
    except (OSError, UnicodeError):
        return None


def account_status():
    global _accounts, _checked
    with _lock:
        if _accounts is not None and time.monotonic() - _checked < 300:
            return _accounts
        result = []
        for agent in ('codex', 'claude'):
            item = {'agent': agent, 'status': 'unknown', 'version': None, 'quota': None, 'checked_at': time.time()}
            binary = _find_codex() if agent == 'codex' else shutil.which(agent)
            if not binary:
                item['detail'] = 'CLI not found'
            else:
                def call(args):
                    return subprocess.run([binary, *args], stdin=subprocess.DEVNULL, capture_output=True,
                                          text=True, errors='replace', timeout=8, shell=False,
                                          creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                try:
                    version = call(['--version'])
                    match = re.search(r'\d+\.\d+\.\d+[\w.\-]*', version.stdout)
                    item['version'] = match.group() if match else None
                    status = call(['login', 'status'] if agent == 'codex' else ['auth', 'status', '--json'])
                    if agent == 'codex':
                        output = status.stdout + status.stderr
                        if status.returncode == 0 and 'Logged in using ChatGPT' in output:
                            item.update(status='connected', detail='ChatGPT native login')
                        elif 'Not logged in' in output:
                            item.update(status='disconnected', detail='Sign in through the native CLI')
                        else:
                            item['detail'] = 'Subscription login not confirmed'
                    else:
                        info = json.loads(status.stdout)
                        if not isinstance(info, dict) or status.returncode != 0:
                            raise ValueError('Invalid native status response')
                        if info.get('loggedIn') is True:
                            item.update(status='connected', detail='Native Claude login')
                        elif info.get('loggedIn') is False:
                            item.update(status='disconnected', detail='Sign in through the native CLI')
                except (OSError, ValueError, subprocess.TimeoutExpired):
                    item['detail'] = 'Status check unavailable; no inference attempted'
            result.append(item)
        _accounts, _checked = result, time.monotonic()
        return result


def system_status(root):
    usage = shutil.disk_usage(root)
    result = {'disk_free': usage.free, 'disk_total': usage.total, 'ram_free': None, 'ram_total': None,
              'cpu_percent': None, 'server': 'online', 'refreshed_at': time.time()}
    if os.name == 'nt':
        class Memory(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(name, ctypes.c_ulonglong) for name in
                        ('total', 'available', 'page_total', 'page_available', 'virtual_total', 'virtual_available', 'extended')]
        memory = Memory()
        memory.length = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            result.update(ram_free=memory.available, ram_total=memory.total, ram_used_percent=memory.load)
    return result


def snapshot(root, jobs, run_roots):
    campaigns = []
    for path in sorted((root / 'campaigns').glob('*/config/campaign.json')):
        cfg = read_json(path, {})
        cid = path.parent.parent.name
        if not isinstance(cfg, dict) or cfg.get('id') != cid or not re.fullmatch(r'[a-z0-9][a-z0-9-]*', cid):
            continue
        keys = ('id', 'name', 'status', 'mode', 'pilot', 'production_allowed', 'production_hold_reason', 'campaign_url',
                'payout', 'platforms', 'blockers', 'rules_manual', 'rules_verified', 'content_rules', 'account_requirement',
                'sources_allowed', 'caption', 'render', 'minimum_engagement_percent', 'likes_visible', 'first_post')
        item = {k: cfg.get(k) for k in keys}
        base = path.parent.parent
        rules = read_json(root / 'AI-Youtube-Shorts-Generator/campaigns' / f'{cid}.rules.json', {})
        rules = rules if isinstance(rules, dict) else {}
        item['rules'] = rules
        item['brief'] = (rules or {}).get('supplied_written_requirements') or '\n'.join(cfg.get('content_rules', [])) or None
        item['manifest'] = read_json(base / 'sources/asset-manifest.json')
        item['locations'] = [str(base.relative_to(root) / d) for d in ('sources', 'downloads', 'assets', 'clips', 'analytics')]
        clips = read_json(base / 'config/clips.json', [])
        item['clips'] = clips if isinstance(clips, list) else []
        # Only metadata is inspected; incomplete downloads never count as usable media.
        media = []
        truncated = False
        pending_downloads = 0
        for folder in (base / 'assets', base / 'downloads', base / 'sources'):
            for current, dirs, files in os.walk(folder, followlinks=False):
                dirs[:] = [d for d in dirs if not (Path(current) / d).is_symlink()]
                for name in files:
                    p = Path(current) / name
                    if p.suffix.lower() in {'.crdownload', '.part'}:
                        pending_downloads += 1
                    if p.suffix.lower() in {'.mp4', '.webm', '.mov', '.png', '.jpg', '.wav', '.ttf', '.otf'} and not p.is_symlink():
                        media.append(str(p.relative_to(root)))
                    if len(media) >= 200:
                        truncated = True
                        break
                if truncated:
                    break
            if truncated:
                break
        item['local_assets'] = media
        item['pending_downloads'] = pending_downloads
        item['asset_inventory_truncated'] = truncated
        campaigns.append(item)
    history = []
    for folder in run_roots[:100]:
        meta = read_json(folder / 'run.json', {}) or {}
        candidates = read_json(folder / 'candidates.json')
        history.append({'id': folder.name, 'campaign': meta.get('campaign'), 'status': meta.get('status'),
                        'created': meta.get('created'), 'finished': meta.get('finished'),
                        'path': str(folder.relative_to(root)),
                        'candidates': len(candidates) if isinstance(candidates, list) else None,
                        'drafts': len(list((folder / 'polished').glob('*.mp4'))),
                        'source_assets': len(list((folder / 'input').glob('*.mp4')))})
    return redact({'system': system_status(root), 'campaigns': campaigns, 'history': history,
                   'jobs': [{k: j.get(k) for k in ('operation', 'run', 'state', 'started', 'ended', 'progress', 'output', 'error', 'events')} for j in jobs[:100]],
                   'checkpoint': document(root, 'V58-TYR-HANDOFF.md'),
                   'settings': {'root': str(root), 'campaigns': str(root / 'campaigns'), 'agent_execution': 'Unavailable in V60',
                                'publishing': 'No publishing or submission endpoints', 'paid_providers': 'No model/API calls in V60',
                                'logging': 'Existing job records; newest 100 jobs, at most 200 events per response',
                                'history_limit': 100}})

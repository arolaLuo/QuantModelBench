"""Chat Completions transport for the QMB judge gateway.

The key is read from QMB_API_KEY_FILE and passed to curl over a pipe; it never
reaches argv, a log, or a saved file.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlsplit


def check_gateway(api_base):
    """Require the caller to explicitly authorize the same HTTPS base."""
    approved = os.environ.get("QMB_JUDGE_API_BASE", "").rstrip("/")
    parsed = urlsplit(api_base)
    if (not approved or api_base.rstrip("/") != approved or
            parsed.scheme != "https" or not parsed.hostname or
            parsed.username is not None or parsed.query or parsed.fragment or
            any(c.isspace() for c in api_base)):
        raise ValueError("Set QMB_JUDGE_API_BASE to the approved HTTPS base without credentials or query parameters")


# The request budget includes JSON quoting and the system message.
MAX_REQUEST_CHARS = 600000

SECRET_RE = (r'(?:sk-|hf_)[A-Za-z0-9_-]{8,}', r'(?i)\bBearer\s+[A-Za-z0-9._~+/-]+=*',
             r'(?i)(?:api[_-]?key|password|secret|authorization)\s*[=:]\s*["\']?[^\s"\',}]+')

# The key lives in this process only. It can arrive from stdin (--key-stdin),
# which never touches disk, or from a mode-600 file for unattended runs.
_KEY = {'value': ''}


def set_key(value):
    _KEY['value'] = (value or '').strip()


def get_key():
    if _KEY['value']:
        return _KEY['value']
    path = os.environ.get('QMB_API_KEY_FILE')
    if path:
        text = Path(path).read_text().strip()
        if text:
            return text
    raise RuntimeError('No API key: pass --key-stdin or set QMB_API_KEY_FILE')


def redact(text, key=''):
    text = str(text)
    if key:
        text = text.replace(key, '[REDACTED]')
    for pattern in SECRET_RE:
        text = re.sub(pattern, '[REDACTED]', text)
    return text


def _gateway_error(status, raw, key):
    details = {}
    try:
        error = json.loads(raw).get('error', {})
        if isinstance(error, dict):
            for field in ('code', 'type', 'message'):
                value = error.get(field)
                if isinstance(value, (str, int)):
                    details[field] = redact(str(value), key)[:600 if field == 'message' else 100]
    except (ValueError, AttributeError):
        pass
    return 'Gateway HTTP error ' + status + (': ' + json.dumps(details, ensure_ascii=False) if details else '')


class ChatTransport:
    """One call per instance of call(); fresh context each pass."""

    def __init__(self, model, api_base, max_output_tokens=32768, request_timeout=900):
        self.model = model.removeprefix('openai/')
        self.url = api_base.rstrip('/') + '/chat/completions'
        check_gateway(api_base)
        self.max_output = int(max_output_tokens)
        self.request_timeout = int(request_timeout)
        self.audit = []

    async def call(self, prompt, system):
        key = get_key()
        if not key:
            raise RuntimeError('Empty API key file')
        body = json.dumps({'model': self.model,
                           'messages': [{'role': 'system', 'content': system},
                                        {'role': 'user', 'content': prompt}],
                           'stream': False, 'max_tokens': self.max_output, 'temperature': 0.2})
        if len(body) > MAX_REQUEST_CHARS:
            raise RuntimeError('Request exceeds input size budget: %d chars' % len(body))
        config = '\n'.join(['url = ' + json.dumps(self.url), 'request = "POST"',
                            'header = ' + json.dumps('Authorization: Bearer ' + key),
                            'header = "Content-Type: application/json"']) + '\n'
        cfg_read, cfg_write = os.pipe()
        try:
            os.write(cfg_write, config.encode())
        finally:
            os.close(cfg_write)
        try:
            proc = await asyncio.create_subprocess_exec(
                'curl', '--disable', '--silent', '--show-error', '--connect-timeout', '20',
                '--max-time', str(self.request_timeout), '--write-out', '\n%{http_code}',
                '--config', '/dev/fd/%d' % cfg_read, '--data-binary', '@-',
                pass_fds=(cfg_read,), stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        finally:
            os.close(cfg_read)
        started = time.monotonic()
        try:
            stdout, stderr = await asyncio.wait_for(proc.communicate(body.encode()),
                                                    self.request_timeout + 10)
        finally:
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
        if proc.returncode:
            raise RuntimeError('Gateway transport failed: ' + redact(stderr.decode(errors='replace'), key)[:300])
        raw, status = stdout.decode(errors='replace').rsplit('\n', 1)
        if status != '200':
            raise RuntimeError(_gateway_error(status, raw, key))
        data = json.loads(raw)
        choices = data.get('choices') or []
        if not choices:
            raise RuntimeError('Gateway returned no completion choices')
        choice = choices[0]
        content = (choice.get('message') or {}).get('content')
        usage = data.get('usage') or {}
        self.audit.append({'seconds': time.monotonic() - started, 'requested_model': self.model,
                           'returned_model': data.get('model'), 'response_id': data.get('id'),
                           'usage': usage, 'finish_reason': choice.get('finish_reason'),
                           'requested_max_output_tokens': self.max_output})
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError('Gateway returned no public content')
        # length means the JSON was cut; the pass is retried, never truncated into a score.
        if choice.get('finish_reason') != 'stop':
            raise RuntimeError('Incomplete model response: ' + str(choice.get('finish_reason')))
        return content, self.audit[-1]

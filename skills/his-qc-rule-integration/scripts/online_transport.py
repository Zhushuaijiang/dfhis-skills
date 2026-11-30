"""Bounded, credential-safe HTTP and durable same-intent operation recovery."""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import hashlib
from http.client import HTTPException as HTTPProtocolError
import json
import os
from pathlib import Path
import re
import time
from urllib import error, request
from urllib.parse import urlsplit

from runtime import atomic_write, valid_scope

MAX_JSON = 64 * 1024 * 1024
MAX_REQUEST = 16 * 1024 * 1024
TERMINAL = {'succeeded', 'refused', 'failed', 'cancelled'}
LOCAL_TERMINAL = TERMINAL | {'rejected'}
RETRYABLE_LOCAL = {'CREDENTIAL_UNAVAILABLE', 'HTTP_401', 'HTTP_403', 'HTTP_429'}
ENV_REF = re.compile(r'^env:([A-Z][A-Z0-9_]{0,127})$')


class OnlineError(ValueError):
    def __init__(self, code, *, uncertain=False):
        self.code = code if isinstance(code, str) and re.fullmatch(r'[A-Z][A-Z0-9_]{0,127}', code) else 'ONLINE_ERROR'
        self.uncertain = uncertain
        super().__init__(self.code)


def require(condition, code):
    if not condition:
        raise OnlineError(code)


def decimal_text(value):
    require(value.is_finite() and len(value.as_tuple().digits) <= 4096
        and abs(value.as_tuple().exponent) <= 1024 and abs(value.adjusted()) <= 1024, 'JSON_NUMBER_INVALID')
    return format(value, 'f')


def encode(value, depth=0):
    require(depth <= 64, 'JSON_DEPTH_INVALID')
    if isinstance(value, Decimal):
        return decimal_text(value)
    if value is None or type(value) in (str, bool, int, float):
        try:
            return json.dumps(value, ensure_ascii=False, allow_nan=False)
        except (ValueError, UnicodeError):
            raise OnlineError('JSON_VALUE_INVALID') from None
    if isinstance(value, list):
        return '[' + ','.join(encode(v, depth + 1) for v in value) + ']'
    require(isinstance(value, dict) and all(isinstance(k, str) for k in value), 'JSON_VALUE_INVALID')
    return '{' + ','.join(encode(k, depth + 1) + ':' + encode(value[k], depth + 1) for k in sorted(value)) + '}'


def encoded(value):
    try:
        return encode(value).encode('utf-8')
    except (UnicodeError, RecursionError):
        raise OnlineError('JSON_VALUE_INVALID') from None


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def decode(raw):
    require(isinstance(raw, bytes) and len(raw) <= MAX_JSON, 'JSON_SIZE_INVALID')
    def pairs(rows):
        result = {}
        for key, value in rows:
            require(key not in result, 'JSON_DUPLICATE_KEY')
            result[key] = value
        return result
    def number(text):
        require(len(text) <= 4096, 'JSON_NUMBER_INVALID')
        value = Decimal(text)
        decimal_text(value)
        return value
    def integer(text):
        require(len(text) <= 4096, 'JSON_NUMBER_INVALID')
        return int(text)
    try:
        value = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=pairs,
            parse_float=number, parse_int=integer,
            parse_constant=lambda _: (_ for _ in ()).throw(OnlineError('JSON_NUMBER_INVALID')))
        encoded(value)  # Bound depth and reject unpaired surrogates before use.
        return value
    except (ValueError, UnicodeError, RecursionError) as exc:
        if isinstance(exc, OnlineError):
            raise
        raise OnlineError('JSON_INVALID') from None


def load(path, *, allow_symlink=False):
    require(allow_symlink or not Path(path).is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
    try:
        with Path(path).open('rb') as stream:
            return decode(stream.read(MAX_JSON + 1))
    except OSError:
        raise OnlineError('INPUT_NOT_READABLE') from None


def save(path, value):
    raw = encoded(value) + b'\n'
    require(len(raw) <= MAX_JSON, 'JSON_SIZE_INVALID')
    atomic_write(Path(path), raw)


@contextmanager
def exclusive_run(output):
    path = Path(output) / '.online.lock'
    require(not path.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
    with path.open('a+b') as stream:
        try:
            if os.name == 'nt':
                import msvcrt
                stream.seek(0)
                stream.write(b'0'); stream.flush(); stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise OnlineError('ONLINE_RUN_ALREADY_ACTIVE') from None
        try:
            yield
        finally:
            if os.name == 'nt':
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Client:
    def __init__(self, root, credential_refs, *, timeout=30):
        require(isinstance(root, str) and root.isascii() and root.isprintable() and
            not any(c.isspace() for c in root) and len(root) <= 2048, 'BACKEND_URL_INVALID')
        try:
            parsed = urlsplit(root)
            parsed.port
            require(parsed.scheme in ('http', 'https') and parsed.hostname and parsed.username is None
                and parsed.password is None and not parsed.query and not parsed.fragment, 'BACKEND_URL_INVALID')
        except ValueError as exc:
            if isinstance(exc, OnlineError):
                raise
            raise OnlineError('BACKEND_URL_INVALID') from None
        require(isinstance(credential_refs, dict) and 'operator' in credential_refs and
            set(credential_refs) <= {'operator', 'reviewer'} and all(
                isinstance(v, str) and ENV_REF.fullmatch(v) for v in credential_refs.values()), 'CREDENTIAL_REFS_INVALID')
        require(type(timeout) is int and 1 <= timeout <= 60, 'HTTP_TIMEOUT_INVALID')
        self.root, self.refs, self.timeout = root.rstrip('/'), credential_refs, timeout
        # One invocation has a fixed principal per role. Refreshing the env
        # token takes effect on the next command, where actor identity is
        # checked again; it cannot change between capabilities and mutation.
        self._tokens = {role: os.environ.get(ENV_REF.fullmatch(ref).group(1), '').strip()
            for role, ref in credential_refs.items()}
        # An inherited desktop proxy must not redirect hospital credentials to
        # an unrelated service. Only the explicit backend origin is contacted.
        self.opener = request.build_opener(request.ProxyHandler({}), NoRedirect())

    def call(self, method, path, *, role='operator', body_json=None):
        require(role in self.refs, 'CREDENTIAL_ROLE_UNAVAILABLE')
        require(path.startswith('/') and not path.startswith('//') and '#' not in path and
            '\\' not in path and not any(p in ('.', '..') for p in path.split('?')[0].split('/')), 'BACKEND_PATH_INVALID')
        token = self._tokens[role]
        require(token and len(token) <= 16384 and token.isprintable(), 'CREDENTIAL_UNAVAILABLE')
        data = body_json.encode('utf-8') if body_json is not None else None
        require(data is None or len(data) <= MAX_REQUEST, 'REQUEST_TOO_LARGE')
        headers = {'Authorization': 'Bearer ' + token, 'Accept': 'application/json',
            'Content-Type': 'application/json', 'User-Agent': 'his-qc-rule-integration/online-v1'}
        req = request.Request(self.root + path, data=data, headers=headers, method=method)
        try:
            with self.opener.open(req, timeout=self.timeout) as response:
                require(200 <= response.status < 300, 'HTTP_RESPONSE_INVALID')
                try:
                    return decode(response.read(MAX_JSON + 1))
                except OnlineError as exc:
                    raise OnlineError(exc.code, uncertain=method != 'GET') from None
        except error.HTTPError as exc:
            if 300 <= exc.code < 400:
                raise OnlineError('HTTP_REDIRECT_REFUSED', uncertain=method != 'GET') from None
            code = 'HTTP_' + str(exc.code)
            try:
                value = decode(exc.read(65537))
                detail = value.get('detail') if isinstance(value, dict) else None
                if isinstance(detail, dict) and isinstance(detail.get('code'), str):
                    code = OnlineError(detail['code']).code
            except (ValueError, OSError):
                pass
            raise OnlineError(code, uncertain=exc.code >= 500 or code == 'OPERATION_OUTCOME_UNKNOWN') from None
        except (error.URLError, TimeoutError, OSError, HTTPProtocolError):
            raise OnlineError('HTTP_OUTCOME_UNKNOWN', uncertain=True) from None


def server_value(value):
    """Match the server's persisted Decimal projection, not offline bundle hash."""
    if isinstance(value, Decimal):
        return decimal_text(value)
    if isinstance(value, dict):
        return {k: server_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [server_value(v) for v in value]
    return value


class Journal:
    def __init__(self, output, state, client, persist, before_write, *, wait_seconds=10):
        self.output, self.state, self.client = Path(output), state, client
        self.persist, self.before_write, self.wait_seconds = persist, before_write, wait_seconds
        folder = self.output / 'operations'
        require(not folder.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
        folder.mkdir(exist_ok=True)

    def _save(self, name, operation):
        save(self.output / 'operations' / (name + '.json'), operation)
        self.state['operations'][name] = {'role': operation['role'], 'action': operation['action'],
            'request_id': operation['body']['request_id'], 'status': operation['status']}
        self.persist()

    def _receipt(self, operation, value):
        require(isinstance(value, dict) and value.get('action') == operation['action']
            and value.get('request_id') == operation['body']['request_id']
            and digest(value.get('intent')) == digest(operation['expected_intent']), 'OPERATION_INTENT_MISMATCH')
        try:
            scope = valid_scope(value.get('scope'))
        except ValueError:
            raise OnlineError('OPERATION_SCOPE_MISMATCH') from None
        require(scope['hospital_id'] == self.state['hospital_id'] and
            (operation['scope'] is None or scope == operation['scope']), 'OPERATION_SCOPE_MISMATCH')
        require(value.get('status') in TERMINAL | {'queued', 'running'} and
            isinstance(value.get('operation_id'), str) and re.fullmatch(r'[a-f0-9]{32}', value['operation_id']), 'OPERATION_RECEIPT_INVALID')
        operation.update(receipt=value, status=value['status'])
        return value

    def recover(self, name, operation):
        require(not (self.output / 'operations' / (name + '.json')).is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
        try:
            response = self.client.call('GET', '/requests/' + operation['body']['request_id'], role=operation['role'])
        except OnlineError as exc:
            if exc.code == 'OPERATION_NOT_FOUND':
                return None
            raise
        require(isinstance(response, dict) and response.get('request_id') == operation['body']['request_id']
            and isinstance(response.get('operations'), list), 'OPERATION_LOOKUP_INVALID')
        matches = [r for r in response['operations'] if isinstance(r, dict) and r.get('action') == operation['action']
            and (operation['scope'] is None or r.get('scope') == operation['scope'])]
        require(len(matches) <= 1, 'OPERATION_LOOKUP_AMBIGUOUS')
        if not matches:
            return None
        try:
            value = self._receipt(operation, matches[0])
        except OnlineError as exc:
            raise OnlineError(exc.code, uncertain=True) from None
        self._save(name, operation)
        return value

    def invoke(self, name, method, path, body, expected_intent, *, action, role='operator', scope=None):
        require(re.fullmatch(r'[a-zA-Z0-9_-]{1,128}', name) is not None, 'OPERATION_NAME_INVALID')
        frozen = {'method': method, 'path': path, 'body': body, 'body_json': encode(body),
            'expected_intent': server_value(expected_intent), 'role': role, 'scope': scope, 'action': action}
        target = self.output / 'operations' / (name + '.json')
        require(not target.is_symlink(), 'OUTPUT_SYMLINK_FORBIDDEN')
        if target.exists():
            operation = load(target)
            require(all(digest(operation.get(k)) == digest(v) for k, v in frozen.items()), 'CHECKPOINT_INTENT_CHANGED')
        else:
            operation = {**frozen, 'status': 'prepared'}
            self._save(name, operation)  # Durable BEFORE the first network mutation.
        if operation['status'] == 'rejected':
            if operation['last_error_code'] not in RETRYABLE_LOCAL:
                raise OnlineError(operation['last_error_code'])
            self.before_write(action, role, scope)
            operation['status'] = 'prepared'
            self._save(name, operation)
        if operation['status'] not in TERMINAL:
            found = self.recover(name, operation)
            if found is None or found['status'] not in TERMINAL:
                # Same ID and exact original bytes let the SERVER reclaim an
                # expired lease. A live lease stays fenced by its DB clock.
                self.before_write(action, role, scope)
                operation['status'] = 'outcome_unknown'
                self._save(name, operation)
                try:
                    response = self.client.call(method, path, role=role, body_json=operation['body_json'])
                    try:
                        self._receipt(operation, response)
                    except OnlineError as exc:
                        raise OnlineError(exc.code, uncertain=True) from None
                    self._save(name, operation)
                except OnlineError as exc:
                    operation['last_error_code'] = exc.code
                    if not exc.uncertain:
                        # Explicit precondition/auth/shape refusals are known
                        # rejection, not an indefinitely unknown commit. Keep
                        # this immutable intent; correction starts a new run.
                        operation['status'] = 'rejected'
                    self._save(name, operation)
                    raise
        deadline = time.monotonic() + self.wait_seconds
        while operation['status'] not in TERMINAL and time.monotonic() < deadline:
            time.sleep(min(0.25, max(0, deadline - time.monotonic())))
            self.recover(name, operation)
        if operation['status'] not in TERMINAL:
            if operation['status'] in ('queued', 'running'):
                raise OnlineError('OPERATION_PENDING')
            raise OnlineError('OPERATION_OUTCOME_UNKNOWN', uncertain=True)
        if operation['status'] != 'succeeded':
            raise OnlineError(operation['receipt'].get('error_code') or 'OPERATION_REFUSED')
        return operation['receipt']

"""Inactive immutable batch download from the existing fixed private data repo.

No CLI entry point, dispatch, decryption, extraction or live execution. Uses the
same redirect-free credential boundary as fetch-live-photo.py. Caller encrypts
outputs and cleans private staging; credentials never appear in the manifest.
"""
import hashlib
import http.client
import os
from pathlib import Path
import re
import tempfile
import urllib.request
import urllib.error

MAX_BYTES = 100 * 1024 * 1024
# Transient classes earn a bounded retry; refusals never do.
MAX_ATTEMPTS = 3
RETRYABLE = frozenset({'TIMEOUT', 'TRANSPORT', 'DIGEST'})


class BatchFetchFailure(ValueError):
    """Closed public reason from the fixed fetch boundary, without private content."""
    def __init__(self, reason):
        self.reason = reason if type(reason) is str and (
            reason in {'VALIDATION', 'REDIRECT', 'DIGEST', 'SIZE', 'TIMEOUT', 'TRANSPORT', 'LOCAL_IO', 'INTERNAL'} or
            re.fullmatch(r'HTTP_[345][0-9]{2}', reason)) else 'INTERNAL'
        super().__init__('private batch staging failed')


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('batch redirects are forbidden')


def _digest_context(response, total):
    """Fixed categories only, never response values, size, digest or endpoint."""
    try:
        headers = response.headers
        media = headers.get('Content-Type', '').partition(';')[0].strip().lower()
        media = ('JSON' if media in {'application/json', 'application/vnd.github+json'} else
                 'RAW' if media in {'application/octet-stream', 'application/vnd.github.raw+json'} else
                 'OTHER' if media else 'UNKNOWN')
        encoding = headers.get('Content-Encoding', '').strip().lower()
        encoding = 'IDENTITY' if encoding in {'', 'identity'} else 'OTHER'
        length = headers.get('Content-Length', '')
        framing = ('MATCH' if int(length) == total else 'MISMATCH') if re.fullmatch(r'[0-9]{1,10}', length) else 'UNKNOWN'
        return media, encoding, framing
    except Exception:
        return 'UNKNOWN', 'UNKNOWN', 'UNKNOWN'


def stage(destination, env=os.environ, opener=None, *, encrypted_only=True, private_counts=None):
    ref = env.get('BATCH_PRIVATE_REF', '')
    path = env.get('BATCH_PRIVATE_PATH', '')
    digest = env.get('BATCH_APPROVED_OUTER_SHA256', '')
    token = env.get('PRIVATE_LOOKUP_READ_TOKEN', '')
    if not re.fullmatch(r'[0-9a-f]{40}', ref):
        raise ValueError('immutable batch ref required')
    if not re.fullmatch(r'batches/[A-Za-z0-9][A-Za-z0-9_-]{0,79}/input\.zip(?:\.enc)?', path):
        raise ValueError('invalid batch path')
    if encrypted_only and not path.endswith('/input.zip.enc'):
        raise ValueError('encrypted trial input required')
    if not re.fullmatch(r'[0-9a-f]{64}', digest) or not token:
        raise ValueError('batch digest and private credential required')
    url = f'https://api.github.com/repos/reihlinstinct/parking-reports/contents/{path}?ref={ref}'
    request = urllib.request.Request(url, headers={
        'Authorization': f'Bearer {token}',
        'Accept': 'application/vnd.github.raw+json',
        'X-GitHub-Api-Version': '2022-11-28',
    })
    opener = opener or urllib.request.build_opener(NoRedirect())
    destination = Path(destination)
    # Check the lexical ancestry before mkdir: a private-looking immediate parent
    # may still redirect through a symlink. This is a trusted disposable-runner
    # tree, not a defence against a concurrent same-UID rename adversary.
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError('private staging path must not contain symlinks')
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if destination.parent.is_symlink() or destination.parent.stat().st_mode & 0o077:
        raise ValueError("private staging directory required")
    fd, name = tempfile.mkstemp(prefix='.batch-', dir=destination.parent)
    try:
        attempt = 0
        while True:
            attempt += 1
            total, body_started, body_complete, verified = 0, False, False, False
            try:
                sha = hashlib.sha256()
                with os.fdopen(fd, 'wb') as out, opener.open(request, timeout=60) as response:
                    body_started = True
                    while chunk := response.read(64 * 1024):
                        total += len(chunk)
                        if total > MAX_BYTES:
                            raise ValueError('batch exceeds size limit')
                        sha.update(chunk)
                        out.write(chunk)
                    body_complete = True
                    out.flush()
                    os.fsync(out.fileno())
                if not total or sha.hexdigest() != digest:
                    media, encoding, framing = _digest_context(response, total)
                    try:
                        print(f'BATCH_FETCH_DIGEST attempt={attempt} bytes={"EMPTY" if not total else "PRESENT"} '
                              f'media={media} encoding={encoding} declared_length={framing}')
                    except Exception:
                        pass  # Logging must not change the existing refusal or retry budget.
                    raise ValueError('batch digest mismatch')
                verified = True
            except Exception as error:
                # HTTPResponse may expose its most recent unreturned read in the
                # exception. Count those bytes for evidence only; never stage them.
                if type(error) is http.client.IncompleteRead and type(error.partial) is bytes:
                    total += len(error.partial)
                # Only fixed enums and bounded status integers survive this boundary.
                if isinstance(error, urllib.error.HTTPError):
                    code = error.code
                    reason = 'HTTP_' + str(code) if type(code) is int and 300 <= code <= 599 else 'INTERNAL'
                elif isinstance(error, TimeoutError): reason = 'TIMEOUT'
                elif isinstance(error, urllib.error.URLError): reason = 'TRANSPORT'
                elif isinstance(error, OSError): reason = 'LOCAL_IO'
                elif isinstance(error, ValueError):
                    # The fetch loop raises only fixed messages; each maps to one token.
                    # A silent short read fails the pinned digest, so it lands in DIGEST.
                    reason = {'batch redirects are forbidden': 'REDIRECT',
                              'batch digest mismatch': 'DIGEST',
                              'batch exceeds size limit': 'SIZE'}.get(str(error), 'VALIDATION')
                else: reason = 'INTERNAL'
                retryable = reason in RETRYABLE or bool(re.fullmatch(r'HTTP_5[0-9]{2}', reason))
                if not retryable or attempt >= MAX_ATTEMPTS:
                    raise BatchFetchFailure(reason) from None
                # Each attempt is a full re-fetch from a fresh temporary file;
                # partial bytes from a failed attempt never reach the destination.
                if os.path.exists(name):
                    os.unlink(name)
                fd, name = tempfile.mkstemp(prefix='.batch-', dir=destination.parent)
                continue
            finally:
                # The read count is null if no response was opened. A partial read
                # counts only body bytes observed in Python, never a server header.
                try:
                    if type(private_counts) is list:
                        private_counts.append({"attempt": attempt,
                                               "bytes_read": total if body_started else None,
                                               "read_state": ('verified' if verified else 'complete' if body_complete
                                                              else 'partial' if body_started else 'unavailable')})
                except Exception:
                    pass  # Diagnostic collection must not change admission or retries.
            os.replace(name, destination)
            break
    finally:
        if os.path.exists(name):
            os.unlink(name)
    if attempt > 1:
        # Only the attempt count surfaces; no endpoint, URL or response content.
        print('batch fetch attempts=' + str(attempt))

"""Bounded retries for safe network reads. Never echo server responses or URLs."""
import re
import socket
import ssl
import subprocess
import time
from urllib.error import HTTPError, URLError


def transient(error):
    if isinstance(error, HTTPError):
        return error.code in (408, 429, 500, 502, 503, 504)
    if isinstance(error, URLError):
        return transient(error.reason)
    if isinstance(error, ssl.SSLCertVerificationError):
        return False
    if isinstance(error, ssl.SSLEOFError):
        return True
    # urllib wraps proxy CONNECT failures in URLError(OSError(...)).
    if isinstance(error, OSError) and re.match(r"^Tunnel connection failed: (502|503|504)\b", str(error), re.I):
        return True
    if isinstance(error, (ConnectionError, TimeoutError, socket.gaierror, subprocess.TimeoutExpired)):
        return True
    if isinstance(error, subprocess.CalledProcessError):
        text = str(error.stderr or "").lower()
        if re.search(r"filename too long|git_dir.{0,2} too big|certificate|cert_|untrusted|revocation|authentication|permission denied|access denied|not found|could not read username|(?:error: |http/\S+ |http |connect tunnel failed, response )(401|403|404|407)\b", text):
            return False
        return bool(re.search(r"curl 18\b|failed to receive handshake|connection (?:was )?(reset|aborted|timed out)|operation timed out|(?:curl 28 )?operation too slow\b|schannel: server closed abruptly \(missing close_notify\)|connect tunnel failed, response (502|503|504)\b|timeout was reached|could not resolve (host|proxy)|failed to connect|early eof|unexpected disconnect|empty reply from server|http/2 stream .*not closed cleanly|(?:error: |http/\S+ |http )(408|429|500|502|503|504)\b", text))
    return False


def retry_read(operation, verify):
    for attempt in range(1, 4):
        verify()
        try:
            return operation()
        except (OSError, subprocess.SubprocessError) as error:
            if attempt == 3 or not transient(error):
                raise
            print(f"Temporary network error. Retry {attempt + 1}/3 in {attempt}s.", flush=True)
            time.sleep(attempt)

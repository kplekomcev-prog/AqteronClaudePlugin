#!/usr/bin/env python3
"""Download one complete, verified retained Aqteron ZIP; ticket is read from stdin."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import tempfile
import urllib.parse
import urllib.request
import urllib.error
import zipfile

MAX_BYTES = 10 * 1024 * 1024
PATH = re.compile(r"/api/ai/zip-transfer/source/[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\Z")
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def download(url, ticket, size, sha, output, opener=None):
    u = urllib.parse.urlsplit(url)
    if u.scheme != "https" or u.netloc != "aqteron.com" or u.query or u.fragment or not PATH.fullmatch(u.path):
        raise ValueError("invalid_download_url")
    if not re.fullmatch(r"[A-Za-z0-9_-]{43}", ticket) or not re.fullmatch(r"[a-f0-9]{64}", sha) or not 1 <= size <= MAX_BYTES:
        raise ValueError("invalid_download_metadata")
    output = pathlib.Path(output)
    if output.exists() or output.is_symlink() or output.suffix.lower() != ".zip":
        raise ValueError("output_exists_or_invalid")
    req = urllib.request.Request(url, headers={"X-Aqteron-Download-Ticket": ticket, "Accept": "application/zip"}, method="GET")
    opener = opener or urllib.request.build_opener(NoRedirect())
    temp = None
    try:
        with opener.open(req, timeout=60) as response:
            if response.status != 200 or response.headers.get("Content-Type","").split(";")[0].strip().lower() != "application/zip":
                raise ValueError("download_response_invalid")
            if response.headers.get("Content-Length") != str(size) or response.headers.get("X-Aqteron-SHA256") != sha:
                raise ValueError("download_metadata_mismatch")
            digest = hashlib.sha256()
            count = 0
            with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".aqteron-download-", delete=False) as f:
                temp = pathlib.Path(f.name)
                while True:
                    block = response.read(min(1024 * 1024, size - count + 1))
                    if not block:
                        break
                    count += len(block)
                    if count > size:
                        raise ValueError("download_size_mismatch")
                    digest.update(block)
                    f.write(block)
                f.flush()
                os.fsync(f.fileno())
            if count != size or digest.hexdigest() != sha or not zipfile.is_zipfile(temp):
                raise ValueError("download_integrity_failed")
            os.link(temp, output)
        return {"filename": output.name, "size_bytes": count, "sha256": sha}
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--download-url", required=True)
    parser.add_argument("--size-bytes", type=int, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    args = parser.parse_args()
    ticket = sys.stdin.readline(100).strip()
    try:
        result = download(args.download_url, ticket, args.size_bytes, args.sha256, args.output)
    except urllib.error.HTTPError as e:
        print(json.dumps({"error":"download_http_error","status":e.code}),file=sys.stderr)
        return 2
    except (urllib.error.URLError, TimeoutError):
        print('{"error":"download_network_unavailable"}',file=sys.stderr)
        return 2
    except (OSError,ValueError) as e:
        code = str(e) if isinstance(e, ValueError) and re.fullmatch(r"[a-z_]{1,60}",str(e)) else "download_failed"
        print(json.dumps({"error":code}),file=sys.stderr)
        return 2
    print(json.dumps(result,separators=(",",":")))
    return 0
if __name__ == "__main__":
    sys.exit(main())

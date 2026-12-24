"""Ask the network for a page, for every tool that compares what is published. No answer is status 0, and never a pass.

It has a name of its own: tests import tools of several folders at once, and tools/winvm has a live.py too."""
import http.client
import re
import ssl
import threading
import time
import urllib.error
import urllib.request

UNTRUSTED = 495  # the status of a host whose certificate is not its own, or has run out: it answers, and no browser opens it
MOST, LONGEST = 64 << 20, 120  # bytes and seconds of one answer
AGENT = {"User-Agent": "site-check/1.0", "Cache-Control": "no-cache"}


def _ask(request):
    """(status, body) of one request. One without an end, or one that trickles its headers, its text or its excuse, is none."""
    answer = []

    def ask():
        try:
            try:
                reply = urllib.request.urlopen(request, timeout=30)
            except urllib.error.HTTPError as error:
                reply = error
            with reply:
                parts, size = [], 0
                while piece := reply.read(1 << 16):
                    size += len(piece)
                    if size > MOST or late.is_set():
                        return
                    parts.append(piece)
                if getattr(reply, "length", 0):  # what was promised and did not come: part of a page is no page
                    return
                answer.append((reply.status, b"".join(parts)))
        except urllib.error.URLError as error:
            if isinstance(error.reason, ssl.SSLCertVerificationError):
                answer.append((UNTRUSTED, b""))
        except (OSError, ValueError, http.client.HTTPException):
            pass
    late, asking = threading.Event(), threading.Thread(target=ask, daemon=True)
    asking.start()
    asking.join(LONGEST)
    late.set()
    return answer[0] if answer else (0, b"")


def address_of(name):
    """The address of a file of a site: a folder is asked for by its name, and reindex.html is no folder."""
    return re.sub(r"(^|/)index\.html\Z", r"\1", name)


def get(url, method="GET", token=None):
    """(status, body); status 0 when there was no answer. A token is for api.github.com alone."""
    request = urllib.request.Request(url, headers=AGENT, method=method)
    if token and url.startswith("https://api.github.com/"):
        request.add_unredirected_header("Authorization", f"Bearer {token}")  # it goes to no other host
    for attempt in range(3):
        status, body = _ask(request)
        if status not in (0, 429, 500, 502, 503, 504):
            return status, body
        time.sleep(3 * (attempt + 1))
    return status, b""


def there(url):
    """The status alone; a server that does not answer that is asked for the page, but not for an archive."""
    status = get(url, "HEAD")[0]
    return get(url)[0] if status in (403, 405, 501) and not url.endswith((".zip", ".xz")) else status

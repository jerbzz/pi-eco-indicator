"""Bound network waits independently of the requests socket inactivity timeout."""
from concurrent.futures import Future, TimeoutError as WaitTimeout
from contextlib import closing
from threading import Thread
import time

import requests


class FeedError(Exception):
    """A feed could not be refreshed."""


def _request(url, timeout, result):
    # Only the caller touches SQLite. Even a stalled DNS lookup or a server
    # trickling bytes cannot delay the display past the caller's deadline.
    try:
        with closing(requests.get(url, timeout=timeout, allow_redirects=False)) as response:
            status = response.status_code
            payload = response.json() if status == 200 else None
        result.set_result((status, payload))
    except Exception as error:  # pylint: disable=broad-exception-caught
        result.set_exception(error)


def fetch(url, deadline):
    """Try up to three times, with one and two second backoffs."""
    reason = "refresh deadline reached"
    for delay in (0, 1, 2):
        if time.monotonic() + delay >= deadline:
            break
        if delay:
            time.sleep(delay)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        result = Future()
        Thread(target=_request, args=(url, min(5, remaining), result), daemon=True).start()
        try:
            status, payload = result.result(timeout=remaining)
        except WaitTimeout as error:
            raise FeedError("Refresh deadline reached") from error
        except requests.exceptions.SSLError as error:
            raise FeedError(str(error)) from error
        except (requests.Timeout, requests.ConnectionError) as error:
            reason = str(error) or type(error).__name__
            continue
        except (requests.RequestException, ValueError) as error:
            raise FeedError(str(error)) from error
        if status == 200:
            return payload
        reason = f"HTTP {status}"
        if status not in (408, 429, 500, 502, 503, 504):
            break
    raise FeedError(reason)

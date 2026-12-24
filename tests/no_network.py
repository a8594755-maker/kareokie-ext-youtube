"""No test may reach the network: every connection or name lookup that leaves this computer fails and is counted.

    python tests/no_network.py      all tests under this guard; ends with the number of attempts (must be 0)
"""

import os
import socket
import sys
import unittest

ATTEMPTS = []
LOCAL = ("127.0.0.1", "::1", "localhost", "", None)


class NetworkBlocked(OSError):
    pass


def _check(host):
    if isinstance(host, bytes):
        host = host.decode("ascii", "replace")
    if host not in LOCAL:
        ATTEMPTS.append(host)
        raise NetworkBlocked(f"a test tried to reach {host}")


def install():
    if getattr(socket, "_kareokie_blocked", False):
        return
    socket._kareokie_blocked = True
    lookup, connect, connect_ex, sendto = (socket.getaddrinfo, socket.socket.connect, socket.socket.connect_ex,
                                           socket.socket.sendto)

    def getaddrinfo(host, *a, **k):
        _check(host)
        return lookup(host, *a, **k)

    def guarded(real):
        def call(self, address, *a, **k):
            if isinstance(address, tuple):
                _check(address[0])
            return real(self, address, *a, **k)
        return call

    def guarded_sendto(self, data, *a):
        if a and isinstance(a[-1], tuple):
            _check(a[-1][0])
        return sendto(self, data, *a)

    socket.getaddrinfo = getaddrinfo
    socket.socket.connect = guarded(connect)
    socket.socket.connect_ex = guarded(connect_ex)
    socket.socket.sendto = guarded_sendto


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, here)
    import no_network  # the same module the tests import, not this __main__ copy

    no_network.install()
    result = unittest.TextTestRunner(verbosity=1).run(unittest.defaultTestLoader.discover(here))
    print(f"network attempts: {len(no_network.ATTEMPTS)} {no_network.ATTEMPTS}")
    sys.exit(0 if result.wasSuccessful() and not no_network.ATTEMPTS else 1)

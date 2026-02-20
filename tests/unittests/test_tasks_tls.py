from unittest import mock

from django.test import SimpleTestCase

from checks.tasks.tls import starttls_sock_setup


class _FakeFD:
    def __init__(self, lines):
        self._lines = list(lines)

    def readline(self, maximum_bytes=4096):
        if self._lines:
            return self._lines.pop(0)
        return b""

    def close(self):
        return None


class _FakeSocket:
    def __init__(self, lines):
        self.fd = _FakeFD(lines)
        self.sent = []

    def makefile(self, mode):
        return self.fd

    def sendall(self, data):
        self.sent.append(data)


class _FakeSMTPConn:
    def __init__(self, sessions):
        self.tries = 2
        self.sock = None
        self._sessions = list(sessions)
        self.sockets = []
        self.connect_calls = 0

    def sock_connect(self, any_af=False):
        self.connect_calls += 1
        sock = _FakeSocket(self._sessions.pop(0))
        self.sockets.append(sock)
        self.sock = sock

    def safe_shutdown(self):
        self.sock = None


class StarttlsSockSetupTestCase(SimpleTestCase):
    @mock.patch("checks.tasks.tls.time.sleep", return_value=None)
    def test_retries_temporary_smtp_greeting_error_once_extra(self, mocked_sleep):
        conn = _FakeSMTPConn(
            sessions=[
                [b"421 temporary error\r\n"],
                [b"421 temporary error\r\n"],
                [b"220 mail.example ESMTP\r\n", b"250-example\r\n", b"250 STARTTLS\r\n", b"220 Ready to start TLS\r\n"],
            ]
        )

        starttls_sock_setup(conn)

        self.assertEqual(conn.connect_calls, 3)
        self.assertEqual(mocked_sleep.call_count, 2)
        self.assertEqual(conn.sockets[-1].sent[1], b"STARTTLS\r\n")
        self.assertTrue(conn.sockets[-1].sent[0].startswith(b"EHLO "))

"""AN40 (2): Telegram va PRBC hostlari uchun faqat IPv4 (09.12 o'lchovi: IPv6 har 9–13 daqiqada uziladi, IPv4 — xato 0)."""
import socket
from unittest import mock

from django.test import SimpleTestCase

from . import net

V6 = (socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("2001:67c:4e8:f004::9", 443, 0, 0))
V4 = (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("149.154.167.220", 443))


class Ipv4HostsTests(SimpleTestCase):
    def test_installed_and_filters_only_listed_hosts(self):
        self.assertIs(socket.getaddrinfo, net._getaddrinfo)          # AppConfig.ready o'rnatgan
        with mock.patch.object(net, "_ORIG", return_value=[V6, V4]):
            self.assertEqual(socket.getaddrinfo("api.telegram.org", 443), [V4])
            self.assertEqual(socket.getaddrinfo("PRBC.UZ", 443), [V4])
            self.assertEqual(socket.getaddrinfo("api.anthropic.com", 443), [V6, V4])                          # boshqa host — o'zgarmaydi
            self.assertEqual(socket.getaddrinfo("api.telegram.org", 443, socket.AF_INET6), [V6, V4])          # aniq oila so'ralsa — tegilmaydi
        with mock.patch.object(net, "_ORIG", return_value=[V6]):
            self.assertEqual(socket.getaddrinfo("api.telegram.org", 443), [V6])                               # IPv4 yo'q — avvalgidek

    def test_env_hosts(self):
        with mock.patch.dict("os.environ", {"ZONA_IPV4_HOSTS": "a.uz, B.uz"}):
            self.assertEqual(net.hosts(), {"a.uz", "b.uz"})
        with mock.patch.dict("os.environ", {"ZONA_IPV4_HOSTS": ""}):
            self.assertEqual(net.hosts(), set())

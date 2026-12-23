"""public/proxy/proxy_config.py"""
import pytest

from public.proxy import proxy_config

ENV = {"LENTE_DOMAIN": "lente.example.com", "CORS_ORIGINS": "https://app1.example.com",
       "LENTE_LAN_IP": "10.8.0.1"}
SETTINGS = {"use_https": True, "demo": False,
            "postgres": {"resultbasekeysv1": {"ip": "postgres", "pw": "test"}}}


@pytest.fixture
def run(monkeypatch, capsys):
    """run(command, .env changes) -> (exit code, output)"""
    generated = []
    monkeypatch.setattr(proxy_config, "read_settings", lambda: SETTINGS)
    monkeypatch.setattr(proxy_config, "generate", lambda *args: generated.append(args))

    def _run(command, **env):
        monkeypatch.setattr(proxy_config, "read_env", lambda: {**ENV, **env})
        generated.clear()
        rc = proxy_config.main(["proxy_config.py", command])
        assert bool(generated) == (command == "generate" and rc == 0)
        return rc, capsys.readouterr().out

    return _run


@pytest.mark.parametrize("command", ["check", "generate"])
@pytest.mark.parametrize("ip", ["10.8.0.1", "192.168.0.10", "100.64.0.5", "[fd00::1]"])
def test_lan_ip(run, command, ip):
    assert run(command, LENTE_LAN_IP=ip) == (0, "ok\n")


@pytest.mark.parametrize("command", ["check", "generate"])
@pytest.mark.parametrize("ip", ["0.0.0.0", "8.8.8.8"])
def test_public_lan_ip_is_a_warning(run, command, ip):
    """[Edge] not refused, a site behind a cloud firewall must keep starting"""
    rc, out = run(command, LENTE_LAN_IP=ip)
    assert rc == 0
    assert f"WARNING: LENTE_LAN_IP {ip}" in out


@pytest.mark.parametrize("ip", ["", "junk", "10.8.0", "10.8.0.1 10.8.0.2"])
def test_bad_lan_ip(run, ip):
    """[Unhappy] setup refuses it, start leaves it to Docker Compose"""
    rc, out = run("check", LENTE_LAN_IP=ip)
    assert rc == 1
    assert "PROBLEM: LENTE_LAN_IP" in out
    assert run("generate", LENTE_LAN_IP=ip)[0] == 0


@pytest.mark.parametrize("domain", ["", "lente", "lente.example.com/x"])
def test_bad_domain(run, domain):
    rc, out = run("check", LENTE_DOMAIN=domain)
    assert rc == 1
    assert "PROBLEM: LENTE_DOMAIN" in out


@pytest.mark.parametrize("test_mode, warned", [("1", False), ("0", True)])
def test_domain_with_capitals_starts(run, test_mode, warned):
    """[Edge] an older setup --test made a working site with such a name.  certbot stores its
    certificate under the lowercase name, so there it is a warning"""
    rc, out = run("generate", LENTE_DOMAIN="Lente.Example.com", PROXY_TEST=test_mode)
    assert rc == 0
    assert ("WARNING: LENTE_DOMAIN 'Lente.Example.com'" in out) == warned

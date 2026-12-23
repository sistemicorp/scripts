"""The port check of public/proxy/check_exposed.sh, with the real curl on local ports."""
import shutil
import socket
import subprocess
from pathlib import Path

import pytest

CHECK_SH = Path(__file__).resolve().parents[1] / "public" / "proxy" / "check_exposed.sh"
TOOLS = ["bash", "cut", "grep", "mktemp", "rm", "tr"]  # not timeout, a Mac does not have it

pytestmark = pytest.mark.skipif(not shutil.which("curl"), reason="needs curl")


@pytest.fixture
def check(tmp_path):
    """check(server, port) -> the output lines about port 6595, which is moved to port"""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in TOOLS:
        (bin_dir / tool).symlink_to(shutil.which(tool))
    curl = bin_dir / "curl"

    def run(server, port):
        # the other requests get no reply
        curl.write_text(f'#!{shutil.which("bash")}\n'
                        '[[ "$*" == *:6595/* ]] || exit 7\n'
                        f'exec {shutil.which("curl")} "${{@/:6595/:{port}}}" --max-time 1\n')
        curl.chmod(0o755)
        r = subprocess.run([shutil.which("bash"), CHECK_SH, "--insecure", "--server", server,
                            "https://lente.invalid", "https://app.invalid"],
                           env={"PATH": str(bin_dir)}, capture_output=True, text=True, timeout=20)
        return [line for line in r.stdout.splitlines() if "port 6595" in line]

    return run


@pytest.fixture(params=["127.0.0.1", "::1"])
def listener(request):
    """A port that accepts connections and never replies"""
    family = socket.AF_INET6 if ":" in request.param else socket.AF_INET
    with socket.socket(family) as s:
        try:
            s.bind((request.param, 0))
        except OSError:
            pytest.skip(f"no {request.param} on this computer")
        s.listen()
        yield request.param, s.getsockname()[1]


def test_open_port(check, listener):
    assert check(*listener) == ["FAIL  port 6595 closed: it is open"]


def test_closed_port(check):
    with socket.socket() as s:  # bound but not listening, so it refuses
        s.bind(("127.0.0.1", 0))
        assert check("127.0.0.1", s.getsockname()[1]) == ["PASS  port 6595 closed"]


def test_could_not_check(check):
    """[Unhappy] an address that can't be used is not a closed port"""
    (line,) = check("not an address", 1)
    assert line.startswith("FAIL  port 6595 closed: could not check")

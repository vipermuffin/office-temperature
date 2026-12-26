"""The card and Pi setup scripts, run against temporary folders only."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT = Path(__file__).resolve().parent.parent
PREPARE = PROJECT / "deploy" / "prepare-card.sh"
SETUP = PROJECT / "deploy" / "setup.sh"

STOCK_CONFIG = (b"# http://rpf.io/configtxt\n#dtparam=i2c_arm=on\n#dtparam=spi=on\n"
                b"dtparam=audio=on\ndtoverlay=vc4-kms-v3d\n\n[cm4]\notg_mode=1\n\n[all]\n")
BOOT_LINE = b"PARTUUID=a4245c48-01  /boot/firmware  vfat    defaults          0       2\n"
FSTAB = (b"proc            /proc           proc    defaults          0       0\n" + BOOT_LINE +
         b"PARTUUID=a4245c48-02  /               ext4    defaults,noatime  0       1\n"
         b"# a comment about /boot/firmware\t\n")


def script(folder: Path, name: str, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(0o755)


def run(path, *args, **env):
    return subprocess.run(["/bin/bash", str(path)] + [str(a) for a in args],
                          env=dict(os.environ, **env), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, universal_newlines=True, timeout=60)


def tree(folder: Path) -> dict:
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None
            for p in sorted(folder.rglob("*"))}


@pytest.mark.parametrize("path", [PREPARE, SETUP])
def test_syntax(path):
    subprocess.run(["/bin/bash", "-n", str(path)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", str(path)], check=True)


# prepare-card.sh

@pytest.fixture
def card(tmp_path):
    folder = tmp_path / "boot fs"
    (folder / "overlays").mkdir(parents=True)
    (folder / "cmdline.txt").write_bytes(b"console=tty1\n")
    (folder / "config.txt").write_bytes(STOCK_CONFIG)
    return folder


@pytest.fixture
def source(tmp_path):
    """A private copy of the project that a test may alter."""
    folder = tmp_path / "source"
    shutil.copytree(PROJECT / "office_monitor", folder / "office_monitor")
    shutil.copytree(PROJECT / "deploy", folder / "deploy")
    shutil.copy(PROJECT / "settings.ini", folder)
    return folder


def prepare(source, card, **env):
    return run(source / "deploy" / "prepare-card.sh", card, **env)


def test_first_install(source, card):
    if shutil.which("xattr"):
        subprocess.run(["xattr", "-w", "com.example.test", "1",
                        str(source / "office_monitor" / "config.py")], check=True)
    (source / "office_monitor" / "__pycache__").mkdir(exist_ok=True)
    (source / "office_monitor" / ".DS_Store").write_bytes(b"x")
    result = prepare(source, card)
    assert result.returncode == 0, result.stdout
    app = card / "office-monitor"
    expected = {p.name for p in (PROJECT / "office_monitor").glob("*.py")}
    assert {p.name for p in (app / "office_monitor").iterdir()} == expected
    assert sorted(p.name for p in app.iterdir()) == ["office_monitor", "settings.ini",
                                                     "setup.sh"]
    assert (app / "setup.sh").read_bytes() == SETUP.read_bytes()
    assert not [p for p in card.rglob("*") if p.name.startswith("._")]
    if shutil.which("xattr"):
        listed = subprocess.check_output(
            ["xattr", str(app / "office_monitor" / "config.py")])
        assert b"com.example.test" not in listed
    assert "diskutil eject" in result.stdout
    assert (card / "config.txt.before-office-monitor").read_bytes() == STOCK_CONFIG
    new = (card / "config.txt").read_bytes()
    assert new.startswith(STOCK_CONFIG)
    assert new.endswith(b"dtoverlay=\ndtparam=i2c_arm=on\n")
    assert new.count(b"[all]") == 1


def test_second_run_changes_nothing(source, card):
    assert prepare(source, card).returncode == 0
    before = tree(card)
    result = prepare(source, card)
    assert result.returncode == 0, result.stdout
    assert "already turned on" in result.stdout
    assert tree(card) == before


def test_update_replaces_app_but_keeps_settings_and_exports(source, card):
    assert prepare(source, card).returncode == 0
    app = card / "office-monitor"
    (app / "settings.ini").write_bytes(b"[monitor]\nhumidity_offset = 3\n")
    (app / "exports").mkdir()
    (app / "exports" / "a.csv").write_bytes(b"data")
    (app / "exports" / "._a.csv").write_bytes(b"left alone")
    (source / "office_monitor" / "display.py").unlink()
    result = prepare(source, card)
    assert result.returncode == 0, result.stdout
    assert not (app / "office_monitor" / "display.py").exists()
    assert (app / "settings.ini").read_bytes() == b"[monitor]\nhumidity_offset = 3\n"
    assert tree(app / "exports") == {"a.csv": b"data", "._a.csv": b"left alone"}


@pytest.mark.parametrize("missing", ["config.txt", "cmdline.txt", "overlays", None])
def test_refuses_a_folder_that_is_not_a_card(source, card, missing):
    if missing is None:
        card = card / "nowhere"
    elif missing == "overlays":
        (card / missing).rmdir()
    else:
        (card / missing).unlink()
    before = tree(card) if card.exists() else None
    result = prepare(source, card)
    assert result.returncode != 0
    assert "Error:" in result.stdout
    assert (tree(card) if card.exists() else None) == before


def test_refuses_a_full_card(source, card, tmp_path):
    script(tmp_path / "bin", "df",
           "echo 'Filesystem 1024-blocks Used Available Capacity Mounted on'\n"
           "echo '/dev/x 1000 900 100 90% /x'\n")
    before = tree(card)
    result = prepare(source, card, PATH="%s:%s" % (tmp_path / "bin", os.environ["PATH"]))
    assert result.returncode != 0 and "free space" in result.stdout
    assert tree(card) == before


@pytest.mark.parametrize("break_it", ["unreadable source", "swap fails"])
def test_failed_update_leaves_the_old_app(source, card, tmp_path, break_it):
    assert prepare(source, card).returncode == 0
    before = tree(card)
    (source / "office_monitor" / "config.py").write_text("# newer\n")
    env = {}
    if break_it == "unreadable source":
        if os.geteuid() == 0:
            pytest.skip("root can read anything")
        (source / "office_monitor" / "window.py").chmod(0)
    else:
        script(tmp_path / "bin", "mv",
               'case "$1" in *office_monitor.new) exit 1 ;; esac\nexec /bin/mv "$@"\n')
        env["PATH"] = "%s:%s" % (tmp_path / "bin", os.environ["PATH"])
    result = prepare(source, card, **env)
    assert result.returncode != 0, result.stdout
    assert tree(card) == before


def test_recovers_an_interrupted_swap(source, card):
    assert prepare(source, card).returncode == 0
    app = card / "office-monitor"
    (app / "office_monitor").rename(app / "office_monitor.old")
    (source / "office_monitor" / "window.py").unlink()
    (source / "office_monitor" / "window.py").mkdir()  # makes the copy fail
    assert prepare(source, card).returncode != 0
    assert (app / "office_monitor" / "__main__.py").is_file()


@pytest.mark.parametrize("config, already", [
    (STOCK_CONFIG, False),
    (b"dtparam=i2c_arm=on\n", True),
    (b"[all]\ndtparam=audio=on,i2c_arm=on\n", True),
    (b"dtparam=i2c_arm=off\n", False),
    (b"dtparam=i2c_arm=on\ndtparam=i2c_arm=off\n", False),
    (b"dtparam=i2c_arm=on\n[pi0]\ndtparam=i2c_arm=off\n", False),
    (b"[pi5]\ndtparam=i2c_arm=on\n", False),
    (b"[pi5]\ndtparam=i2c_arm=on\n[all]\n", False),
    (b"a=1\r\n[pi5]\r\nb=2\r\n", False),
    (b"dtparam=i2c_arm=on\r\n", True),
    (b"a=1", False),
    (b"[pi5]\nb=2", False),
])
def test_config_txt(source, card, config, already):
    (card / "config.txt").write_bytes(config)
    result = prepare(source, card)
    assert result.returncode == 0, result.stdout
    new = (card / "config.txt").read_bytes()
    backup = card / "config.txt.before-office-monitor"
    if already:
        assert new == config and not backup.exists()
        return
    assert backup.read_bytes() == config
    assert new.startswith(config)
    eol = b"\r\n" if b"\r\n" in config else b"\n"
    assert new.endswith(eol + b"dtoverlay=" + eol + b"dtparam=i2c_arm=on" + eol)
    if eol == b"\r\n":
        assert new.count(b"\n") == new.count(b"\r\n")
    assert not config or new[len(config):].startswith(eol)
    sections = [line for line in new.splitlines() if line.startswith(b"[")]
    assert not sections or sections[-1] == b"[all]"
    assert prepare(source, card).returncode == 0
    assert (card / "config.txt").read_bytes() == new
    assert backup.read_bytes() == config


# setup.sh

class Pi:
    def __init__(self, base: Path, source: Path) -> None:
        self.root = base / "root"
        self.home = base / "home"
        self.bin = base / "bin"
        self.app = self.root / "boot" / "firmware" / "office-monitor"
        self.fstab = self.root / "etc" / "fstab"
        self.home.mkdir()
        (self.root / "etc").mkdir(parents=True)
        (self.root / "dev").mkdir()
        shutil.copytree(source / "office_monitor", self.app / "office_monitor")
        shutil.copy(source / "deploy" / "setup.sh", self.app)
        shutil.copy(source / "settings.ini", self.app)
        self.fstab.write_bytes(FSTAB)
        self.fstab.chmod(0o640)
        # The real python3 may lack PyQt5, so only the import check is faked.
        script(self.bin, "python3",
               'case "$2" in "import PyQt5.QtWidgets") exit 0 ;; esac\n'
               'exec "%s" "$@"\n' % sys.executable)
        script(self.bin, "sudo", "echo 'real sudo used' >&2\nexit 99\n")

    def setup(self, **env):
        env.setdefault("OFFICE_MONITOR_TEST_ROOT", str(self.root))
        return run(self.app / "setup.sh", HOME=str(self.home),
                   PATH="%s:/usr/bin:/bin" % self.bin, **env)


@pytest.fixture
def pi(tmp_path, source):
    return Pi(tmp_path, source)


def boot_line(options: bytes) -> bytes:
    return BOOT_LINE.replace(b"defaults", options)


IDS = b"uid=%d,gid=%d" % (os.getuid(), os.getgid())


def test_setup_first_run(pi):
    result = pi.setup()
    assert result.returncode == 0, result.stdout
    assert pi.fstab.read_bytes() == FSTAB.replace(BOOT_LINE, boot_line(b"defaults," + IDS))
    assert pi.fstab.stat().st_mode & 0o777 == 0o640
    assert (pi.root / "etc" / "fstab.before-office-monitor").read_bytes() == FSTAB
    assert sorted(p.name for p in (pi.root / "etc").iterdir()) == [
        "fstab", "fstab.before-office-monitor", "modules-load.d"]
    module = pi.root / "etc" / "modules-load.d" / "office-monitor.conf"
    assert module.read_text() == "i2c-dev\n"
    assert "(test) would run: modprobe i2c-dev" in result.stdout
    assert "password" in result.stdout
    assert "cannot be tried yet" in result.stdout
    assert "restart" in result.stdout.lower()
    assert not list(pi.app.rglob("__pycache__"))


def test_desktop_entry(pi):
    assert pi.setup().returncode == 0
    entries = [pi.home / ".local" / "share" / "applications" / "office-monitor.desktop",
               pi.home / "Desktop" / "office-monitor.desktop"]
    for entry in entries:
        lines = entry.read_text().splitlines()
        assert lines[0] == "[Desktop Entry]"
        for line in ("Name=Office Monitor", "Type=Application", "Terminal=false",
                     "Exec=env PYTHONDONTWRITEBYTECODE=1 python3 -m office_monitor",
                     "Icon=utilities-system-monitor"):
            assert line in lines
        path = [line[5:] for line in lines if line.startswith("Path=")]
        assert Path(path[0]).resolve() == pi.app.resolve()
        assert os.access(str(entry), os.X_OK)


def test_desktop_folder_from_xdg(pi):
    script(pi.bin, "xdg-user-dir", 'echo "$HOME/Bureau"\n')
    assert pi.setup().returncode == 0
    assert (pi.home / "Bureau" / "office-monitor.desktop").is_file()


def test_setup_second_run_changes_nothing(pi):
    assert pi.setup().returncode == 0
    before = tree(pi.root), tree(pi.home)
    inode = pi.fstab.stat().st_ino
    result = pi.setup()
    assert result.returncode == 0, result.stdout
    assert "already set up" in result.stdout
    assert (tree(pi.root), tree(pi.home)) == before
    assert pi.fstab.stat().st_ino == inode


@pytest.mark.parametrize("old, new", [
    (b"defaults,uid=4242,gid=4243", b"defaults," + IDS),
    (b"uid=4242,ro,umask=022", b"ro,umask=022," + IDS),
    (IDS + b",defaults", IDS + b",defaults"),
])
def test_fstab_options(pi, old, new):
    original = FSTAB.replace(BOOT_LINE, boot_line(old))
    pi.fstab.write_bytes(original)
    assert pi.setup().returncode == 0
    assert pi.fstab.read_bytes() == original.replace(boot_line(old), boot_line(new))


@pytest.mark.parametrize("original", [
    FSTAB.rstrip(b"\n"),
    FSTAB + b"\n\n",
    FSTAB.replace(b"  /boot/firmware  ", b"\t/boot/firmware\t"),
])
def test_fstab_other_bytes_preserved(pi, original):
    pi.fstab.write_bytes(original)
    assert pi.setup().returncode == 0
    changed = [(a, b) for a, b in zip(original.split(b"\n"), pi.fstab.read_bytes().split(b"\n"))
               if a != b]
    assert len(changed) == 1
    assert changed[0][1] == changed[0][0].replace(b"defaults", b"defaults," + IDS)
    assert len(pi.fstab.read_bytes()) == len(original) + len(IDS) + 1


@pytest.mark.parametrize("original", [
    FSTAB.replace(BOOT_LINE, b""),
    FSTAB + BOOT_LINE,
    FSTAB.replace(BOOT_LINE, b"/dev/x /boot/firmware vfat defaults\n"),
    FSTAB.replace(BOOT_LINE, b"#" + BOOT_LINE),
])
def test_fstab_unexpected_stops_with_nothing_changed(pi, original):
    pi.fstab.write_bytes(original)
    before = tree(pi.root), tree(pi.home)
    result = pi.setup()
    assert result.returncode != 0
    assert "Nothing was changed" in result.stdout
    assert (tree(pi.root), tree(pi.home)) == before


@pytest.mark.parametrize("rejected", ["the draft", "the installed file"])
def test_findmnt_rejection_keeps_the_old_fstab(pi, rejected):
    """Rejecting the draft stops early; rejecting the installed file restores it."""
    if rejected == "the draft":
        body = 'case "$3" in */original) exit 0 ;; esac\nexit 1\n'
    else:
        body = 'case "$3" in "%s") exit 1 ;; esac\nexit 0\n' % pi.fstab
    script(pi.bin, "findmnt", body)
    result = pi.setup()
    assert result.returncode != 0, result.stdout
    assert ("put back" in result.stdout) == (rejected == "the installed file")
    assert pi.fstab.read_bytes() == FSTAB
    assert pi.fstab.stat().st_mode & 0o777 == 0o640
    assert not (pi.root / "etc" / "fstab.office-monitor.new").exists()


def test_setup_says_which_image_without_pyqt(pi):
    script(pi.bin, "python3", "exit 1\n")
    result = pi.setup()
    assert result.returncode != 0 and "with desktop" in result.stdout
    assert pi.fstab.read_bytes() == FSTAB


def test_setup_refuses_root(pi):
    script(pi.bin, "id", "echo 0\n")
    result = pi.setup()
    assert result.returncode != 0 and "root" in result.stdout
    assert pi.fstab.read_bytes() == FSTAB


@pytest.mark.skipif(sys.platform == "linux", reason="would really run on Linux")
def test_setup_refuses_a_mac(pi):
    result = pi.setup(OFFICE_MONITOR_TEST_ROOT="")
    assert result.returncode != 0 and "Raspberry Pi" in result.stdout
    assert pi.fstab.read_bytes() == FSTAB


def test_sensor_failure_gives_wiring_hints(pi):
    (pi.root / "dev" / "i2c-1").write_bytes(b"")  # opens, but is not a sensor
    result = pi.setup()
    assert result.returncode == 0, result.stdout
    assert "did not answer" in result.stdout and "pin 1" in result.stdout


def test_sensor_success(pi):
    (pi.root / "dev" / "i2c-1").write_bytes(b"")
    (pi.app / "office_monitor" / "sensor.py").write_text(
        "class Si7021:\n"
        "    def __init__(self, *args): pass\n"
        "    def read(self): return 71.25, 33.0\n")
    result = pi.setup()
    assert "temperature is 71.2 F and the humidity is 33.0%" in result.stdout, result.stdout

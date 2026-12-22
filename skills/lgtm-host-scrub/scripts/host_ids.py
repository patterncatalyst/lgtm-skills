#!/usr/bin/env python3
"""Find and remove details that identify the development machine or its owner.

A public repository must not name the machine it was built on: home paths, the
account name, the hostname, the laptop and CPU model, the exact kernel build, the
machine-id, MAC addresses, the root filesystem UUID. This tool finds them and
replaces them, without ever writing them down itself: this machine's own values
are read at run time, everything else is matched by generic patterns.

    host_ids.py check   [--repo DIR]           tracked files; exit 1 on a hit (CI-safe)
    host_ids.py scrub   [--repo DIR] [PATH...]  rewrite files in place (default: tracked)
    host_ids.py scrub --dry-run ...             change nothing; exit 1 if a file would change
    host_ids.py filter  [--repo DIR]            scrub stdin to stdout (captured logs); the
                                                repo path becomes <repo> (default: the git
                                                repo holding the working directory, if any)
    host_ids.py history [--repo DIR] [--emit-rules FILE] [--range REVS]
                                                scan every blob and message in all refs
                                                (or only the revisions in REVS, such as
                                                "<sha> --not --remotes=origin" for a
                                                pre-push hook); optionally write git
                                                filter-repo rules
    host_ids.py local   [--repo DIR]            inventory of local copies of old history
    host_ids.py self-test                       planted cases in a throwaway repo

Hits are reported as `path:line: category`, never with the matched value, so a CI
log does not republish what it found. The rules file written by --emit-rules does
hold the values: it must live outside the repository and be deleted after use.

Office files (.pptx, .docx, .xlsx, .odp, ...) are zip archives: their XML parts,
which hold the author metadata and the slide or page text, are checked and scrubbed
too, and reported as `path!part:line: category` (`path!part#text` for the part's text
with the XML tags removed). A zip that cannot be read safely (corrupt, encrypted, over
the size limits) is reported as `archive-unreadable`, so it never passes unscanned.

With --range, a commit that changes .host-scrub.toml is reported as `config-change`
(the config can switch the scan off); HOST_SCRUB_CONFIG_OK=1 accepts it for one run.

Besides the machine, two things identify the owner: their full name (read from the
account's GECOS field; replaced with `git config --global user.name` when that is a
different name, such as a brand, else with "the author"; HOST_SCRUB_OWNER_REPL
overrides it) and the layout of their home
directory (`~/<dir>/<name>` where that path exists on this machine).

Optional per-repo config `.host-scrub.toml` (committed; holds no identifiers):

    skip = ["scripts/validate.py"]               # files never checked or scrubbed
    cpu_class = "Intel 8-core/16-thread laptop CPU"   # override the derived class
    [allow]                                      # path globs exempt from a category
    kernel-build = ["scripts/lab/*.sh"]
    [allow_match]                                # regexes for public values, any file
    kernel-build = ['^8[.]4[.]2-200[.]fc98']     # e.g. the lab guest's pinned kernel
    home-path = ['^/home/fedora$']               # the guest's cloud-init account

Extra literals that identify the machine or the owner but are not discoverable (an
old hostname, a former account, private project or customer codenames) go in a file
outside every repository, one per line, `value` or `value==>replacement`, matched
without regard to case: $HOST_SCRUB_EXTRA, else ~/.config/host-scrub/extra.txt.

Stdlib only; Python 3.11 or newer.
"""

from __future__ import annotations

import argparse
import contextlib
import fnmatch
import getpass
import gzip
import html
import io
import os
import platform
import re
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

SELF = Path(__file__).resolve()
CONFIG_NAME = ".host-scrub.toml"
# Names too common to search for as words; a CI runner's account is "runner".
COMMON_NAMES = {
    "root", "user", "runner", "fedora", "ubuntu", "debian", "admin", "localhost",
    "github", "build", "builder", "docker", "vagrant", "ec2-user", "cloud-user",
}  # fmt: skip
# Placeholders that are fine after /home/ or /Users/.
HOME_PLACEHOLDERS = {"user", "you", "username", "me", "name", "runner"}
PLACEHOLDER_ALT = "|".join(sorted(HOME_PLACEHOLDERS))


# ----------------------------------------------------------------- the machine
@dataclass
class Runtime:
    """This machine's identifying values, read now and never written to disk."""

    account: list[str] = field(default_factory=list)
    hostname: list[str] = field(default_factory=list)
    home: str = ""
    repo_path: str = ""
    cpu_model: str = ""
    cpu_class: str = "CPU"
    products: list[str] = field(default_factory=list)
    kernel_release: str = ""
    kernel_version: str = ""
    machine_ids: list[str] = field(default_factory=list)
    macs: list[str] = field(default_factory=list)
    boot_uuids: list[str] = field(default_factory=list)
    extra: list[tuple[str, str]] = field(default_factory=list)
    owner_names: list[str] = field(default_factory=list)
    owner_repl: str = "the author"
    home_dir: str = ""  # the real $HOME, for local-path lookups


def _read(path: str) -> str:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _run(*args: str) -> str:
    try:
        return subprocess.run(
            args, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _cpu_class() -> str:
    info = _read("/proc/cpuinfo")
    vendor = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}
    v = next((vendor.get(m) for m in re.findall(r"vendor_id\s*:\s*(\S+)", info)), None)
    if not v and platform.system() == "Darwin":
        brand = _run("sysctl", "-n", "machdep.cpu.brand_string")
        v = "Apple" if brand.startswith("Apple") else "Intel"
    cores = {
        (p, c)
        for p, c in re.findall(
            r"physical id\s*:\s*(\d+).*?core id\s*:\s*(\d+)", info, re.DOTALL
        )
    }
    threads = os.cpu_count() or 0
    chassis = _read("/sys/class/dmi/id/chassis_type")
    kind = "laptop " if chassis in {"8", "9", "10", "14", "31", "32"} else ""
    shape = f"{len(cores)}-core/{threads}-thread " if cores and threads else ""
    return f"{v or 'x86'} {shape}{kind}CPU".replace("  ", " ")


def _extra_literals() -> list[tuple[str, str]]:
    path = os.environ.get("HOST_SCRUB_EXTRA") or str(
        Path.home() / ".config/host-scrub/extra.txt"
    )
    out = []
    for line in _read(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        value, _, repl = line.partition("==>")
        out.append((value, repl or "redacted"))
    return out


def gather(repo: Path | None) -> Runtime:
    rt = Runtime()
    home = os.environ.get("HOME", "")
    names = set()
    try:
        names.add(getpass.getuser())
    except (OSError, KeyError):
        pass
    if m := re.match(r"/(?:home|Users)/([^/]+)", home):
        names.add(m.group(1))
        rt.home = m.group(0)
    rt.account = sorted(n for n in names if n)
    host = socket.gethostname()
    rt.hostname = sorted({h for h in (host, host.split(".")[0]) if h})
    if repo is not None:
        rt.repo_path = str(repo.resolve())
    for line in _read("/proc/cpuinfo").splitlines():
        if line.startswith("model name"):
            rt.cpu_model = line.split(":", 1)[1].strip()
            break
    if not rt.cpu_model and platform.system() == "Darwin":
        rt.cpu_model = _run("sysctl", "-n", "machdep.cpu.brand_string")
    rt.cpu_class = _cpu_class()
    for f in ("product_name", "product_version", "product_family", "board_name"):
        v = _read(f"/sys/class/dmi/id/{f}")
        if (
            len(v) >= 4
            and not re.fullmatch(r"(?i)none|default string|to be filled.*|\d+", v)
            and not GENERIC_VM_PRODUCT.search(v)
        ):
            rt.products.append(v)
    if platform.system() == "Linux":
        rt.kernel_release = _run("uname", "-r")
        rt.kernel_version = _run("uname", "-v")
    rt.machine_ids = sorted(
        {v for v in (_read("/etc/machine-id"), _read("/var/lib/dbus/machine-id")) if v}
    )
    for d in Path("/sys/class/net").glob("*"):
        mac = _read(str(d / "address")).lower()
        if mac and d.name != "lo" and mac != "00:00:00:00:00:00":
            rt.macs.append(mac)
    rt.macs = sorted(set(rt.macs))
    rt.boot_uuids = re.findall(r"UUID=([0-9a-fA-F-]{36})", _read("/proc/cmdline"))
    rt.extra = _extra_literals()
    rt.home_dir = home
    rt.owner_names, rt.owner_repl = _owner()
    return rt


def _owner() -> tuple[list[str], str]:
    """The account holder's full name (GECOS) and what it becomes in public text.

    Only a name of two or more words is used: a one-word GECOS field is usually the
    account name again, which the `account` rule already covers.
    """
    try:
        import pwd

        name = pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0].strip()
    except (ImportError, KeyError):
        name = ""
    if len(name.split()) < 2:
        return [], "the author"
    repl = os.environ.get("HOST_SCRUB_OWNER_REPL") or _run(
        "git", "config", "--global", "user.name"
    )
    if not repl or repl.casefold() == name.casefold():
        repl = "the author"
    return [name], repl


# ----------------------------------------------------------------- the rules
@dataclass(frozen=True)
class Rule:
    category: str
    pattern: re.Pattern[str]
    replacement: str  # a re.sub template
    literal: str = ""  # set for a runtime literal; used for filter-repo rules
    accept: Callable[[re.Match[str]], bool] | None = None  # extra test on a match

    def matches(self, text: str):
        """The pattern's matches that also pass `accept`."""
        for m in self.pattern.finditer(text):
            if self.accept is None or self.accept(m):
                yield m


def _lit(
    category: str, value: str, repl: str, word: bool = False, icase: bool = False
) -> Rule:
    pat = re.escape(value)
    if word:
        pat = rf"(?<![A-Za-z0-9_]){pat}(?![A-Za-z0-9_])"
    flags = re.IGNORECASE if icase else 0
    return Rule(
        category, re.compile(pat, flags), repl.replace("\\", "\\\\"), literal=value
    )


def _major_minor(release: str) -> str:
    m = re.match(r"(\d+\.\d+)", release)
    return m.group(1) if m else "redacted"


def _preempt(version: str) -> str:
    m = re.search(r"PREEMPT_RT|PREEMPT_DYNAMIC|PREEMPT\b", version)
    return m.group(0) if m else "SMP"


INTEL_PART = r"i[3579]-\d{4,5}[A-Z]{0,2}"
# DMI product strings of hypervisors and cloud VMs: generic, never identifying.
GENERIC_VM_PRODUCT = re.compile(
    r"(?i)virtual machine|standard pc|kvm|qemu|vmware|virtualbox|bochs|hvm domu|"
    r"google compute engine|openstack|amazon ec2|droplet|cloud server"
)
KERNEL_BUILD = (
    r"(?<!kernel-)(?<![\w.-])(\d+\.\d+)\.\d+-\d+(?:\.\w+)*?\.(?:fc|el)\d+(?:_\d+)?"
    r"\.(?:x86_64|aarch64)(?!\.rpm)\b"
    r"|(?<![\w.-])(\d+\.\d+)\.\d+-\d+-(?:generic|lowlatency|amd64|arm64|cloud-amd64)\b"
)
# The same release written without its architecture ("kernel 8.4.2-200.fc98"). A bare
# name-version-release would also match every Fedora package version, so this form is
# matched after a word that says it is a kernel (allowing quotes, markup or a line break
# in between), or by the shape of a Fedora kernel release: a three-digit release number
# in the 100s to 300s, which ordinary packages do not use.
KERNEL_BUILD_NOARCH = (
    r"\b((?:[Kk]ernel|Linux|vmlinuz-|uname -r)\W{0,8}?(?:<code>)?)"
    r"(\d+\.\d+)\.\d+-\d+(?:\.\w+)*?\.(?:fc|el)\d+(?:_\d+)?\b"
    r"(?!\.(?:x86_64|aarch64|src|rpm))"
    r"|(?<![\w.-])()([4-9]\.\d+)\.\d+-[1-3]\d\d\.fc\d+\b(?!\.(?:x86_64|aarch64|src|rpm))"
)


def generic_rules(cpu_class: str) -> list[Rule]:
    """Patterns that catch identifiers from any machine, not just this one.

    A match becomes this machine's CPU class when the vendor agrees, else the bare vendor.
    """

    def cls(vendor: str) -> str:
        c = cpu_class if cpu_class.startswith(vendor) else f"{vendor} CPU"
        return c.replace("\\", "\\\\")

    cpu, amd = cls("Intel"), cls("AMD")
    return [
        Rule(
            "cpu-model",
            re.compile(
                rf"(?:\d+(?:st|nd|rd|th) Gen )?Intel\(R\) Core\(TM\) (?:{INTEL_PART}|Ultra \d \d{{3}}[A-Z]?)"
                r"(?: (?:CPU )?@ [\d.]+GHz)?"
            ),
            cpu,
        ),
        Rule(
            "cpu-model",
            re.compile(
                rf"(?<![A-Za-z0-9+/=-])(?:\d+(?:st|nd|rd|th)[- ][Gg]en )?(?:Intel(?: Core)? )?{INTEL_PART}\b"
            ),
            cpu,
        ),
        Rule("cpu-model", re.compile(r"\bCore Ultra [579] \d{3}[A-Z]{0,2}\b"), cpu),
        Rule(
            "cpu-model",
            re.compile(r"\bAMD Ryzen(?: AI)?(?: PRO)? \d+ \w*\d{3,4}\w*"),
            amd,
        ),
        Rule(
            "cpu-model", re.compile(r"\bRyzen(?: AI)?(?: PRO)? \d+ \w*\d{3,4}\w*"), amd
        ),
        Rule(
            "cpu-model",
            re.compile(r"Intel\(R\) Xeon\(R\)[^\"\n]{0,40}?(?=\"|$|\n|  )"),
            cpu,
        ),
        Rule("cpu-model", re.compile(r"\bXeon (?:[A-Z]{1,2}-?)?\d{4}[A-Z]?\b"), cpu),
        Rule(
            "product-name",
            re.compile(
                r'("product_(?:name|version|family)"\s*:\s*)"(?!redacted")[^"]+"'
            ),
            r'\1"redacted"',
        ),
        Rule("kernel-build", re.compile(KERNEL_BUILD), r"\1\2"),
        Rule("kernel-build", re.compile(KERNEL_BUILD_NOARCH), r"\1\2\3\4"),
        Rule(
            "kernel-version",
            re.compile(
                r"#\d+(?: SMP)?(?: (PREEMPT_DYNAMIC|PREEMPT_RT|PREEMPT))? \w{3} \w{3} +\d{1,2} "
                r"\d\d:\d\d:\d\d (?:UTC|[A-Z]{3,4}) \d{4}"
            ),
            r"\1",
        ),
        Rule(
            "boot-uuid", re.compile(r"root=UUID=[0-9a-fA-F-]{36}"), "root=UUID=<uuid>"
        ),
        Rule("boot-uuid", re.compile(r"BOOT_IMAGE=\S+"), "BOOT_IMAGE=<redacted>"),
        Rule(
            "home-path",
            re.compile(
                rf"/(?:home|Users)/(?!(?:{PLACEHOLDER_ALT})(?:/|\b))[A-Za-z0-9._-]+(?=/|\b)"
            ),
            "~",
        ),
    ]


def runtime_rules(rt: Runtime) -> list[Rule]:
    """Literal rules for this machine's values. Longest and most specific first."""
    rules: list[Rule] = []
    if rt.repo_path and rt.home and rt.repo_path.startswith(rt.home):
        rules.append(_lit("home-path", rt.repo_path, "<repo>"))
    for value, repl in rt.extra:
        rules.append(_lit("extra", value, repl, icase=True))
    for name in rt.owner_names:
        # "Copyright 2026 Brand (Full Name)" becomes "Copyright 2026 Brand".
        if rt.owner_repl != "the author":
            rules.append(
                _lit(
                    "owner-name", f"{rt.owner_repl} ({name})", rt.owner_repl, icase=True
                )
            )
        rules.append(_lit("owner-name", name, rt.owner_repl, word=True, icase=True))
    # Before home-path, which would turn it into a ~/ path. A root home ("/") would make
    # every existing absolute path a hit, so it gets no rule.
    if len(rt.home_dir.rstrip("/")) >= 2:
        rules.append(local_path_rule(rt.home_dir))
    if rt.home:
        rules.append(_lit("home-path", rt.home, "~"))
    if rt.cpu_model:
        rules.append(_lit("cpu-model", rt.cpu_model, rt.cpu_class))
    for p in sorted(rt.products, key=len, reverse=True):
        rules.append(_lit("product-name", p, "redacted"))
    if rt.kernel_version and "PREEMPT_RT" not in rt.kernel_version:
        rules.append(
            _lit("kernel-version", rt.kernel_version, _preempt(rt.kernel_version))
        )
    if rt.kernel_release:
        rules.append(
            _lit("kernel-build", rt.kernel_release, _major_minor(rt.kernel_release))
        )
    for mid in rt.machine_ids:
        rules.append(_lit("machine-id", mid, "<machine-id>", word=True))
    for mac in rt.macs:
        rules.append(_lit("mac", mac, "00:00:00:00:00:00", icase=True))
    for u in rt.boot_uuids:
        rules.append(_lit("boot-uuid", u, "<uuid>", icase=True))
    for h in sorted(rt.hostname, key=len, reverse=True):
        if len(h) >= 4 and h.lower() not in COMMON_NAMES:
            rules.append(_lit("hostname", h, "host", word=True))
    for a in rt.account:
        if len(a) >= 3 and a.lower() not in COMMON_NAMES:
            rules.append(_lit("account", a, "user", word=True))
    return rules


LOCAL_PATH_TAIL = (
    r"/(?P<dir>(?!\.)[A-Za-z0-9_][A-Za-z0-9._-]*)"
    r"/(?P<name>(?!\.)[A-Za-z0-9_](?:[A-Za-z0-9._-]*[A-Za-z0-9_-])?)"
)  # <name> never ends in a dot, so "see ~/Dev/project." still finds the path


def local_path_rule(home_dir: str) -> Rule:
    """`~/<dir>/<name>` (or `$HOME/...`, or this home's absolute path) where that path
    exists in this home: the owner's own layout (`~/Dev/<private-project>`), not a
    generic example. Dot directories such as `~/.config/x` are conventions every reader
    shares, so they are left alone. The replacement keeps `<name>` and drops the home
    layout in front of it."""
    home = Path(home_dir)
    prefix = rf"(?:~|\$HOME|\$\{{HOME\}}|{re.escape(home_dir.rstrip('/'))})"
    pattern = re.compile(prefix + LOCAL_PATH_TAIL)

    def exists(m: re.Match[str]) -> bool:
        try:
            return (home / m["dir"] / m["name"]).exists()
        except OSError:
            return False

    return Rule("local-path", pattern, r"\g<name>", accept=exists)


def on_ci_runner() -> bool:
    """True on a hosted CI runner, whose own values say nothing about the developer's machine."""
    return os.environ.get("CI", "").lower() == "true" or "GITHUB_ACTIONS" in os.environ


def all_rules(rt: Runtime) -> list[Rule]:
    """This machine's literal values, then the generic patterns. On a CI runner only the
    generic patterns apply: the runner's hostname, DMI and kernel are a cloud VM's, and
    matching them would flag ordinary words ("Virtual Machine") in the repo."""
    if on_ci_runner():
        return generic_rules(rt.cpu_class)
    return runtime_rules(rt) + generic_rules(rt.cpu_class)


# ----------------------------------------------------------------- config
@dataclass
class Config:
    skip: list[str] = field(default_factory=list)
    allow: dict[str, list[str]] = field(default_factory=dict)
    allow_match: dict[str, list[re.Pattern[str]]] = field(default_factory=dict)
    cpu_class: str = ""

    def skipped(self, rel: str) -> bool:
        return any(fnmatch.fnmatch(rel, g) for g in self.skip)

    def allowed(self, category: str, rel: str) -> bool:
        return any(fnmatch.fnmatch(rel, g) for g in self.allow.get(category, []))

    def value_allowed(self, category: str, value: str) -> bool:
        """True when a matched value is a known public string, such as a guest's pin."""
        return any(p.search(value) for p in self.allow_match.get(category, []))


def load_config(repo: Path) -> Config:
    path = repo / CONFIG_NAME
    if path.is_file():
        text = path.read_text(encoding="utf-8")
    else:  # a bare mirror: read the committed config from HEAD
        text = _run("git", "-C", str(repo), "show", f"HEAD:{CONFIG_NAME}")
    if not text:
        return Config()
    data = tomllib.loads(text)
    return Config(
        skip=list(data.get("skip", [])),
        allow={k: list(v) for k, v in data.get("allow", {}).items()},
        allow_match={
            k: [re.compile(x) for x in v]
            for k, v in data.get("allow_match", {}).items()
        },
        cpu_class=str(data.get("cpu_class", "")),
    )


# ----------------------------------------------------------------- files
def repo_root(start: Path) -> Path:
    """The work tree root, or the repository itself when it is bare (a mirror clone)."""
    out = _run("git", "-C", str(start), "rev-parse", "--show-toplevel")
    if out:
        return Path(out)
    if _run("git", "-C", str(start), "rev-parse", "--is-bare-repository") == "true":
        return start.resolve()
    sys.exit(f"host_ids: {start} is not a git repository")


def tracked(repo: Path) -> list[str]:
    res = subprocess.run(
        ["git", "-C", str(repo), "ls-files", "-z"], capture_output=True, check=True
    )
    return [n for n in res.stdout.decode().split("\0") if n]


GZIP_MAX = 256 * 1024 * 1024  # uncompressed bytes of one .gz
GZIP_MEMBERS_MAX = 10000
GZIP_CHUNK = 64 * 1024
GZIP_MAGIC = b"\x1f\x8b"
ZIP_MAGIC = b"PK\x03\x04"
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


def gunzip(raw: bytes, limit: int | None = None) -> bytes:
    """Every member of a gzip stream, at most `limit` bytes (GZIP_MAX by default), in
    time linear in the input. Raises ArchiveUnreadable when the stream is corrupt,
    truncated, too large, has too many members or has data after it, so it fails closed
    instead of passing unscanned."""
    limit = GZIP_MAX if limit is None else limit
    view, pos, size, members = memoryview(raw), 0, 0, 0
    chunks: list[bytes] = []
    while view[pos : pos + 2] == GZIP_MAGIC:
        members += 1
        if members > GZIP_MEMBERS_MAX:
            raise ArchiveUnreadable("too many gzip members")
        d = zlib.decompressobj(16 + zlib.MAX_WBITS)
        while not d.eof:
            if pos >= len(view):
                raise ArchiveUnreadable("truncated gzip")
            piece = view[pos : pos + GZIP_CHUNK]
            pos += len(piece)
            try:
                out = d.decompress(piece, limit - size + 1)
            except zlib.error as e:
                raise ArchiveUnreadable("corrupt gzip") from e
            size += len(out)
            chunks.append(out)
            if size > limit or d.unconsumed_tail:
                raise ArchiveUnreadable("gzip over the size limit")
        pos -= len(d.unused_data)
    if bytes(view[pos:]).strip(b"\0"):  # bytes after the last member go unscanned
        raise ArchiveUnreadable("data after the gzip stream")
    out = b"".join(chunks)
    chunks.clear()
    return out


def text_encoding(data: bytes) -> str:
    return "utf-16" if data[:2] in UTF16_BOMS else "utf-8"


def decode(raw: bytes) -> str | None:
    """The text of a file (gzip and UTF-16 included), or None when it is binary.
    Raises ArchiveUnreadable for a gzip that cannot be read safely."""
    if raw[:2] == GZIP_MAGIC:
        raw = gunzip(raw)
    try:
        return raw.decode(text_encoding(raw))
    except UnicodeDecodeError:
        return None


def gzip_n(data: bytes) -> bytes:
    """Compress like `gzip -n`: no stored file name, mtime 0."""
    return gzip.compress(data, mtime=0)


def scrub_text(text: str, rules: list[Rule], cfg: Config, rel: str) -> str:
    for r in rules:
        if cfg.allowed(r.category, rel):
            continue

        def sub(m: re.Match[str], r: Rule = r) -> str:
            if cfg.value_allowed(r.category, m.group(0)):
                return m.group(0)
            if r.accept is not None and not r.accept(m):
                return m.group(0)
            return m.expand(r.replacement)

        text = r.pattern.sub(sub, text)
    return text


# Zip archives whose XML parts are documents: OOXML ([Content_Types].xml) and
# OpenDocument (mimetype). Jars, wheels and other zips are left alone.
OFFICE_MARKERS = ("[Content_Types].xml", "mimetype")
OFFICE_PART_MAX = 32 * 1024 * 1024  # one XML part, uncompressed
OFFICE_TOTAL_MAX = 256 * 1024 * 1024  # all XML parts of one file
OFFICE_ARCHIVE_MAX = 1024 * 1024 * 1024  # every member, when a scrub rewrites the zip
OFFICE_MEMBERS_MAX = 20000
PARAGRAPH_END = re.compile(r"</(?:a|w|text|draw):p>|</text:h>")
XML_TAG = re.compile(r"<[^>]*>")


class ArchiveUnreadable(Exception):
    """A zip that cannot be read safely: corrupt, encrypted, too large, or with
    duplicate members. Callers report it as a hit, so an unreadable file fails closed
    rather than passing unscanned."""


def _decode_part(data: bytes) -> str:
    enc = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    try:
        return data.decode(enc)
    except UnicodeDecodeError as e:
        raise ArchiveUnreadable("undecodable XML part") from e


def zip_members(
    raw: bytes, budget: list[int] | None = None, office_only: bool = False
) -> tuple[list[tuple[zipfile.ZipInfo, bytes]], bool] | None:
    """The members of a zip as bytes, and whether it is an Office file, whose members are
    then its XML parts only. None when `raw` is not a zip, or with `office_only` not an
    Office file. budget[0] holds the bytes still allowed to be unpacked. Raises
    ArchiveUnreadable for a zip that cannot be read safely."""
    if raw[:4] != ZIP_MAGIC:
        return None
    budget = [OFFICE_TOTAL_MAX] if budget is None else budget
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        infos = z.infolist()
        office = any(i.filename in OFFICE_MARKERS for i in infos)
        if office_only and not office:
            return None
        names = [i.filename for i in infos]
        if len(infos) > OFFICE_MEMBERS_MAX or len(set(names)) != len(names):
            raise ArchiveUnreadable("too many or duplicate members")
        members = []
        for i in infos:
            if i.is_dir() or (office and not i.filename.endswith((".xml", ".rels"))):
                continue
            if i.file_size > OFFICE_PART_MAX or i.file_size > budget[0]:
                raise ArchiveUnreadable("members over the size limit")
            data = z.read(
                i
            )  # stops at the declared size, so a lying header cannot grow it
            budget[0] -= len(data)
            members.append((i, data))
        return members, office
    except ArchiveUnreadable:
        raise
    except Exception as e:  # corrupt deflate, encrypted member, bad header, ...
        raise ArchiveUnreadable(type(e).__name__) from e


def office_parts(raw: bytes) -> list[tuple[zipfile.ZipInfo, str]] | None:
    """The XML parts of an Office file; None for anything else. Raises
    ArchiveUnreadable."""
    got = zip_members(raw, office_only=True)
    return [(i, _decode_part(d)) for i, d in got[0]] if got else None


PRINTABLE = bytes([9, 10, 13, *range(32, 127)])


def as_text(data: bytes) -> str | None:
    """The text of `data`, or None when it is binary. UTF-8, and UTF-16 with a BOM,
    decode strictly. Data that is mostly printable ASCII but does not decode (Latin-1,
    a damaged UTF-16 file) is read with replacement characters, so its ASCII is still
    scanned rather than skipped as binary."""
    try:
        return data.decode(text_encoding(data))
    except UnicodeDecodeError:
        pass
    if data[:2] in UTF16_BOMS:
        return data.decode("utf-16", errors="replace")
    if len(data.translate(None, PRINTABLE)) * 10 <= len(data):
        return data.decode("utf-8", errors="replace")
    return None


ARCHIVE_DEPTH_MAX = 3  # a gzip or zip inside a gzip or zip, three levels deep
UNPACK_MAX = 256 * 1024 * 1024  # every byte unpacked from one file, nesting included


def content_units(raw: bytes) -> list[tuple[str, str]]:
    """(suffix, text) units to scan in one file: ("", text) for a text file or a
    gzipped one, ("!member", text) for each text member of a zip, with nested archives
    opened down to ARCHIVE_DEPTH_MAX under one unpack budget for the whole file, and []
    for other binaries. Raises ArchiveUnreadable, which callers report as a hit."""
    return _units(raw, "", 0, [UNPACK_MAX])


def _leaf(data: bytes, budget: list[int]) -> bytes:
    """Only leaf bytes count against the budget: an archive about to be opened is
    refunded, and its own contents are charged as they are unpacked."""
    if data[:2] == GZIP_MAGIC or data[:4] == ZIP_MAGIC:
        budget[0] += len(data)
    return data


def _units(
    raw: bytes, label: str, depth: int, budget: list[int]
) -> list[tuple[str, str]]:
    archive = raw[:2] == GZIP_MAGIC or raw[:4] == ZIP_MAGIC
    if archive and depth >= ARCHIVE_DEPTH_MAX:
        raise ArchiveUnreadable("archives nested too deep")
    if raw[:2] == GZIP_MAGIC:
        out = gunzip(raw, min(GZIP_MAX, budget[0]))
        budget[0] -= len(out)
        return _units(_leaf(out, budget), label, depth + 1, budget)
    got = zip_members(raw, budget)
    if got:
        members, office = got
        if office:
            parts = [(i, _decode_part(d)) for i, d in members]
            return [(f"{label}!{w}", t) for w, t in office_units(parts)]
        units: list[tuple[str, str]] = []
        for i, d in members:
            units += _units(
                _leaf(d, budget), f"{label}!{i.filename}", depth + 1, budget
            )
        return units
    text = as_text(raw)
    return [] if text is None else [(label, text)]


def office_units(parts: list[tuple[zipfile.ZipInfo, str]]) -> list[tuple[str, str]]:
    """(label, text) to scan for each part: the raw XML, and its text with the tags
    removed, so a name split across formatting runs (`<a:t>Jo</a:t><a:t>e</a:t>`) or
    written with entities is still found. Only the raw XML can be scrubbed."""
    units = []
    for i, t in parts:
        units.append((i.filename, t))
        plain = html.unescape(XML_TAG.sub("", PARAGRAPH_END.sub("\n", t)))
        if plain.strip() and plain != t:
            units.append((f"{i.filename}#text", plain))
    return units


def safe(text: str) -> str:
    """A path or ref name made safe to print: control characters become '?'."""
    return re.sub(r"[\x00-\x1f\x7f]", "?", text)


def scrub_office(raw: bytes, rules: list[Rule], cfg: Config, rel: str) -> bytes | None:
    """The Office file with its text parts scrubbed, or None when nothing changed."""
    parts = office_parts(raw)
    if not parts:
        return None
    try:
        if sum(i.file_size for i in zipfile.ZipFile(io.BytesIO(raw)).infolist()) > (
            OFFICE_ARCHIVE_MAX
        ):
            raise ArchiveUnreadable("archive over the size limit")
    except zipfile.BadZipFile as e:
        raise ArchiveUnreadable("BadZipFile") from e
    # Allow globs name the file in the repository, not the part inside it.
    new_parts = {i.filename: scrub_text(t, rules, cfg, rel) for i, t in parts}
    if all(new_parts[i.filename] == t for i, t in parts):
        return None
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as zin, zipfile.ZipFile(out, "w") as zout:
        for i in zin.infolist():  # same order, same compression: mimetype stays first
            data = zin.read(i)
            if i.filename in new_parts:
                enc = "utf-16" if data[:2] in UTF16_BOMS else "utf-8"
                if data[:3] == b"\xef\xbb\xbf":
                    enc = "utf-8-sig"
                data = new_parts[i.filename].encode(enc)
            zout.writestr(i, data)
    return out.getvalue()


def hits(text: str, rules: list[Rule], cfg: Config, rel: str) -> list[tuple[int, str]]:
    found = []
    for r in rules:
        if cfg.allowed(r.category, rel):
            continue
        for m in r.matches(text):
            if r.category == "home-path" and m.group(0) in ("~", "<repo>"):
                continue
            if cfg.value_allowed(r.category, m.group(0)):
                continue
            found.append((text.count("\n", 0, m.end() - 1) + 1, r.category))
    return sorted(set(found))


# The tool's path in the lgtm-skills repo. History mode has no file on disk to compare,
# so it exempts this exact path (and the root config), never a file merely named alike.
OWN_PATH = "skills/lgtm-host-scrub/scripts/host_ids.py"


def is_self(repo: Path, rel: str) -> bool:
    """The tool itself, or the config that lists allowed patterns."""
    if rel == CONFIG_NAME:
        return True
    try:
        return (repo / rel).resolve() == SELF
    except OSError:
        return False


# ----------------------------------------------------------------- commands
def setup(repo_arg: str | None) -> tuple[Path, Config, list[Rule]]:
    repo = repo_root(Path(repo_arg or "."))
    cfg = load_config(repo)
    rt = gather(repo)
    if cfg.cpu_class:
        rt.cpu_class = cfg.cpu_class
    return repo, cfg, all_rules(rt)


def cmd_check(repo: Path, cfg: Config, rules: list[Rule]) -> int:
    n_files = n_hits = 0
    literal = [r for r in rules if r.literal]
    for rel in tracked(repo):
        if cfg.skipped(rel):
            continue
        # The tool and its config carry fake examples of every pattern by design, so they
        # are checked for this machine's own values only.
        file_rules = literal if is_self(repo, rel) else rules
        try:
            raw = (repo / rel).read_bytes()
        except OSError:
            continue
        try:
            units = [(rel + suffix, t) for suffix, t in content_units(raw)]
        except ArchiveUnreadable:
            print(f"{safe(rel)}: archive-unreadable")
            n_files += 1
            n_hits += 1
            continue
        if not units:
            continue
        n_files += 1
        for where, body in units:
            for line, cat in hits(body, file_rules, cfg, rel):
                print(f"{safe(where)}:{line}: {cat}")
                n_hits += 1
    print(f"host_ids check: {n_files} text file(s), {n_hits} hit(s)", file=sys.stderr)
    return 1 if n_hits else 0


def cmd_scrub(
    repo: Path, cfg: Config, rules: list[Rule], paths: list[str], dry_run: bool
) -> int:
    if paths:
        files = []
        for p in map(Path, paths):
            if p.is_dir():
                files += [
                    f
                    for f in sorted(p.rglob("*"))
                    if f.is_file() and ".git" not in f.parts
                ]
            elif p.is_file():
                files.append(p)
    else:
        files = [repo / rel for rel in tracked(repo)]
    changed, unreadable, manual = [], [], []
    for f in files:
        try:
            rel = str(f.resolve().relative_to(repo))
        except ValueError:
            rel = str(f)
        if cfg.skipped(rel) or rel == CONFIG_NAME or f.resolve() == SELF:
            continue
        try:
            raw = f.read_bytes()
        except OSError:
            continue
        try:
            text = decode(raw)
        except ArchiveUnreadable:
            unreadable.append(rel)
            continue
        if text is None:
            try:
                office = scrub_office(raw, rules, cfg, rel)
            except ArchiveUnreadable:
                unreadable.append(rel)
                continue
            if office is not None:
                changed.append(rel)
                if not dry_run:
                    f.write_bytes(office)
            # A jar manifest, a nested archive, a non-UTF-8 file or text split across
            # Office runs: still flagged by check, but no text rule can rewrite it.
            try:
                left = content_units(office or raw)
            except ArchiveUnreadable:
                unreadable.append(rel)
                continue
            if any(hits(t, rules, cfg, rel) for _, t in left):
                manual.append(rel)
            continue
        new = scrub_text(text, rules, cfg, rel)
        is_gz = raw[:2] == GZIP_MAGIC
        clean_header = not is_gz or (raw[3] & 0x08 == 0 and raw[4:8] == b"\0\0\0\0")
        if new == text and clean_header:
            continue
        changed.append(rel)
        if not dry_run:
            plain = gunzip(raw) if is_gz else raw
            data = new.encode(text_encoding(plain))
            f.write_bytes(gzip_n(data) if is_gz else data)
    verb = "would change" if dry_run else "changed"
    print(f"host_ids scrub: {verb} {len(changed)} file(s)", file=sys.stderr)
    for rel in changed[:50]:
        print(f"  {safe(rel)}", file=sys.stderr)
    for rel in unreadable:
        print(f"  unreadable archive, not scrubbed: {safe(rel)}", file=sys.stderr)
    for rel in manual:
        print(
            f"  needs a manual fix (archive or non-UTF-8 text): {safe(rel)}",
            file=sys.stderr,
        )
    return 1 if (dry_run and changed) or unreadable or manual else 0


def filter_rules(repo_arg: str | None) -> list[Rule]:
    """Rules for `filter`: the repo path becomes `<repo>` whenever a repo is known.

    An explicit --repo must be a git repository. Without one, the repo holding the
    working directory is used, so a log captured inside a project scrubs to `<repo>`
    rather than `~/...`; outside any repo only the home-path rules apply.
    """
    if repo_arg is None and not _run("git", "rev-parse", "--show-toplevel"):
        return all_rules(gather(None))
    return setup(repo_arg)[2]


def cmd_filter(rules: list[Rule]) -> int:
    sys.stdout.write(scrub_text(sys.stdin.read(), rules, Config(), "-"))
    return 0


# Options a --range may carry besides revisions: enough for "<sha> --not --remotes=X",
# nothing that changes what rev-list prints.
REV_OPTIONS = ("--not", "--remotes", "--branches", "--tags", "--all")


def _replacement_for(rule: Rule, value: str) -> str:
    """The text a matched value becomes, computed with the rule's own template."""
    return rule.pattern.sub(rule.replacement, value, count=1)


def cmd_history(
    repo: Path,
    cfg: Config,
    rules: list[Rule],
    emit: str | None,
    revs: str | None = None,
    ref_names: list[str] | None = None,
) -> int:
    if emit and Path(emit).resolve().is_relative_to(repo):
        sys.exit(
            "host_ids: --emit-rules must be outside the repository (it holds the values)"
        )
    rev_args = revs.split() if revs else ["--all"]
    if any(a.startswith("-") and a.split("=")[0] not in REV_OPTIONS for a in rev_args):
        sys.exit(f"host_ids: --range accepts revisions and {', '.join(REV_OPTIONS)}")
    objects = subprocess.run(
        ["git", "-C", str(repo), "rev-list", "--objects", *rev_args, "--"],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()  # fmt: skip
    paths: dict[str, str] = {}
    for line in objects:
        sha, _, path = line.partition(" ")
        if path:
            paths.setdefault(sha, path)
    found: dict[str, set[str]] = {}  # category -> paths
    values: dict[str, str] = {}  # value -> replacement
    batch = subprocess.Popen(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
    )  # fmt: skip
    assert batch.stdin and batch.stdout

    office: set[str] = set()

    def scan(
        text: str,
        rel: str,
        literal_only: bool = False,
        where: str = "",
        only: str = "",
        keep: bool = True,
    ) -> None:
        for r in rules:
            if cfg.allowed(r.category, rel) or cfg.skipped(rel):
                continue
            if literal_only and not r.literal:
                continue
            if only and r.category != only:
                continue
            for m in r.matches(text):
                v = m.group(0)
                if r.category == "home-path" and v in ("~", "<repo>"):
                    continue
                if cfg.value_allowed(r.category, v):
                    continue
                found.setdefault(r.category, set()).add(where or rel)
                if keep:
                    values.setdefault(v, _replacement_for(r, v))

    for sha, rel in paths.items():
        # Every past version of the tool is scanned for this machine's own values: a
        # fixture once copied from a real file is exactly the leak to find.
        own = rel in (CONFIG_NAME, OWN_PATH)
        batch.stdin.write(f"{sha}\n".encode())
        batch.stdin.flush()
        header = batch.stdout.readline().split()
        if len(header) < 3:
            continue
        data = batch.stdout.read(int(header[2]))
        batch.stdout.read(1)
        if header[1] != b"blob":
            continue
        try:
            units = content_units(data)
        except ArchiveUnreadable:
            found.setdefault("archive-unreadable", set()).add(rel)
            continue
        for suffix, part in units:
            if not suffix:
                scan(part, rel, literal_only=own)
                continue
            before = sum(map(len, found.values()))
            scan(part, rel, where=rel + suffix)
            if sum(map(len, found.values())) > before:
                office.add(rel)
    batch.stdin.close()
    batch.wait()
    # File names and ref names can carry an account or a codename too. They cannot be
    # fixed by a text rule (rename the file or ref), so they stay out of --emit-rules.
    scan("\n".join(sorted(set(paths.values()))), "<file paths>", keep=False)
    if ref_names:
        scan("\n".join(ref_names), "<ref names>", keep=False)
    # Annotated tags: the message is text, the tagger is an identity. Every tag object
    # in the range is read, and a tag of a tag is followed to the end of the chain.
    candidates = [ln for ln in objects if " " not in ln.strip()]
    candidates += [a for a in rev_args if not a.startswith("-")]
    types = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "--batch-check"],
        input="\n".join(candidates) + "\n", capture_output=True, text=True, check=True,
    ).stdout.splitlines()  # fmt: skip
    seen: set[str] = set()
    for line in types:
        fields = line.split()
        sha = fields[0] if len(fields) == 3 and fields[1] == "tag" else ""
        while sha and sha not in seen:
            seen.add(sha)
            got = subprocess.run(
                ["git", "-C", str(repo), "cat-file", "tag", sha],
                check=False, capture_output=True, text=True, errors="replace",
            )  # fmt: skip
            if got.returncode != 0:  # an unread tag is a hit, never a pass
                found.setdefault("archive-unreadable", set()).add(f"<tag {sha[:12]}>")
                break
            head, _, message = got.stdout.partition("\n\n")
            scan(message, "<tag messages>")
            tagger = "\n".join(
                re.sub(r"^tagger (.*?) <.*$", r"\1", ln)
                for ln in head.splitlines()
                if ln.startswith("tagger ")
            )
            scan(tagger, "<tagger names>", only="owner-name", keep=False)
            target = re.search(r"^object (\S+)\ntype tag$", head, re.MULTILINE)
            sha = target.group(1) if target else ""
    # A pushed change to the scan's own config can switch the scan off (skip, allow),
    # so it needs the owner's explicit OK: HOST_SCRUB_CONFIG_OK=1 for that one push.
    if revs and os.environ.get("HOST_SCRUB_CONFIG_OK") != "1":
        touched = subprocess.run(
            ["git", "-C", str(repo), "log", "--format=%H", *rev_args, "--", CONFIG_NAME],
            capture_output=True, text=True, check=True,
        ).stdout.strip()  # fmt: skip
        if touched:
            found.setdefault("config-change", set()).add(CONFIG_NAME)
    log = ["git", "-C", str(repo), "log", *rev_args, "--"]
    messages = subprocess.run(
        [*log[:4], "--format=%H%n%B%n%x00", *log[4:]],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    tags = ""
    if not revs:
        tags = _run(
            "git", "-C", str(repo), "for-each-ref", "refs/tags", "--format=%(contents)"
        )
    scan(messages + "\n" + tags, "<commit and tag messages>")
    # A git identity is public by design (the account name in an e-mail address is
    # expected), but the owner's full name in it is not: that needs a --mailmap rewrite,
    # not a text rule, so it is reported and left out of --emit-rules.
    identities = subprocess.run(
        [*log[:4], "--format=%an%n%cn", *log[4:]],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    scan(identities, "<author and committer names>", only="owner-name", keep=False)
    n_commits = _run("git", "-C", str(repo), "rev-list", "--count", *rev_args, "--")
    print(f"host_ids history: {n_commits} commit(s), {len(paths)} path object(s)")
    for cat in sorted(found):
        sample = sorted(found[cat])
        more = f" (+{len(sample) - 5} more)" if len(sample) > 5 else ""
        shown = ", ".join(safe(x) for x in sample[:5])
        print(f"  {cat}: {len(sample)} path(s): {shown}{more}")
    if office:
        print(
            f"  {len(office)} Office file(s) hit: --replace-text cannot see inside a zip;"
            " rewrite-history.sh apply rewrites them with a blob callback"
        )
    if "config-change" in found:
        print(
            f"  {CONFIG_NAME} changed in these commits: it can switch the scan off. "
            "Review it; the owner may then push once with HOST_SCRUB_CONFIG_OK=1"
        )
    if not found:
        print("  clean: nothing identifying in any reachable blob or message")
    if emit:
        lines, dropped = format_rules(values)
        if dropped:
            print(f"  {dropped} multi-line match(es) could not be written as rules")
        fd = os.open(emit, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + ("\n" if lines else ""))
        os.chmod(emit, 0o600)
        print(
            f"  wrote {len(lines)} literal rule(s) to {emit}: review it, then delete it"
        )
    return 1 if found else 0


def format_rules(values: dict[str, str]) -> tuple[list[str], int]:
    """`git filter-repo --replace-text` lines, longest value first.

    The format is one rule per line, so a match that spans a line break (a version on
    the line after the word "kernel") is reduced to its last line when the replacement
    keeps the same leading lines; otherwise it is dropped and counted. Every line is
    prefixed `literal:` so a value can never be read as a regex or glob rule.
    """
    rules: dict[str, str] = {}
    dropped = 0
    for v, r in values.items():
        while "\n" in v and "\n" in r and v.split("\n", 1)[0] == r.split("\n", 1)[0]:
            v, r = v.split("\n", 1)[1], r.split("\n", 1)[1]
        if "\n" in v or "\n" in r or "==>" in v or not v.strip():
            dropped += 1
            continue
        if v != r:
            rules.setdefault(v, r)
    ordered = sorted(rules.items(), key=lambda kv: len(kv[0]), reverse=True)
    return [f"literal:{v}==>{r}" for v, r in ordered], dropped


def cmd_local(repo: Path) -> int:
    g = ["git", "-C", str(repo)]
    print("worktrees:")
    print("  " + (_run(*g, "worktree", "list") or "(none)").replace("\n", "\n  "))
    remote_tips = set(
        _run(*g, "for-each-ref", "--format=%(objectname)", "refs/remotes").split()
    )
    print("local branches not contained in any remote-tracking branch:")
    stray = 0
    for line in _run(
        *g, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads"
    ).splitlines():
        name, sha = line.split()
        contained = sha in remote_tips or bool(
            _run(*g, "for-each-ref", "--contains", sha, "--format=x", "refs/remotes")
        )
        if not contained:
            stray += 1
            print(f"  {name}")
    if not stray:
        print("  (none)")
    stashes = _run(*g, "stash", "list")
    print(f"stashes: {len(stashes.splitlines()) if stashes else 0}")
    reflog = _run(*g, "reflog", "--all", "--format=%H")
    print(f"reflog entries: {len(reflog.splitlines()) if reflog else 0}")
    print("objects:", _run(*g, "count-objects", "-v").replace("\n", ", "))
    return 0


# ----------------------------------------------------------------- self-test
def self_test() -> int:
    fake = Runtime(
        account=["planted-acct"],
        hostname=["planted-host.example", "planted-host"],
        home="/home/planted-acct",
        cpu_model="Intel(R) Core(TM) i9-99999X CPU @ 9.90GHz",
        cpu_class="Intel 4-core/8-thread laptop CPU",
        products=["Planted Laptop 9000"],
        kernel_release="9.9.9-100.fc99.x86_64",
        kernel_version="#1 SMP PREEMPT_DYNAMIC Mon Jan  1 00:00:00 UTC 2099",
        machine_ids=["0123456789abcdef0123456789abcdef"],
        macs=["02:00:5e:10:20:30"],
        boot_uuids=["11111111-2222-3333-4444-555555555555"],
        extra=[("plantedcodename", "internal")],
        owner_names=["Planted Person"],
        owner_repl="PlantedBrand",
    )
    cases = {
        "o.md": "Copyright 2099 PlantedBrand (Planted Person)\nwritten by planted person\n",
        "l.md": "see ~/Dev/planted-proj/README.md, $HOME/Dev/planted-proj, "
        "~/Dev/absent-proj and ~/.config/planted-proj/x\n",
        "x.md": "the PlantedCodename project\n",
        "a.md": "built in /home/planted-acct/Dev/proj by planted-acct\n",
        "b.json": '{"product_name": "Planted Laptop 9000", "model": "i9-99999X"}\n',
        "c.txt": "Linux planted-host 9.9.9-100.fc99.x86_64 #1 SMP PREEMPT_DYNAMIC "
        "Mon Jan  1 00:00:00 UTC 2099\n",
        "d.txt": "id 0123456789abcdef0123456789abcdef mac 02:00:5E:10:20:30 "
        "root=UUID=11111111-2222-3333-4444-555555555555\n",
        "e.txt": "other machine: /home/someone/x, an AMD Ryzen 7 5800X, 6.8.0-45-generic\n",
        "f.md": "an 11th-gen Intel i7-99999X laptop, an Intel Core i5-99999U\n",
        "pins.sh": "SRPM=kernel-8.4.2-200.fc98.src.rpm\nGUEST=8.4.2-200.fc98.x86_64\n",
        "noarch.md": "the host ran kernel 6.9.4-200.fc40 that day\n",
        "noarch2.md": "kernel `6.9.4-200.fc40`, kernel\n<code>6.8.1-100.fc40</code>\n"
        "| 6.7.2-300.fc39 | host |\n",
        "mixed.md": "guest 7.3.1-100.fc45.x86_64, host 6.9.4-200.fc40.x86_64, /home/fedora/app\n",
        "pkgs.md": "pcp 8.1.5-3.fc98 and kernel-devel-8.4.2-200.fc98 are pinned\n",
        "clean.md": "a ~/x path, <repo>/y, /home/user/z, kernel 7.2 PREEMPT_DYNAMIC\n",
    }
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        for name, body in cases.items():
            (repo / name).write_text(body, encoding="utf-8")
        (repo / "g.log.gz").write_bytes(
            gzip.compress(b"/home/planted-acct/log\n", mtime=123)
        )
        fake_home = Path(tmp) / "fake-home"
        (fake_home / "Dev" / "planted-proj").mkdir(parents=True)
        fake.home_dir = str(fake_home)

        def make_zip(marker: bool) -> bytes:
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
                if marker:
                    z.writestr("[Content_Types].xml", "<Types/>")
                z.writestr(
                    "docProps/core.xml", "<dc:creator>Planted Person</dc:creator>"
                )
                z.writestr("ppt/slides/slide1.xml", "<a:t>PLANTEDCODENAME</a:t>")
                z.writestr("media/x.bin", b"\x00\x01planted person")
            return buf.getvalue()

        (repo / "deck.pptx").write_bytes(make_zip(marker=True))
        jar = make_zip(marker=False)
        (repo / "lib.jar").write_bytes(jar)
        (repo / CONFIG_NAME).write_text(
            '[allow]\nkernel-build = ["pins.sh"]\n'
            "[allow_match]\nkernel-build = ['^7[.]3[.]1-100[.]fc45']\n"
            "home-path = ['^/home/fedora$']\n",
            encoding="utf-8",
        )
        subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
        fake.repo_path = str(repo)
        rules = runtime_rules(fake) + generic_rules(fake.cpu_class)
        cfg = load_config(repo)

        def expect(cond: bool, what: str) -> None:
            if not cond:
                failures.append(what)

        for name in ("a.md", "b.json", "c.txt", "d.txt", "e.txt", "o.md", "x.md"):
            expect(bool(hits(cases[name], rules, cfg, name)), f"check flags {name}")
        expect(
            len(hits(cases["l.md"], rules, cfg, "l.md")) == 1,
            "l.md: one line, only existing non-dot home paths flagged",
        )
        deck = office_parts((repo / "deck.pptx").read_bytes()) or []
        expect(
            sum(bool(hits(t, rules, cfg, "deck.pptx")) for _, t in deck) == 2,
            "pptx metadata and slide text flagged",
        )
        expect(office_parts((repo / "lib.jar").read_bytes()) is None, "jar not Office")
        expect(not hits(cases["clean.md"], rules, cfg, "clean.md"), "clean.md passes")
        expect(
            bool(hits(cases["noarch.md"], rules, cfg, "noarch.md")), "archless flagged"
        )
        expect(
            not hits(cases["pkgs.md"], rules, cfg, "pkgs.md"), "package versions pass"
        )
        expect(
            len(hits(cases["noarch2.md"], rules, cfg, "noarch2.md")) == 3,
            "quoted, next-line and table-cell kernels flagged",
        )
        expect(
            [c for _, c in hits(cases["mixed.md"], rules, cfg, "mixed.md")]
            == ["kernel-build"],
            "mixed.md: only the host kernel is flagged",
        )
        expect(
            not hits(cases["pins.sh"], rules, cfg, "pins.sh"),
            "allowed kernel pin passes",
        )
        expect(
            bool(hits(cases["pins.sh"], rules, Config(), "pins.sh")),
            "pin flagged without allow",
        )
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = cmd_scrub(repo, cfg, rules, [], dry_run=False)
        expect(
            rc == 1
            and "needs a manual fix (archive or non-UTF-8 text): lib.jar"
            in err.getvalue(),
            "scrub reports the jar it cannot rewrite",
        )
        for name in cases:
            text = (repo / name).read_text(encoding="utf-8")
            expect(not hits(text, rules, cfg, name), f"{name} clean after scrub")
        out = (repo / "a.md").read_text(encoding="utf-8")
        expect(out == "built in ~/Dev/proj by user\n", f"a.md exact: {out!r}")
        out = (repo / "c.txt").read_text(encoding="utf-8")
        expect(out == "Linux host 9.9 PREEMPT_DYNAMIC\n", f"c.txt exact: {out!r}")
        out = (repo / "b.json").read_text(encoding="utf-8")
        expect(
            '"redacted"' in out and "Intel 4-core/8-thread laptop CPU" in out, "b.json"
        )
        out = (repo / "mixed.md").read_text(encoding="utf-8")
        want = "guest 7.3.1-100.fc45.x86_64, host 6.9, /home/fedora/app\n"
        expect(out == want, f"mixed.md exact: {out!r}")
        out = (repo / "noarch.md").read_text(encoding="utf-8")
        expect(out == "the host ran kernel 6.9 that day\n", f"noarch.md exact: {out!r}")
        out = (repo / "f.md").read_text(encoding="utf-8")
        cls = "Intel 4-core/8-thread laptop CPU"
        expect(out == f"an {cls} laptop, an {cls}\n", f"f.md exact: {out!r}")
        out = (repo / "noarch2.md").read_text(encoding="utf-8")
        want = "kernel `6.9`, kernel\n<code>6.8</code>\n| 6.7 | host |\n"
        expect(out == want, f"noarch2.md exact: {out!r}")
        out = (repo / "pins.sh").read_text(encoding="utf-8")
        expect(out == cases["pins.sh"], "allowed pin untouched by scrub")
        out = (repo / "o.md").read_text(encoding="utf-8")
        want = "Copyright 2099 PlantedBrand\nwritten by PlantedBrand\n"
        expect(out == want, f"o.md exact: {out!r}")
        out = (repo / "l.md").read_text(encoding="utf-8")
        want = (
            "see planted-proj/README.md, planted-proj, "
            "~/Dev/absent-proj and ~/.config/planted-proj/x\n"
        )
        expect(out == want, f"l.md exact: {out!r}")
        out = scrub_text(f"at {fake_home}/Dev/planted-proj/x", rules, cfg, "-")
        expect(out == "at planted-proj/x", f"absolute home local path: {out!r}")
        out = (repo / "x.md").read_text(encoding="utf-8")
        expect(out == "the internal project\n", f"x.md exact: {out!r}")
        with zipfile.ZipFile(repo / "deck.pptx") as z:
            expect(z.testzip() is None, "scrubbed pptx is a valid zip")
            core = z.read("docProps/core.xml").decode()
            slide = z.read("ppt/slides/slide1.xml").decode()
            media = z.read("media/x.bin")
        expect(
            core == "<dc:creator>PlantedBrand</dc:creator>"
            and slide == "<a:t>internal</a:t>",
            f"pptx parts scrubbed: {core!r} {slide!r}",
        )
        expect(media == b"\x00\x01planted person", "pptx binary part untouched")
        expect((repo / "lib.jar").read_bytes() == jar, "jar untouched by scrub")
        # history: the whole history, a pushed range, and commit identities.
        hrepo = Path(tmp) / "hist"
        g = ["git", "-C", str(hrepo), "-c", "user.email=p@example.invalid"]
        g += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        subprocess.run(["git", "init", "-q", str(hrepo)], check=True)
        (hrepo / "o.md").write_text(cases["o.md"], encoding="utf-8")
        subprocess.run([*g, "add", "o.md"], check=True)
        subprocess.run(
            [*g, "-c", "user.name=Planted Person", "commit", "-qm", "one"], check=True
        )
        hcfg = Config()
        for revs, want_rc, what in (
            (None, 1, "history flags all refs"),
            ("HEAD --not HEAD", 0, "history range with no new commits is clean"),
        ):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cmd_history(hrepo, hcfg, rules, None, revs)
            expect(rc == want_rc, f"{what}: rc={rc}")
            if revs is None:
                expect(
                    "<author and committer names>" in buf.getvalue(),
                    "owner name in a commit identity flagged",
                )

        def hist(revs: str, refs: list[str] | None = None) -> tuple[int, str]:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cmd_history(hrepo, hcfg, rules, None, revs, refs)
            return rc, buf.getvalue()

        name = "Planted Person"
        g2 = [*g, "-c", f"user.name={name.split()[0]}"]
        subprocess.run(
            [*g2, "tag", "-a", "v1", "-m", "the PlantedCodename release"], check=True
        )
        tag = _run("git", "-C", str(hrepo), "rev-parse", "v1")
        rc, out = hist(f"{tag} --not HEAD")
        expect(rc == 1 and "<tag messages>" in out, "pushed tag message flagged")
        subprocess.run([*g2, "tag", "-d", "v1"], check=True, capture_output=True)
        subprocess.run(
            [*g2, "tag", "-a", "v0", "-m", "inner PlantedCodename"], check=True
        )
        subprocess.run([*g2, "tag", "-a", "v0o", "-m", "outer", "v0"], check=True)
        outer = _run("git", "-C", str(hrepo), "rev-parse", "v0o")
        rc, out = hist(f"{outer} --not HEAD")
        expect(rc == 1 and "<tag messages>" in out, "nested tag message flagged")
        subprocess.run([*g2, "tag", "-d", "v0", "v0o"], check=True, capture_output=True)
        # Only the tool's own path is exempt from the generic rules, not its file name.
        for where, want_rc, what in (
            ("skills/lgtm-host-scrub/scripts", 0, "the tool's own path is exempt"),
            ("x", 1, "a file merely named host_ids.py is not exempt"),
            (".", 1, "a root-level host_ids.py is not exempt"),
            ("vendor/lgtm-host-scrub/scripts", 1, "a vendored copy is not exempt"),
        ):
            (hrepo / where).mkdir(parents=True, exist_ok=True)
            (hrepo / where / SELF.name).write_text(
                "home: /home/someone-else/x\n", encoding="utf-8"
            )
            subprocess.run([*g2, "add", "-A"], check=True)
            subprocess.run([*g2, "commit", "-qm", "own"], check=True)
            rc, out = hist("HEAD --not HEAD~1")
            expect(rc == want_rc, f"{what}: rc={rc}")
            gone = SELF.name if where == "." else where.split("/")[0]
            subprocess.run([*g2, "rm", "-rq", gone], check=True)
            subprocess.run([*g2, "commit", "-qm", "unown"], check=True)
        rc, out = hist("HEAD --not HEAD", ["refs/heads/plantedcodename-x"])
        expect(rc == 1 and "<ref names>" in out, "pushed ref name flagged")
        rc, _ = hist("HEAD --not HEAD", ["refs/heads/feature/clean"])
        expect(rc == 0, "clean ref name passes")
        (hrepo / "planted-acct-notes.md").write_text("ok\n", encoding="utf-8")
        (hrepo / CONFIG_NAME).write_text('skip = ["*"]\n', encoding="utf-8")
        subprocess.run([*g2, "add", "-A"], check=True)
        subprocess.run([*g2, "commit", "-qm", "two"], check=True)
        rc, out = hist("HEAD --not HEAD~1")
        expect("<file paths>" in out, "account name in a file path flagged")
        expect("config-change" in out, "pushed .host-scrub.toml change flagged")
        os.environ["HOST_SCRUB_CONFIG_OK"] = "1"
        try:
            rc, out = hist("HEAD --not HEAD~1")
        finally:
            os.environ.pop("HOST_SCRUB_CONFIG_OK", None)
        expect("config-change" not in out, "HOST_SCRUB_CONFIG_OK accepts the change")

        # local-path edge cases
        expect(
            bool(hits("see ~/Dev/planted-proj.\n", rules, cfg, "-")),
            "sentence-final local path flagged",
        )
        root = Runtime(home_dir="/")
        expect(
            not [r for r in runtime_rules(root) if r.category == "local-path"],
            "a root home gets no local-path rule",
        )
        # Office edge cases
        split = "<a:p><a:t>Planted</a:t><a:t> Person</a:t></a:p>"
        info = zipfile.ZipInfo("ppt/slides/slide2.xml")
        units = office_units([(info, split)])
        expect(
            any(w.endswith("#text") and hits(t, rules, cfg, "-") for w, t in units),
            "name split across runs flagged in the tag-stripped text",
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("docProps/app.xml", "<x>Planted Person</x>".encode("utf-16"))
        parts = office_parts(buf.getvalue()) or []
        expect(any(hits(t, rules, cfg, "-") for _, t in parts), "UTF-16 part decoded")
        good = make_zip(marker=True)
        at = good.find(b"PK\x03\x04", 4)  # second local header: corrupt member data
        bad = good[: at - 8] + b"\xff" * 8 + good[at:]
        try:
            office_parts(bad)
            expect(False, "corrupt Office zip raises ArchiveUnreadable")
        except ArchiveUnreadable:
            pass
        # content extraction: UTF-16 text, plain zips, gzip that fails closed
        u16 = content_units("by Planted Person\n".encode("utf-16"))
        expect(any(hits(t, rules, cfg, "-") for _, t in u16), "UTF-16 text decoded")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("META-INF/MANIFEST.MF", "Built-By: planted-acct\n")
            z.writestr("a/B.class", b"\xca\xfe\xba\xbe\x00\x00planted-acct")
        units = content_units(buf.getvalue())
        expect(
            [w for w, t in units if hits(t, rules, cfg, "-")]
            == ["!META-INF/MANIFEST.MF"],
            f"text member of a plain zip flagged, class file skipped: {units!r}",
        )
        gz_ok = gzip.compress(b"/home/planted-acct/x\n")
        for blob, what in (
            (b"\x1f\x8b\x08\x00" + b"\x00" * 6 + b"\xff" * 24, "corrupt gzip"),
            (gz_ok[: len(gz_ok) // 2], "truncated gzip"),
            (gz_ok + b"/home/planted-acct/x\n", "gzip with trailing data"),
        ):
            try:
                content_units(blob)
                expect(False, f"{what} raises ArchiveUnreadable")
            except ArchiveUnreadable:
                pass
        saved_max = GZIP_MAX
        globals()["GZIP_MAX"] = 8
        try:
            gunzip(gz_ok)
            expect(False, "gzip over the size limit raises ArchiveUnreadable")
        except ArchiveUnreadable as e:
            expect("size limit" in str(e), f"gzip size limit reported: {e}")
        finally:
            globals()["GZIP_MAX"] = saved_max
        two = gzip.compress(b"ok\n") + gzip.compress(b"/home/planted-acct/x\n")
        expect(
            any(hits(t, rules, cfg, "-") for _, t in content_units(two)),
            "second gzip member scanned",
        )
        one = gzip.compress(b"x")
        try:
            gunzip(one * (GZIP_MEMBERS_MAX + 1))
            expect(False, "gzip member cap raises ArchiveUnreadable")
        except ArchiveUnreadable as e:
            expect("members" in str(e), f"gzip member cap reported: {e}")
        t0 = time.monotonic()
        gunzip(one * GZIP_MEMBERS_MAX)
        expect(time.monotonic() - t0 < 5, "many-member gzip unpacks in linear time")

        # nested archives are opened; too deep is reported, never skipped
        def zipped(name: str, data: bytes) -> bytes:
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                z.writestr(name, data)
            return out.getvalue()

        leak = b"Built-By: planted-acct\n"
        for blob, want, what in (
            (gzip.compress(zipped("M.MF", leak)), "!M.MF", "zip inside a gzip"),
            (
                zipped("in.jar", zipped("M.MF", leak)),
                "!in.jar!M.MF",
                "zip inside a zip",
            ),
            (zipped("x.gz", gzip.compress(leak)), "!x.gz", "gzip inside a zip"),
            (zipped("L.txt", b"caf\xe9 planted-acct\n"), "!L.txt", "Latin-1 member"),
            (zipped("N.txt", b"\0" + leak), "!N.txt", "member starting with NUL"),
            ("by planted-acct\n".encode("utf-16") + b"\0", "", "damaged UTF-16 text"),
        ):
            got = [w for w, t in content_units(blob) if hits(t, rules, cfg, "-")]
            expect(got == [want], f"{what} scanned: {got!r}")
        # nested archives are charged for their contents only, not twice
        saved_unpack = UNPACK_MAX
        globals()["UNPACK_MAX"] = 3000
        try:
            content_units(zipped("in.jar", zipped("big.bin", os.urandom(2000))))
        except ArchiveUnreadable as e:
            expect(False, f"nested archive charged once: {e}")
        try:
            content_units(zipped("in.jar", zipped("big.bin", os.urandom(4000))))
            expect(False, "nested contents over the unpack budget raise")
        except ArchiveUnreadable:
            pass
        finally:
            globals()["UNPACK_MAX"] = saved_unpack
        deep = leak
        for _ in range(ARCHIVE_DEPTH_MAX + 1):
            deep = zipped("d", deep)
        try:
            content_units(deep)
            expect(False, "archives nested too deep raise ArchiveUnreadable")
        except ArchiveUnreadable:
            pass
        # scrub keeps a UTF-16 part UTF-16
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("docProps/app.xml", "<x>Planted Person</x>".encode("utf-16"))
        new = scrub_office(buf.getvalue(), rules, cfg, "-")
        with zipfile.ZipFile(io.BytesIO(new or b"")) as z:
            app = z.read("docProps/app.xml")
        expect(
            app[:2] in UTF16_BOMS
            and "PlantedBrand" in app.decode("utf-16")
            and "Planted Person" not in app.decode("utf-16"),
            f"UTF-16 part scrubbed and kept UTF-16: {app[:12]!r}",
        )
        expect(
            safe("a\x1b[31mb\nc") == "a?[31mb?c", "control characters made printable"
        )
        gz = (repo / "g.log.gz").read_bytes()
        expect(
            gz[4:8] == b"\0\0\0\0" and gzip.decompress(gz) == b"~/log\n",
            "gz rewritten -n",
        )
        expect(
            cmd_scrub(repo, cfg, rules, [], dry_run=True) == 1,
            "scrub still lists the jar",
        )
        (repo / "lib.jar").unlink()
        expect(
            cmd_scrub(repo, cfg, rules, [], dry_run=True) == 0, "scrub is idempotent"
        )
        bad_jar = repo / "bad.jar"
        bad_jar.write_bytes(zipped("r.gz", gzip.compress(b"x" * 100)[:20]))
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = cmd_scrub(repo, cfg, rules, [str(bad_jar)], dry_run=True)
        expect(
            rc == 1 and "unreadable" in err.getvalue(),
            "scrub reports a nested unreadable archive",
        )
        bad_jar.unlink()
        u16 = repo / "u16.txt"
        u16.write_bytes("built by planted-acct\n".encode("utf-16"))
        with contextlib.redirect_stderr(io.StringIO()):
            cmd_scrub(repo, cfg, rules, [str(u16)], dry_run=False)
        got = u16.read_bytes()
        expect(
            got[:2] in UTF16_BOMS and "planted-acct" not in got.decode("utf-16"),
            f"UTF-16 text file scrubbed and kept UTF-16: {got[:12]!r}",
        )
        planted_repo = "/home/planted-acct/Dev/proj"
        saved_repo, fake.repo_path = fake.repo_path, planted_repo
        log = f"rootdir: {planted_repo}\n{planted_repo}/.venv/bin/python /home/planted-acct/x\n"
        out = scrub_text(log, runtime_rules(fake), Config(), "-")
        want = "rootdir: <repo>\n<repo>/.venv/bin/python ~/x\n"
        expect(out == want, f"filter repo path -> <repo>: {out!r}")
        fake.repo_path = saved_repo
        cwd = os.getcwd()
        try:
            os.chdir(repo)
            expect(
                Path(gather(repo_root(Path("."))).repo_path or "") == repo.resolve(),
                "filter finds the repo holding the working directory",
            )
        finally:
            os.chdir(cwd)
    lines, dropped = format_rules(
        {
            "kernel\n`8.4.2-200.fc98": "kernel\n`8.4",
            "8.4.2-200.fc98.x86_64": "8.4",
            "a\nb": "c\nd",
        }
    )
    expect(
        lines
        == ["literal:8.4.2-200.fc98.x86_64==>8.4", "literal:`8.4.2-200.fc98==>`8.4"]
        and dropped == 1,
        f"format_rules: {lines!r} dropped={dropped}",
    )
    saved = {k: os.environ.get(k) for k in ("CI", "GITHUB_ACTIONS")}
    os.environ["CI"] = "true"
    expect(all(not r.literal for r in all_rules(fake)), "CI runner: generic rules only")
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    expect(
        not GENERIC_VM_PRODUCT.search("Planted Laptop 9000"),
        "laptop is not a VM product",
    )
    expect(
        bool(GENERIC_VM_PRODUCT.search("Virtual Machine")), "Virtual Machine is generic"
    )
    # The tool must never carry this machine's own values, not even in a test fixture.
    own = SELF.read_text(encoding="utf-8")
    for r in runtime_rules(gather(None)):
        if any(r.matches(own)):
            failures.append(f"host_ids.py itself holds this machine's {r.category}")
    for f in failures:
        print(f"FAIL {f}")
    print(
        f"host_ids self-test: {'FAILED' if failures else 'passed'} ({len(failures)} failure(s))"
    )
    return 1 if failures else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="tracked files; exit 1 on a hit")
    p.add_argument("--repo")
    p = sub.add_parser("scrub", help="rewrite files in place")
    p.add_argument("--repo")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("paths", nargs="*")
    p = sub.add_parser("filter", help="scrub stdin to stdout")
    p.add_argument("--repo")
    p = sub.add_parser("history", help="scan all reachable blobs and messages")
    p.add_argument("--repo")
    p.add_argument("--emit-rules", metavar="FILE")
    p.add_argument(
        "--range",
        metavar="REVS",
        help='revisions to scan instead of all refs, e.g. "<sha> --not --remotes=origin"',
    )
    p.add_argument(
        "--ref-name",
        action="append",
        default=[],
        metavar="REF",
        help="a ref name being pushed, scanned like text (repeatable)",
    )
    p = sub.add_parser("local", help="inventory of local copies of old history")
    p.add_argument("--repo")
    sub.add_parser("self-test", help="planted cases in a throwaway repo")
    args = ap.parse_args()
    if args.cmd == "self-test":
        return self_test()
    if args.cmd == "filter":
        return cmd_filter(filter_rules(args.repo))
    repo, cfg, rules = setup(getattr(args, "repo", None))
    if args.cmd == "check":
        return cmd_check(repo, cfg, rules)
    if args.cmd == "scrub":
        return cmd_scrub(repo, cfg, rules, args.paths, args.dry_run)
    if args.cmd == "history":
        return cmd_history(repo, cfg, rules, args.emit_rules, args.range, args.ref_name)
    return cmd_local(repo)


if __name__ == "__main__":
    sys.exit(main())

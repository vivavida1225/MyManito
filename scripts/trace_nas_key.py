"""One scoped NAS sshd logging window, run through sudo from the administrator's SSH session."""

import contextlib
import fcntl
import ipaddress
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time


CONFIG = Path("/etc/ssh/sshd_config")
WINDOW = 18


class TraceError(Exception):
    pass


def require(condition, message):
    if not condition:
        raise TraceError(message)


def emit(fd, message):
    try:
        os.write(fd, (message + "\n").encode("ascii"))
        return True
    except BrokenPipeError:
        return False


def trusted(path):
    for entry in (path, *path.parents):
        info = entry.stat()
        require(info.st_uid == 0 and not info.st_mode & 0o022, "untrusted file or parent directory")


def sockets(port):
    found = {}
    for name in ("tcp", "tcp6"):
        table = Path("/proc/net") / name
        if table.is_file():
            for line in table.read_text(encoding="ascii").splitlines()[1:]:
                row = line.split()
                if row[3] == "0A" and int(row[1].split(":")[1], 16) == port:
                    found["socket:[{}]".format(row[9])] = (name, row[1])
    return found


def held(proc, port):
    wanted = sockets(port)
    result = {}
    for fd in (proc / "fd").iterdir():
        try:
            link = os.readlink(fd)
        except FileNotFoundError:
            continue
        if link in wanted:
            result[link] = wanted[link]
    return result


def start_ticks(proc):
    return int((proc / "stat").read_bytes().rsplit(b") ", 1)[1].split()[19])


def listener_title(proc):
    title_pattern = (r"(?:sshd: )?(?:/usr/(?:s?bin)/)?sshd"
                     r"(?: (?:-D|-4|-6|-p ?1517|-f ?/etc/ssh/sshd_config))*"
                     r"(?: \[listener\] \d+ of \d+-\d+ startups)?")
    title = (proc / "cmdline").read_bytes().rstrip(b"\0").replace(b"\0", b" ").decode("ascii")
    require(re.fullmatch(title_pattern, title), "listener arguments do not confirm the default configuration")
    require(not title.startswith("sshd:") or " [listener] " in title, "listener process title is incomplete")
    return title


def listener(port):
    pid = os.getppid()
    while pid > 1:
        proc = Path("/proc") / str(pid)
        status = dict(line.split(":", 1) for line in (proc / "status").read_text(
            encoding="ascii", errors="replace").splitlines() if ":" in line)
        if status["Name"].strip() == "sshd" and status["Uid"].split()[1] == "0" and held(proc, port):
            exe = Path(os.readlink(proc / "exe"))
            require(str(exe) in ("/usr/bin/sshd", "/usr/sbin/sshd"), "unexpected listener executable")
            trusted(exe)
            listener_title(proc)
            return proc, exe, start_ticks(proc)
        pid = int(status["PPid"])
    raise TraceError("the administrator session has no identifiable port 1517 listener")


def command(args):
    return subprocess.run(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, timeout=5)


def settings(exe, file, user, peer, local):
    context = "user={},addr={},host={},laddr={},lport=1517".format(user, peer, peer, local)
    check = command([exe, "-T", "-f", file, "-C", context])
    require(check.returncode == 0, "sshd could not evaluate a connection context")
    return check.stdout.splitlines()


def validate(exe, file):
    require(command([exe, "-t", "-f", file]).returncode == 0, "sshd rejected the configuration")


class Reload:
    """Follow a re-exec or re-fork through the original listener's validated PidFile."""

    def __init__(self, proc, exe, ticks, effective):
        self.proc, self.exe, self.ticks = proc, exe, ticks
        self.addresses = set(held(proc, 1517).values())
        self.pidfile = None
        value = next((line[8:] for line in effective if line.startswith(b"pidfile ")), b"none")
        if value != b"none":
            path = Path(os.fsdecode(value))
            if path.is_absolute() and path.is_file():
                require(not path.is_symlink(), "unexpected listener PidFile link")
                trusted(path.resolve())
                require(path.read_text(encoding="ascii").strip() == proc.name, "PidFile differs from this SSH listener")
                self.pidfile = path
        require(self.addresses and (self.pidfile or "-D" in listener_title(proc).split()),
                "cannot verify restart identity for this listener")

    def current(self, previous=()):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                proc = self.proc
                if self.pidfile:
                    require(not self.pidfile.is_symlink(), "listener PidFile changed to a link")
                    trusted(self.pidfile.resolve())
                    pid = self.pidfile.read_text(encoding="ascii").strip()
                    require(pid.isdigit(), "invalid listener PidFile")
                    proc = Path("/proc") / pid
                status = (proc / "status").read_bytes()
                current = held(proc, 1517)
                fresh = not previous or bool(current.keys() - set(previous))
                if (fresh and set(current.values()) == self.addresses and
                        re.search(rb"^Uid:\s+0\s+0\s", status, re.M) and
                        Path(os.readlink(proc / "exe")) == self.exe and
                        (self.pidfile or start_ticks(proc) == self.ticks)):
                    listener_title(proc)
                    return proc, current
            except (FileNotFoundError, ProcessLookupError):
                pass
            time.sleep(0.1)
        raise TraceError("listener did not confirm the original SSH port and bind addresses")

    def __call__(self):
        proc, previous = self.current()
        os.kill(int(proc.name), signal.SIGHUP)
        self.current(previous)


def copy_config(source, target, data):
    info = source.stat()
    with target.open("xb") as out:
        out.write(data)
        out.flush()
        os.fchown(out.fileno(), info.st_uid, info.st_gid)
        os.fsync(out.fileno())
    shutil.copystat(source, target)
    # copystat may silently skip extended attributes on an unsupported filesystem.
    for name in os.listxattr(source):
        require(os.getxattr(source, name) == os.getxattr(target, name), "could not preserve config attributes")


def log_reasons(text, peer, fingerprint):
    events = {}
    pattern = re.compile(r"\bsshd(?:-session|-auth)?\[(\d+)\]:\s*(.*)")
    identity = re.compile(r"\b(?:Failed|Partial|Accepted) publickey for taek00 from "
                          + re.escape(str(peer)) + r" port (\d+)\b", re.I)
    for line in text.splitlines():
        match = pattern.search(line)
        if match:
            events.setdefault(match[1], []).append(match[2])
    candidates = []
    for pid, lines in events.items():
        attempts = [line for line in lines if identity.search(line)]
        if not attempts:
            joined = "\n".join(lines)
            if (not fingerprint or fingerprint not in joined or not re.search(r"\btaek00\b", joined)
                    or not re.search(r"\bfrom " + re.escape(str(peer)) + r" port \d+\b", joined)):
                continue
            candidates.append((pid, lines, True))
            continue
        fingerprints = set(re.findall(r"SHA256:[A-Za-z0-9+/]+", "\n".join(attempts)))
        if fingerprint and fingerprints and fingerprints != {fingerprint}:
            continue
        candidates.append((pid, lines, bool(fingerprint and fingerprint in fingerprints)))
    if len(candidates) != 1:
        visible = any(re.search(r"\bdebug[123]:", line, re.I) for lines in events.values() for line in lines)
        return ["no uniquely attributable public-key attempt in the available logging window",
                "debug records in sampled sshd logs: " + ("visible, attribution unavailable" if visible else "none")]
    pid, lines, fingerprint_matches = candidates[0]
    report = ["attempt pid={} matched {}".format(pid, "account, client and key fingerprint"
              if fingerprint_matches else "account and client; fingerprint unconfirmed")]
    levels = sorted(set(re.findall(r"\bdebug([123]):", "\n".join(lines).lower())))
    report.append("debug levels received for this PID: " + (", ".join(levels) or "none"))
    categories = (
        ("bad acl permission", "DSM rejected the access control list of the account's file or directory"),
        ("bad ownership or modes", "sshd rejected ownership or permissions"),
        ("could not open user", "sshd could not open the user's key file"),
        ("permission denied", "permission denied while processing authentication"),
        ("no such file or directory", "a referenced authentication file was missing"),
        ("not a regular file", "key-file path is not a regular file"),
        ("bad key options", "invalid authorized_keys options"),
        ("unknown key option", "unsupported authorized_keys option"),
        ("account is locked", "the account is locked"),
        ("not listed in allowusers", "account blocked by AllowUsers"),
        ("listed in denyusers", "account blocked by DenyUsers"),
        ("not allowed because", "sshd account access check denied this user"),
        ("not from a permitted host", "authorized_keys source-address restriction refused this client"),
        ("not permitted to use this key", "a key restriction rejected this connection"),
        ("key is revoked", "key revocation matched"),
        ("not in pubkeyaccepted", "key or signature algorithm excluded"),
        ("signature algorithm", "sshd evaluated the signature algorithm"),
        ("incorrect signature", "signature verification failed"),
        ("trying public key file", "sshd attempted a configured key file"),
        ("matching key found", "sshd found a matching key entry"),
        ("accepted key ", "sshd accepted a matching key entry"),
        ("key is not allowed", "sshd reported that the offered key is not allowed"),
        ("key is allowed", "sshd reported that the offered key is allowed"),
        ("partial publickey", "public-key authentication was only partially sufficient"),
        ("failed publickey", "public-key authentication failed"),
        ("accepted publickey", "public-key authentication succeeded"),
    )
    for line in lines:
        path = re.search(r"trying public key file (.+?)(?: \[preauth\])?$", line, re.I)
        if path:
            # Only name known basenames; custom paths and file contents stay on the NAS.
            name = Path(path[1]).name
            label = name if name in ("authorized_keys", "authorized_keys2") else "another configured filename"
            evidence = "key-file probe: " + label
            if evidence not in report:
                report.append(evidence)
    joined = "\n".join(lines).lower()
    return report + [label for needle, label in categories if needle in joined]


def collect_logs(streams, since):
    chunks = []
    for stream in streams:
        size = os.fstat(stream.fileno()).st_size
        stream.seek(max(min(size, stream.tell()), size - 524288))
        chunks.append(stream.read(524288))
    if shutil.which("journalctl"):
        result = command(["journalctl", "--no-pager", "--since", "@" + str(since), "-n", "1200",
                          "-o", "short", "_COMM=sshd", "_COMM=sshd-session", "_COMM=sshd-auth"])
        if result.returncode == 0:
            chunks.append(result.stdout)
    return b"\n".join(chunks).decode("utf-8", errors="replace")


def session():
    require(os.geteuid() == 0 and os.environ.get("SUDO_USER") == "taek00", "requires sudo from taek00")
    fields = sys.argv[1].split()
    require(len(fields) == 4 and fields[3] == "1517" and fields[1].isdigit(), "unexpected SSH connection")
    peer, local = ipaddress.ip_address(fields[0]), ipaddress.ip_address(fields[2])
    require("%" not in str(peer) and "%" not in str(local), "scoped addresses are unsupported")
    fingerprint = sys.argv[2] if len(sys.argv) == 3 else None
    require(len(sys.argv) in (2, 3) and (not fingerprint or re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", fingerprint)),
            "invalid trace arguments")
    return peer, local, fingerprint


def run_window(fd, peer, local, fingerprint, proc, exe, ticks, stopping):
    # The lock is on the directory, so atomic config exchanges do not release it.
    with contextlib.ExitStack() as cleanup:
        file = CONFIG.resolve(strict=True)
        require(file in (CONFIG, Path("/etc.defaults/ssh/sshd_config")) and file.is_file(),
                "unexpected default config path")
        trusted(CONFIG.parent)
        trusted(file)
        lock = os.open(file.parent, os.O_RDONLY | os.O_DIRECTORY)
        cleanup.callback(os.close, lock)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise TraceError("another trace already owns the SSH config directory")
        boot = next(int(line.split()[1]) for line in Path("/proc/stat").read_text(encoding="ascii").splitlines()
                    if line.startswith("btime "))
        started = boot + ticks / os.sysconf("SC_CLK_TCK")
        require(file.stat().st_mtime <= started + 1, "default config changed after the listener started")
        default = command([exe, "-ddd", "-t"])
        require(default.returncode == 0 and re.search(
            rb"load_server_config: filename /etc/ssh/sshd_config(?:\s|$)", default.stderr),
            "listener binary did not confirm the default config path")
        for included in re.findall(rb"(?im)^debug[123]: .*? line \d+: including (/[^\r\n]+)", default.stderr):
            require(Path(os.fsdecode(included)).stat().st_mtime <= started + 1,
                    "an included SSH config changed after the listener started")
        original = file.read_bytes()
        tempdir = Path(tempfile.mkdtemp(prefix=".mymanito-trace-", dir=file.parent))
        active = False
        conflict = tempdir / "concurrent-config"
        try:
            block = ("\n# MyManito temporary trace {}\nMatch User taek00 Address {}\n    LogLevel DEBUG3\n"
                     .format(tempdir.name, peer)).encode("ascii")
            candidate, backup = tempdir / "candidate", tempdir / "original"
            os.link(file, backup)
            copy_config(file, candidate, original + block)
            validate(exe, candidate)
            target_before = settings(exe, file, "taek00", peer, local)
            reloader = Reload(proc, exe, ticks, target_before)
            other = ipaddress.ip_address(int(peer) ^ 1) if peer.version == 4 else ipaddress.IPv6Address(int(peer) ^ 1)
            for user, addr in (("taek00", peer), ("root", peer), ("taek00", other)):
                before = target_before if (user, addr) == ("taek00", peer) else settings(exe, file, user, addr, local)
                after = settings(exe, candidate, user, addr, local)
                if user == "taek00" and addr == peer:
                    require(b"loglevel DEBUG3" not in before and after == [
                        b"loglevel DEBUG3" if line.startswith(b"loglevel ") else line for line in before]
                        and b"loglevel DEBUG3" in after, "target DEBUG3 scope could not be verified")
                else:
                    require(before == after, "logging change reached a control account or address")
            streams = []
            for path in (Path("/var/log/auth.log"), Path("/var/log/messages"), Path("/var/log/secure")):
                if path.is_file():
                    stream = cleanup.enter_context(path.open("rb"))
                    stream.seek(0, os.SEEK_END)
                    streams.append(stream)
            require(streams or shutil.which("journalctl"), "no supported authentication log source")
            since = int(time.time())
            require(reloader.current()[0] == proc and file.samefile(backup) and file.read_bytes() == original,
                    "listener or default configuration changed during preflight")
            require(not stopping, "trace cancelled before activation")
            try:
                os.replace(candidate, file)
                active = True
                reloader()
                if not stopping and emit(fd, "MYMANITO_TRACE_READY"):
                    with selectors.DefaultSelector() as selector:
                        selector.register(fd, selectors.EVENT_READ)
                        deadline = time.monotonic() + WINDOW
                        while not stopping and time.monotonic() < deadline:
                            if selector.select(min(0.25, max(0, deadline - time.monotonic()))):
                                break
            finally:
                if active:
                    # Preserve an operator's concurrent edits, stripping only our exact stanza.
                    current = file.read_bytes()
                    if current == original + block:
                        os.link(backup, tempdir / "restore")
                        os.replace(tempdir / "restore", file)
                    else:
                        try:
                            if current.count(block) == 1:
                                merged = tempdir / "merged"
                                copy_config(file, merged, current.replace(block, b"", 1))
                                validate(exe, merged)
                                require(file.read_bytes() == current, "concurrent config edit during restoration")
                                os.replace(merged, file)
                            else:
                                require(tempdir.name.encode("ascii") not in current, "temporary stanza was edited")
                                validate(exe, file)
                                require(b"loglevel DEBUG3" not in settings(exe, file, "taek00", peer, local),
                                        "a concurrent edit left the trace level active")
                        except (OSError, subprocess.TimeoutExpired, TraceError):
                            # An edited marker or invalid merge cannot safely be removed in place.
                            # Retain the conflicting inode for the administrator and restore the known baseline.
                            os.link(file, conflict)
                            os.link(backup, tempdir / "restore")
                            os.replace(tempdir / "restore", file)
                            emit(fd, "MYMANITO_TRACE conflicting administrator edit preserved at " + str(conflict))
                    validate(exe, file)
                    reloader()
                    require(block not in file.read_bytes(), "temporary stanza is still present")
                    restored = settings(exe, file, "taek00", peer, local)
                    require(b"loglevel DEBUG3" not in restored and
                            (not file.samefile(backup) or restored == target_before),
                            "restored settings differ from the validated baseline")
                    emit(fd, "MYMANITO_TRACE RESTORED")
                    active = False
            for reason in log_reasons(collect_logs(streams, since), peer, fingerprint):
                emit(fd, "MYMANITO_TRACE " + reason)
        finally:
            if not active and not conflict.exists():
                shutil.rmtree(tempdir)
            elif active:
                emit(fd, "MYMANITO_TRACE restoration unconfirmed; inspect " + str(tempdir))


def main():
    peer, local, fingerprint = session()
    proc, exe, ticks = listener(1517)
    read_fd, write_fd = os.pipe()
    child = os.fork()
    if child == 0:
        # This independent process owns both the exchange and its rollback. Losing
        # the administrator's terminal closes the pipe but cannot strand DEBUG3.
        os.close(read_fd)
        os.setsid()
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        stopping = []
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stopping.append(True))
        with open(os.devnull, "r+b") as null:
            for stream in (0, 1, 2):
                os.dup2(null.fileno(), stream)
        rc = 0
        try:
            run_window(write_fd, peer, local, fingerprint, proc, exe, ticks, stopping)
        except Exception as exc:
            emit(write_fd, "MYMANITO_TRACE aborted: " + (str(exc) if isinstance(exc, TraceError) else type(exc).__name__))
            rc = 1
        os._exit(rc)
    os.close(write_fd)
    with os.fdopen(read_fd, encoding="ascii") as messages:
        for line in messages:
            print(line, end="", flush=True)
    status = os.waitpid(child, 0)[1]
    return 0 if status == 0 else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("MYMANITO_TRACE aborted: " + (str(exc) if isinstance(exc, TraceError) else type(exc).__name__), flush=True)
        sys.exit(1)

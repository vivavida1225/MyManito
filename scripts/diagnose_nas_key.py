"""Read-only NAS-side inspection for deploy-nas.cmd --diagnose-key."""

import os
from pathlib import Path
import pwd
import re
import shlex
import shutil
import stat
import subprocess
import sys


def report_listener(port):
    """Identify the listener in this login's ancestry, not another sshd on the NAS."""
    sockets = set()
    for table in (Path("/proc/net/tcp"), Path("/proc/net/tcp6")):
        if table.exists():
            for row in table.read_text(encoding="ascii").splitlines()[1:]:
                fields = row.split()
                if fields[3] == "0A" and int(fields[1].split(":")[1], 16) == int(port):
                    sockets.add("socket:[{}]".format(fields[9]))
    pid = os.getppid()
    while pid > 1:
        proc = Path("/proc") / str(pid)
        status = dict(line.split(":", 1) for line in (proc / "status").read_text(encoding="utf-8", errors="replace").splitlines() if ":" in line)
        if status["Name"].strip() == "sshd" and status["Uid"].split()[1] == "0":
            for fd in (proc / "fd").iterdir():
                try:
                    match = os.readlink(fd) in sockets
                except FileNotFoundError:
                    continue
                if match:
                    print("listener: port={} pid={} executable={}".format(port, pid, os.readlink(proc / "exe")))
                    argv = (proc / "cmdline").read_bytes().rstrip(b"\0").decode(errors="replace").split("\0")
                    # OpenSSH can replace argv with a single process title. Only report
                    # hints from it; never execute options reconstructed from that text.
                    title = " ".join(argv).partition(" [listener]")[0]
                    config = re.search(r"(?:^|\s)-f\s*(/\S+)(?=\s+-[a-zA-Z]|\s*$)", title)
                    print("listener -f hint:", config[1] if config else "no unambiguous path visible")
                    for option in re.finditer(r"(?:^|\s)-o\s*([A-Za-z]+)[=\s]+(.*?)(?=\s+-[a-zA-Z]|$)", title):
                        name, value = option.groups()
                        show_value = name.lower() in ("pubkeyauthentication", "authorizedkeysfile", "authenticationmethods",
                                                      "pubkeyacceptedalgorithms", "pubkeyacceptedkeytypes", "revokedkeys", "loglevel")
                        print("listener -o hint:", name, value if show_value else "(value omitted)")
                    if config:
                        candidate = Path(config[1]).resolve()
                        if (candidate.parent in (Path("/etc/ssh"), Path("/etc.defaults/ssh"))
                                and candidate.is_file() and candidate.stat().st_uid == 0
                                and not candidate.stat().st_mode & 0o022):
                            return candidate
                    return None
        pid = int(status["PPid"])
    print("listener: not identifiable from this SSH session")


def inspect_file(path, home, uid, public):
    path = path.resolve()
    print("key file:", path)
    if path.is_file():
        readable = subprocess.run(["sudo", "-n", "-u", "taek00", "--", "test", "-r", str(path)]).returncode
        print("  readable as taek00:", readable == 0)
        expected = b'restrict,command="/usr/local/libexec/mymanito-deploy/run" ssh-ed25519 ' + public
        with path.open("rb") as stream:
            lines = [line.split() for line in stream if public in line.split()]
        print("  deployment entry:", "restricted entry present" if any(
            fields[:3] == expected.split() for fields in lines) else "missing or different")
    else:
        print("  key file missing or not a regular file")
    for item in (path, *path.parents):
        if item.exists():
            info = item.stat()
            mode = stat.S_IMODE(info.st_mode)
            issue = info.st_uid not in (0, uid) or bool(mode & 0o022)
            print("  {} uid={} mode={:04o}{}".format(item, info.st_uid, mode, " [StrictModes conflict]" if issue else ""))
        if item == home:
            break


def main():
    user = pwd.getpwnam("taek00")
    home = Path(user.pw_dir).resolve()
    client, _, local, port = sys.argv[1].split()
    print("account:", user.pw_name, "uid:", user.pw_uid, "home:", home, flush=True)
    listener_file = None
    try:
        listener_file = report_listener(port)
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print("listener inspection unavailable:", type(exc).__name__)
    installed = home / ".ssh" / "authorized_keys"
    paths = [installed]
    sshd = shutil.which("sshd")
    if sshd:
        print("sshd config source:", listener_file or "default config", "on disk using", sshd,
              "(live overrides not replayed)")
        context = "user=taek00,addr={0},host={0},laddr={1},lport={2}".format(client, local, port)
        options = ["-f", str(listener_file)] if listener_file else []
        result = subprocess.run([sshd, "-T", "-C", context, *options], stdout=subprocess.PIPE)
        if result.returncode == 0:
            settings = dict(line.split(" ", 1) for line in result.stdout.decode(errors="replace").splitlines() if " " in line)
            for name in ("pubkeyauthentication", "authenticationmethods", "strictmodes", "authorizedkeysfile", "revokedkeys", "loglevel"):
                print(name, settings.get(name, "unknown"))
            algorithms = settings.get("pubkeyacceptedalgorithms", settings.get("pubkeyacceptedkeytypes"))
            if algorithms:
                print("ssh-ed25519 permitted:", "ssh-ed25519" in algorithms.split(","))
            tokens = {"%h": str(home), "%u": user.pw_name, "%U": str(user.pw_uid), "%%": "%"}
            configured = [home / re.sub(r"%[huU%]", lambda m: tokens[m[0]], value)
                          for value in shlex.split(settings.get("authorizedkeysfile", "")) if value != "none"]
            print("installed file in configured paths:", installed.resolve() in [p.resolve() for p in configured])
            paths.extend(configured)
        else:
            print("sshd could not report effective settings")
    else:
        print("sshd executable unavailable for configuration inspection")
    for path in dict.fromkeys(p.resolve() for p in paths):
        inspect_file(path, home, user.pw_uid, sys.argv[2].encode("ascii"))
    # Report only relevant refusal categories. Raw authentication logs can
    # contain unrelated accounts, addresses and key identifiers.
    reasons = ("bad acl permission", "bad ownership or modes", "could not open user", "bad key options", "unknown key option",
               "not in pubkeyaccepted", "key is revoked", "failed publickey", "partial publickey",
               "signature algorithm", "incorrect signature")
    process = re.compile(r"\bsshd(?:-session|-auth)?(?:\[(\d+)\])?:\s*(.*)")
    subject = re.compile(r"(?<![\w.-])(?:taek00|" + re.escape(client) + r")(?![\w.-])")
    def report_events(source, lines):
        events = [m.groups() for line in lines for m in [process.search(line.lower())] if m]
        pids = {pid for pid, msg in events if pid and subject.search(msg)}
        matches = [reason for pid, msg in events if pid in pids or subject.search(msg)
                   for reason in reasons if reason in msg]
        print("recent SSH log (may include earlier attempts):", source,
              ", ".join(dict.fromkeys(matches[-8:])) or "no matching refusal in sampled log")

    for log in (Path("/var/log/auth.log"), Path("/var/log/messages")):
        if not log.is_file():
            print("recent SSH log:", log, "unavailable")
            continue
        with log.open("rb") as stream:
            stream.seek(max(0, os.fstat(stream.fileno()).st_size - 262144))
            lines = stream.read().decode(errors="replace").lower().splitlines()
        report_events(log, lines)
    if shutil.which("journalctl"):
        journal = subprocess.run(["journalctl", "--no-pager", "-n", "600", "-o", "short",
                                  "_COMM=sshd", "_COMM=sshd-session", "_COMM=sshd-auth"], stdout=subprocess.PIPE)
        if journal.returncode == 0:
            report_events("system journal", journal.stdout.decode(errors="replace").splitlines())


if __name__ == "__main__":
    main()

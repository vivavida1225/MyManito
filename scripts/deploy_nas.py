"""Send the current application sources to the existing MyManito NAS stack."""

import argparse
import base64
import codecs
import gzip
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[1]
TARGET = "taek00@192.168.0.200"
PORT = "1517"
PROJECT = "/volume2/docker/mymanito"
KEY = Path.home() / ".ssh" / "id_ed25519_mymanito_deploy"
# These are application-owned build inputs. NAS configuration and volumes live
# outside them. Replacing whole source directories also removes retired code.
INPUTS = (
    "backend/.dockerignore", "backend/Dockerfile", "backend/apps", "backend/config",
    "backend/manage.py", "backend/requirements.txt",
    "frontend/.dockerignore", "frontend/Dockerfile", "frontend/index.html",
    "frontend/nginx", "frontend/package.json", "frontend/package-lock.json",
    "frontend/postcss.config.js", "frontend/public", "frontend/scripts",
    "frontend/src", "frontend/tailwind.config.js", "frontend/vite.config.js",
)
SOURCE_DIRS = {"backend/apps", "backend/config", "frontend/nginx", "frontend/public", "frontend/scripts", "frontend/src"}


def make_bundle(archive):
    files = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z", "--", *INPUTS],
        cwd=ROOT,
    )
    included = set()
    count = 0
    with tarfile.open(archive, "w:gz") as tar:
        for name in sorted(set(files.split(b"\0")) - {b""}):
            rel = PurePosixPath(name.decode("utf-8"))
            if any(part.startswith(".env") for part in rel.parts):
                continue
            path = ROOT.joinpath(*rel.parts)
            if path.is_symlink() or path.resolve() != path:
                raise ValueError(f"Linked deployment input: {rel}")
            if not path.is_file():  # A tracked file removed in the working tree.
                continue
            included.add("/".join(rel.parts[:2]))
            tar.add(path, arcname=f"app/{rel}", recursive=False)
            count += 1
        missing = set(INPUTS) - included
        if missing:
            raise ValueError("Missing build inputs: " + ", ".join(sorted(missing)))
    return count


def unpack_bundle(stream, stage):
    """NAS entry point. Only materialize regular app files in a fresh private directory."""
    present = set()
    with tarfile.open(fileobj=stream, mode="r|gz") as tar:
        for member in tar:
            parts = member.name.split("/")
            unit = "/".join(parts[1:3])
            if (not member.isreg() or len(parts) < 3 or parts[0] != "app" or unit not in INPUTS
                    or (unit in SOURCE_DIRS) != (len(parts) > 3)
                    or "\\" in member.name or any(p in ("", ".", "..") or p.startswith(".env") for p in parts)):
                raise ValueError("Unexpected deployment archive entry")
            target = stage.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as out:
                shutil.copyfileobj(tar.extractfile(member), out)
            target.chmod(0o755 if member.mode & 0o111 else 0o644)
            present.add(unit)
    if present != set(INPUTS):
        raise ValueError("Incomplete application bundle")
    (stage / "managed-paths.txt").write_bytes(("\n".join(INPUTS) + "\n").encode("utf-8"))


def ssh_key_command(action, *options):
    return ["ssh", "-F", "none", "-T", *options, "-o", "ConnectTimeout=15", "-o", "BatchMode=yes",
            "-o", "IdentitiesOnly=yes", "-o", "StrictHostKeyChecking=yes",
            "-i", str(KEY), "-p", PORT, TARGET, action]


def check_registered_key(directory):
    # -E separates OpenSSH's own authentication errors from the NAS helper's stderr.
    log = directory / "ssh-check.log"
    log.write_bytes(b"")
    result = subprocess.run(ssh_key_command("check", "-E", str(log)), stdin=subprocess.DEVNULL)
    diagnostics = log.read_bytes()
    refused = re.escape(TARGET.encode("ascii")) + rb": Permission denied \([\w,-]+\)\."
    if result.returncode == 255 and any(re.fullmatch(refused, line) for line in diagnostics.splitlines()):
        return False
    if diagnostics:
        sys.stderr.write(diagnostics.decode("utf-8", errors="replace"))
    result.check_returncode()
    return True


def setup(directory):
    print("DSM에 이 PC의 배포 전용 공개 키와 배포 도우미를 등록합니다.", flush=True)
    KEY.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    public = KEY.with_suffix(".pub")
    if not KEY.exists() and not public.exists():
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "mymanito-deploy", "-f", str(KEY)], check=True)
    if not KEY.is_file() or not public.is_file():
        raise ValueError(f"Incomplete deployment key pair at {KEY}; restore the existing pair before retrying.")
    archive = directory / "setup.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("deploy_nas.py", "deploy_nas.sh", "install_nas.sh", "nas_deploy_entry.sh"):
            data = (ROOT / "scripts" / name).read_text(encoding="utf-8").encode("utf-8")
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            tar.addfile(entry, BytesIO(data))
        tar.add(public, arcname="deploy.pub", recursive=False)
    ssh = ["ssh", "-F", "none", "-o", "StrictHostKeyChecking=ask", "-o", "ConnectTimeout=15",
           "-o", "NumberOfPasswordPrompts=1", "-p", PORT]
    upload = (
        'set -e; umask 077; d=$(mktemp -d /tmp/mymanito-deploy.XXXXXXXX); '
        'if (umask 022; tar -xzf - -C "$d"); then printf "\\n%s\\n" "$d"; '
        'else rm -rf "$d"; exit 1; fi'
    )
    print(f"[1/3] {TARGET}에 로그인해 설치 파일을 전송합니다. 암호를 입력해도 글자가 표시되지 않습니다.", flush=True)
    with archive.open("rb") as stream:
        result = subprocess.run([*ssh, "-T", TARGET, upload], stdin=stream, stdout=subprocess.PIPE, check=True)
    lines = result.stdout.splitlines()
    if not lines or not re.fullmatch(rb"/tmp/mymanito-deploy\.[A-Za-z0-9]{8}", lines[-1]):
        raise ValueError("NAS did not return a deployment staging directory.")
    stage = lines[-1].decode("ascii")
    remote = (
        f'cd {stage} || exit 1; sh ./install_nas.sh; '
        f'rc=$?; cd /; rm -rf {stage}; exit "$rc"'
    )
    print("[2/3] NAS에 배포 도우미와 공개 키를 등록합니다. SSH 로그인과 sudo에서 DSM 암호를 다시 요청할 수 있습니다.", flush=True)
    subprocess.run([*ssh, "-t", TARGET, remote], check=True)
    print("[3/3] 등록한 키로 NAS 접속과 기존 서비스 상태를 확인합니다.", flush=True)
    if not check_registered_key(directory):
        raise ValueError("등록 후에도 NAS가 전용 키를 거부했습니다. deploy-nas.cmd --diagnose-key로 원인을 확인하세요.")
    print("Unattended NAS deployment is configured.", flush=True)


def trace_key(directory):
    if not sys.stdin.isatty():
        raise ValueError("DSM 암호를 입력할 수 있는 콘솔에서 실행하세요.")
    public = KEY.with_suffix(".pub")
    derived = subprocess.check_output(["ssh-keygen", "-y", "-P", "", "-f", str(KEY)]).split()
    if derived[:2] != public.read_bytes().split()[:2]:
        raise ValueError("배포 키 쌍이 일치하지 않습니다.")
    fingerprint = subprocess.check_output(["ssh-keygen", "-lf", str(public)]).split()[1].decode("ascii")
    script = (ROOT / "scripts" / "trace_nas_key.py").read_bytes()
    payload = base64.b64encode(gzip.compress(script)).decode("ascii")
    loader = "import gzip,base64;exec(gzip.decompress(base64.b64decode('" + payload + "')))"
    remote = ("sudo env PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/sbin:/usr/local/bin:/var/packages/Python3/target/bin "
              "python3 -IBu -c " + shlex.quote(loader) + ' "$SSH_CONNECTION" ' + shlex.quote(fingerprint))
    admin = ["ssh", "-F", "none", "-t", "-o", "StrictHostKeyChecking=yes", "-o", "PubkeyAuthentication=no",
             "-o", "NumberOfPasswordPrompts=1", "-o", "ConnectTimeout=15", "-p", PORT, TARGET, remote]
    reports = ROOT / "tmp"
    reports.mkdir(exist_ok=True)
    client_log = directory / "trace-client.log"
    attempted = restored = False
    probe = None
    with tempfile.NamedTemporaryFile(dir=reports, prefix="nas-key-trace-", suffix=".log", mode="w",
                                     encoding="utf-8", delete=False) as report:
        print("진단 결과 파일:", report.name, flush=True)
        print("DSM 로그인과 sudo 암호를 이 창에 입력하세요. 설정 복원 확인까지 창을 열어 두세요.", flush=True)
        def record(message):
            print(message, file=report, flush=True)

        record("Waiting for administrator login")
        input("DSM 암호를 준비한 후 Enter를 누르면 NAS에 연결합니다. ")
        with subprocess.Popen(admin, stdout=subprocess.PIPE) as session:
            line = bytearray()
            display = codecs.getincrementaldecoder("utf-8")(errors="replace")
            # A sudo prompt has no newline. Display it immediately, but persist
            # only the diagnostic records deliberately emitted by the NAS script.
            while True:
                ch = session.stdout.read(1)
                if not ch:
                    break
                sys.stdout.write(display.decode(ch))
                sys.stdout.flush()
                if ch != b"\n":
                    line.extend(ch)
                    continue
                message = bytes(line).strip().decode("utf-8", errors="replace")
                line.clear()
                if message.startswith("MYMANITO_TRACE "):
                    record(message)
                    restored |= message == "MYMANITO_TRACE RESTORED"
                if message == "MYMANITO_TRACE_READY" and not attempted:
                    attempted = True
                    record("One public-key check requested")
                    command = ssh_key_command("check", "-vv", "-E", str(client_log), "-o", "ConnectionAttempts=1",
                                              "-o", "PreferredAuthentications=publickey", "-o", "UpdateHostKeys=no")
                    try:
                        probe = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
                    except OSError as exc:
                        record(f"Could not start key check: {exc}")
            admin_rc = session.wait()
        if probe is not None:
            try:
                probe.wait(timeout=15)
            except subprocess.TimeoutExpired:
                probe.kill()
                probe.wait()
            detail = client_log.read_bytes() if client_log.exists() else b""
            result = (f"check exit={probe.returncode}, key offered={b'Offering public key' in detail}, "
                      f"server accepted key={b'Server accepts key' in detail}")
            print(result, flush=True)
            record(result)
        record(f"administrator session exit={admin_rc}")
    if admin_rc or probe is None or not restored:
        raise ValueError("진단이 끝까지 확인되지 않았습니다. 위의 결과 파일과 NAS 복원 메시지를 확인하세요.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dry-run", action="store_true", help="check packaging locally without contacting the NAS")
    modes.add_argument("--setup", action="store_true", help="install or update the dedicated SSH deployment key and NAS helper")
    modes.add_argument("--check", action="store_true", help="verify key-only access and the existing stack without deploying")
    modes.add_argument("--diagnose-key", action="store_true", help="inspect NAS SSH key settings using a DSM administrator login")
    modes.add_argument("--trace-key", action="store_true", help="temporarily trace one key check and restore NAS SSH settings")
    args = parser.parse_args()
    if args.diagnose_key:
        public = KEY.with_suffix(".pub").read_bytes().split()
        derived = subprocess.check_output(["ssh-keygen", "-y", "-P", "", "-f", str(KEY)]).split()
        if len(public) < 2 or derived[:2] != public[:2]:
            raise ValueError("이 PC의 공개 키가 배포 개인 키와 일치하지 않습니다.")
        diagnostic = (ROOT / "scripts" / "diagnose_nas_key.py").read_text(encoding="utf-8")
        remote = ("sudo env PATH=/usr/sbin:/usr/bin:/sbin:/bin:/usr/local/sbin:/usr/local/bin:/var/packages/Python3/target/bin "
                  "python3 -IB -c " + shlex.quote(diagnostic) + ' "$SSH_CONNECTION" ' + shlex.quote(public[1].decode("ascii")))
        print("DSM 로그인 및 sudo 암호를 요청할 수 있습니다. SSH 설정과 키 파일을 읽기 전용으로 확인합니다.", flush=True)
        subprocess.run(["ssh", "-F", "none", "-t", "-o", "StrictHostKeyChecking=yes", "-o", "PubkeyAuthentication=no",
                        "-o", "NumberOfPasswordPrompts=1", "-o", "ConnectTimeout=15", "-p", PORT, TARGET, remote], check=True)
        return
    with tempfile.TemporaryDirectory(prefix="mymanito-nas-") as directory:
        directory = Path(directory)
        if args.trace_key:
            trace_key(directory)
            return
        if args.setup:
            setup(directory)
            return
        if args.check:
            if not KEY.is_file():
                raise ValueError("No deployment key on this PC. Run deploy-nas.cmd --setup first.")
            if not check_registered_key(directory):
                raise ValueError("NAS가 전용 키를 거부했습니다. deploy-nas.cmd를 더블클릭하면 기존 키로 등록을 이어갑니다.")
            return
        archive = directory / "application.tar.gz"
        count = make_bundle(archive)
        print(f"{count} app files, {archive.stat().st_size / 1048576:.1f} MiB -> {TARGET}:{PROJECT}", flush=True)
        if args.dry_run:
            print("Dry run complete. No NAS connection was made.")
        else:
            if not KEY.exists():
                setup(directory)
            elif not check_registered_key(directory):
                if not sys.stdin.isatty():
                    raise ValueError("NAS가 전용 키를 거부했습니다. 대화형 콘솔에서 deploy-nas.cmd를 실행해 키를 등록하세요.")
                print("NAS가 이 PC의 전용 키를 거부했습니다. 기존 키로 등록을 이어갑니다. 콘솔에 DSM 암호를 입력하세요.", flush=True)
                setup(directory)
            print("Deploying over SSH using the dedicated key...", flush=True)
            with archive.open("rb") as stream:
                subprocess.run(ssh_key_command("deploy"), stdin=stream, check=True)


if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "--unpack":
            unpack_bundle(sys.stdin.buffer, Path(sys.argv[2]))
        else:
            main()
    except subprocess.CalledProcessError as exc:
        print(f"{exc.cmd[0]} 종료 코드 {exc.returncode}. 위 오류로 작업을 중단했습니다.", file=sys.stderr)
        sys.exit(1)
    except (OSError, ValueError, tarfile.TarError) as exc:
        print(f"Deployment failed: {exc}", file=sys.stderr)
        sys.exit(1)

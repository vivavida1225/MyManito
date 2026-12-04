from io import BytesIO
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from scripts import deploy_nas


class DeployNasTests(unittest.TestCase):
    def test_backend_bundle_contains_the_startup_quiz_seed(self):
        seed = "backend/apps/quizzes/data/system_questions.json"
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory) / "backend.tar.gz"
            with patch.object(deploy_nas, "INPUTS", ("backend/apps",)):
                deploy_nas.make_bundle(archive)
            with tarfile.open(archive) as tar:
                self.assertIn(f"app/{seed}", tar.getnames())
                self.assertEqual(tar.extractfile(f"app/{seed}").read(), (deploy_nas.ROOT / seed).read_bytes())

    def test_diagnosis_uses_one_admin_session_without_key_login_or_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            key = Path(directory) / "key"
            public = b"ssh-ed25519 Zml4dHVyZQ== fixture"
            key.with_suffix(".pub").write_bytes(public)
            with patch.object(deploy_nas, "KEY", key), patch("sys.argv", ["deploy_nas.py", "--diagnose-key"]), \
                    patch.object(subprocess, "check_output", return_value=public), patch.object(subprocess, "run") as ssh:
                deploy_nas.main()
            ssh.assert_called_once()
            command = ssh.call_args.args[0]
            self.assertIn("PubkeyAuthentication=no", command)
            self.assertIn("StrictHostKeyChecking=yes", command)
            self.assertIn("NumberOfPasswordPrompts=1", command)
            self.assertNotIn("install_nas.sh", command[-1])

    def test_setup_stops_after_one_refused_admin_password(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            key = root / "key"
            key.touch()
            key.with_suffix(".pub").write_bytes(b"fixture public key\n")
            denied = subprocess.CalledProcessError(255, ["ssh"])
            with patch.object(deploy_nas, "KEY", key), patch.object(subprocess, "run", side_effect=denied) as ssh:
                with self.assertRaises(subprocess.CalledProcessError):
                    deploy_nas.setup(root)
            ssh.assert_called_once()
            command = ssh.call_args.args[0]
            self.assertIn("NumberOfPasswordPrompts=1", command)

    def test_default_deploy_recovers_only_from_rejected_key(self):
        denial = b"taek00@192.168.0.200: Permission denied (publickey,password).\r\n"
        for rc, diagnostic, console, expected in [
            (255, denial, True, ["check", "setup", "deploy"]),
            (255, denial, False, ["check"]),
            (0, b"", False, ["check", "deploy"]),
            (255, b"Host key verification failed.\n", True, ["check"]),
            (255, b"Connection timed out\n", True, ["check"]),
            (1, denial, True, ["check"]),
        ]:
            with self.subTest(rc=rc, diagnostic=diagnostic), tempfile.TemporaryDirectory() as directory:
                events = []
                key = Path(directory) / "existing-key"
                key.write_bytes(b"existing")

                def ssh(command, **kwargs):
                    action = command[-1]
                    events.append(action)
                    if action == "check" and "-E" in command:
                        Path(command[command.index("-E") + 1]).write_bytes(diagnostic)
                    result = subprocess.CompletedProcess(command, rc if action == "check" else 0)
                    if kwargs.get("check"):
                        result.check_returncode()
                    return result

                with patch.object(deploy_nas, "KEY", key), patch("sys.argv", ["deploy_nas.py"]), \
                        patch("sys.stdin.isatty", return_value=console), \
                        patch.object(deploy_nas, "make_bundle", side_effect=lambda p: p.write_bytes(b"app")), \
                        patch.object(deploy_nas, "setup", side_effect=lambda _: events.append("setup")), \
                        patch.object(subprocess, "run", side_effect=ssh):
                    if expected[-1] == "deploy":
                        deploy_nas.main()
                    else:
                        with self.assertRaises(subprocess.CalledProcessError if console else ValueError):
                            deploy_nas.main()
                self.assertEqual(events, expected)
                self.assertEqual(key.read_bytes(), b"existing")

    def test_packages_current_app_inputs_and_preserves_nas_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            files = {
                ".gitignore": "*.cache\n",
                "frontend/src/old.vue": "old",
                "frontend/src/current.vue": "first",
                "frontend/src/.env.production": "private fixture",
                "frontend/.env": "private fixture",
                "backend/.env": "private fixture",
                "data/media/photo.jpg": "private fixture",
                "docker-compose.yml": "NAS maintains its own configuration",
            }
            for name, contents in files.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(contents.encode("utf-8"))
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            subprocess.run(["git", "-c", "core.autocrlf=false", "add", "."], cwd=root, check=True)
            (root / "frontend/src/old.vue").unlink()
            (root / "frontend/src/current.vue").write_text("working copy", encoding="utf-8")
            (root / "frontend/src/new.vue").write_text("새 화면", encoding="utf-8")
            (root / "frontend/src/dev.cache").write_text("ignored", encoding="utf-8")
            bundle = root / "test.tar.gz"
            with patch.object(deploy_nas, "ROOT", root), patch.object(deploy_nas, "INPUTS", ("frontend/src",)):
                self.assertEqual(deploy_nas.make_bundle(bundle), 2)
            with tarfile.open(bundle) as tar:
                self.assertEqual(set(tar.getnames()), {
                    "app/frontend/src/current.vue", "app/frontend/src/new.vue",
                })
            stage = root / "stage"
            stage.mkdir()
            with bundle.open("rb") as stream, patch.object(deploy_nas, "INPUTS", ("frontend/src",)):
                deploy_nas.unpack_bundle(stream, stage)
            self.assertEqual((stage / "app/frontend/src/current.vue").read_bytes(), b"working copy")
            self.assertEqual((stage / "app/frontend/src/new.vue").read_text(encoding="utf-8"), "새 화면")
            self.assertEqual((stage / "managed-paths.txt").read_bytes(), b"frontend/src\n")

    def test_unpack_rejects_unexpected_entries_before_activation(self):
        regular = tarfile.REGTYPE
        good = ("app/frontend/src/main.js", regular)
        cases = [
            [("app/frontend/src/../../../outside", regular)],
            [("/app/frontend/src/x", regular)],
            [("app/frontend/src/.env.production", regular)],
            [("app/frontend/src/x", tarfile.SYMTYPE)],
            [("app/frontend/src/x", tarfile.LNKTYPE)],
            [("app/backend/Dockerfile/extra", regular)],
            [("app/frontend/src", regular)],
            [("managed-paths.txt", regular)],
            [("deploy_nas.sh", regular)],
            [("app/backend/.env", regular)],
            [good, good],
            [good],  # Missing backend/Dockerfile.
        ]
        for entries in cases:
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as directory:
                archive = BytesIO()
                with tarfile.open(fileobj=archive, mode="w:gz") as tar:
                    for name, kind in entries:
                        entry = tarfile.TarInfo(name)
                        entry.type = kind
                        tar.addfile(entry)
                archive.seek(0)
                stage = Path(directory) / "stage"
                stage.mkdir()
                with patch.object(deploy_nas, "INPUTS", ("frontend/src", "backend/Dockerfile")):
                    with self.assertRaises((ValueError, OSError)):
                        deploy_nas.unpack_bundle(archive, stage)
                self.assertFalse((stage / "managed-paths.txt").exists())
                self.assertFalse((Path(directory) / "outside").exists())

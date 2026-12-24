"""Linux-only UID boundary around the legacy runner's existing subprocess call.

The verifier stays root; each invocation runs under a fresh unprivileged UID.
Only that origin's trusted serialized input, runner and submitted source are
copied to its directory. Private data and scoring code must be root-only.
This is defense in depth, not a general-purpose hostile-code sandbox claim.
"""
import os
from pathlib import Path
import shutil
import signal
import stat
import subprocess
import tempfile


class WorkerSubprocess:
    def __init__(self):
        self.counter = 0

    def __getattr__(self, name):
        return getattr(subprocess, name)

    def run(self, command, **kwargs):
        if os.geteuid() != 0:
            raise RuntimeError('The private verifier must run as root to isolate candidate UIDs')
        self.counter += 1
        uid = 20000 + self.counter
        original = Path(kwargs['cwd'])
        workers = Path('/workers')
        workers.mkdir(mode=0o711, exist_ok=True)
        workers.chmod(0o711)
        scratch = Path(tempfile.mkdtemp(prefix='origin-', dir=workers))
        for name in ('input.pkl', 'candidate.py', 'runner.py'):
            shutil.copyfile(original / name, scratch / name)
            (scratch / name).chmod(0o444)
        scratch.chmod(0o700)
        os.chown(scratch, uid, uid)
        rewritten = [str(scratch / Path(arg).name) if str(arg).startswith(str(original) + '/') else str(arg)
                     for arg in command]
        # setpriv clears groups/capabilities and disallows gaining privilege via exec.
        rewritten = ['setpriv', f'--reuid={uid}', f'--regid={uid}', '--clear-groups',
                     '--no-new-privs', '--bounding-set=-all', '--inh-caps=-all',
                     '--ambient-caps=-all', *rewritten]
        env = {k: str(v).replace(str(original), str(scratch)) for k, v in kwargs['env'].items()}
        timeout = kwargs.pop('timeout')
        kwargs.pop('check', None)
        kwargs.update(cwd=scratch, env=env, start_new_session=True)
        process = None
        try:
            process = subprocess.Popen(rewritten, **kwargs)
            stdout, stderr = process.communicate(timeout=timeout)
            return subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        finally:
            if process is not None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
                for stream in (process.stdout, process.stderr):
                    if stream is not None:
                        stream.close()
            # Also reap detached descendants of this disposable UID.
            for entry in Path('/proc').iterdir():
                if entry.name.isdigit():
                    try:
                        if entry.stat().st_uid == uid:
                            os.kill(int(entry.name), signal.SIGKILL)
                    except (FileNotFoundError, ProcessLookupError, PermissionError):
                        pass
            # Never follow candidate-controlled symlinks or special files as root.
            for name in ('output.json', 'child_diagnostic.txt'):
                source = scratch / name
                try:
                    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                except (FileNotFoundError, OSError):
                    continue
                with os.fdopen(fd, 'rb') as handle:
                    info = os.fstat(handle.fileno())
                    if stat.S_ISREG(info.st_mode) and info.st_size <= 32 * 1024 * 1024:
                        (original / name).write_bytes(handle.read(32 * 1024 * 1024 + 1))
            shutil.rmtree(scratch)

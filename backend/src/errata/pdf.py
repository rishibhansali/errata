"""Untrusted PDF work occurs only in a killable child, never the API process."""
import json
from pathlib import Path
import subprocess
import sys
import time


class InvalidPDF(ValueError):
    pass


def parse_pdf(source: Path, output: Path, *, render=False, timeout=60, rss_limit_kb=768_000, cancelled=None):
    output.mkdir(parents=True, exist_ok=True)
    with subprocess.Popen(
            [sys.executable, '-m', 'errata.pdf_child', str(source.resolve()),
             str(output.resolve()), 'render' if render else 'validate'],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as child:
        deadline = time.monotonic() + timeout
        try:
            while child.poll() is None:
                if cancelled is not None and cancelled.is_set():
                    raise InvalidPDF('PDF processing was cancelled')
                if time.monotonic() >= deadline:
                    raise InvalidPDF('PDF processing exceeded its time limit')
                # RSS watchdog also works on macOS, where RLIMIT_AS is unreliable.
                sample = subprocess.run(['/bin/ps','-o','rss=','-p',str(child.pid)],
                                        capture_output=True, timeout=1, check=False)
                rss = sample.stdout.strip()
                if rss and int(rss) > rss_limit_kb:
                    raise InvalidPDF('PDF processing exceeded its memory limit')
                time.sleep(min(.02, max(0,deadline-time.monotonic())))
            if child.returncode:
                raise InvalidPDF('PDF is invalid, encrypted, or exceeds processing limits')
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
    return json.loads((output / 'manifest.json').read_text())

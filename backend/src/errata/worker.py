"""Run `python -m errata.worker [--once]`; PostgreSQL reconciles missed notices."""
import argparse
from pathlib import Path
import tempfile
import threading
import time
from uuid import uuid4, uuid5, NAMESPACE_URL

from psycopg.types.json import Jsonb
from errata.artifacts import ArtifactStore
from errata.db import connect
from errata.jobs import claim, fail, heartbeat
from errata.pdf import InvalidPDF, parse_pdf
from errata.settings import Settings


def publish(settings, job, manifest, output):
    store = ArtifactStore(settings.artifact_root)
    keys = {p['page_number']: store.put((output / f"{p['page_number']}.png").read_bytes()) for p in manifest['pages']}
    with connect(settings) as conn:
        owned = conn.execute("SELECT id FROM jobs WHERE id=%s AND lease_token=%s AND status='running' AND lease_until>now() FOR UPDATE", (job['id'],job['lease_token'])).fetchone()
        if not owned:
            return False
        run_id = uuid4()
        conn.execute('INSERT INTO extraction_runs(id,version_id,parser_version,config_hash) VALUES (%s,%s,%s,%s)',
                     (run_id,job['version_id'],manifest['parser_version'],manifest['config_hash']))
        for page in manifest['pages']:
            page_id = uuid5(NAMESPACE_URL, f"{job['version_id']}/page/{page['page_number']}")
            conn.execute('INSERT INTO pages VALUES (%s,%s,%s,%s,%s,%s,%s)',
                         (page_id,job['version_id'],page['page_number'],page['width_pt'],page['height_pt'],page['rotation'],keys[page['page_number']]))
            with conn.cursor() as cursor:
                cursor.executemany('INSERT INTO regions VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                    [(uuid5(page_id,str(index)),page_id,run_id,r['kind'],Jsonb(r['bbox']),r['text'],Jsonb(r['coordinate_transform']),r['review_status']) for index,r in enumerate(page['regions'])])
        conn.execute("UPDATE jobs SET status='needs_review',stage='complete',progress=1,lease_until=NULL WHERE id=%s", (job['id'],))
    return True


def run_once(settings):
    job = claim(settings)
    if not job:
        return False
    stop = threading.Event()
    def maintain():
        while not stop.wait(settings.lease_seconds / 3):
            try:
                if not heartbeat(settings, job):
                    return
            except Exception:
                return
    thread = threading.Thread(target=maintain, daemon=True)
    thread.start()
    try:
        with connect(settings) as conn:
            version = conn.execute('SELECT artifact_key FROM document_versions WHERE id=%s', (job['version_id'],)).fetchone()
        store = ArtifactStore(settings.artifact_root)
        # Verify content address before passing an original to the parser.
        raw = store.read(version['artifact_key'])
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            source = directory / 'source.pdf'
            source.write_bytes(raw)
            output = directory / 'rendered'
            manifest = parse_pdf(source,output,render=True,timeout=settings.parser_timeout_seconds)
            publish(settings,job,manifest,output)
    except InvalidPDF:
        fail(settings,job,False)
    except Exception:
        fail(settings,job,True)
    finally:
        stop.set()
        thread.join()
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    settings = Settings()
    while True:
        try:
            worked = run_once(settings)
        except Exception:
            # No credentials, document bodies or driver detail in default logs.
            print('Ingestion dependency unavailable; reconciliation will retry', flush=True)
            worked = False
        if args.once:
            return
        if not worked:
            time.sleep(1)


if __name__ == '__main__':
    main()

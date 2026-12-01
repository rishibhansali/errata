"""Real ingestion, immutable evidence and subprocess CLI integration."""
import json
import os
import subprocess
import sys
from uuid import uuid4

from fastapi.testclient import TestClient

from errata.api.app import create_app
from errata.db import connect
from errata.settings import Settings
from errata.worker import run_once
from test_ingestion import pdf_bytes, text_pdf
from test_ingestion_db import metadata, upload


def test_cli_real_ingested_revisions_empty_page_and_missing_page(disposable_database, tmp_path):
    settings = Settings(database_url=disposable_database, queue_url=None, artifact_root=tmp_path)
    meta = metadata(review_by='Synthetic fixture author; not human-reviewed')
    with TestClient(create_app(settings)) as client:
        versions = []
        for label, data in [('A', text_pdf()), ('B', text_pdf(90)), ('C', pdf_bytes())]:
            response = upload(client, dict(meta, revision_label=label), data)
            assert response.status_code == 202, response.text
            versions.append(response.json()['version_id'])
            assert run_once(settings)
    environment = dict(os.environ, ERRATA_DATABASE_URL=disposable_database)

    def invoke(version, page=1):
        return subprocess.run([sys.executable, '-m', 'errata.grouping_cli',
                               '--version-id', version, '--page-number', str(page)],
                              env=environment, capture_output=True, text=True, timeout=10)

    run_ids = []
    for version in versions:
        process = invoke(version)
        assert process.returncode == 0, process.stderr
        assert process.stderr == ''
        assert invoke(version).stdout == process.stdout
        result = json.loads(process.stdout)
        assert result['version_id'] == version
        assert result['review_status'] == 'unreviewed'
        run_ids.append(result['grouping_run_id'])
        with connect(settings) as conn:
            rows = conn.execute('SELECT id,text,bbox FROM regions WHERE page_id=%s',
                                (result['page_id'],)).fetchall()
            sources = {str(r['id']): r for r in rows}
            extraction = conn.execute('SELECT id FROM extraction_runs WHERE version_id=%s',
                                      (version,)).fetchone()
            assert result['extraction_run_id'] == str(extraction['id'])
        seen = []
        for unit in result['units']:
            for span in unit['members']:
                if span['operation'] == 'copied':
                    ids = span['region_ids']
                    assert unit['retrieval_text'][span['start']:span['end']] == ''.join(sources[r]['text'] for r in ids)
                    seen.extend(ids)
        assert sorted(seen) == sorted(sources)
        if version == versions[-1]:
            assert result['units'] == []
        else:
            assert result['units']
    assert len(set(run_ids)) == 3
    for version, page in [(versions[0], 2), (str(uuid4()), 1)]:
        missing = invoke(version, page)
        assert missing.returncode == 1
        assert missing.stdout == ''
        assert 'Grouping failed:' in missing.stderr
        assert disposable_database not in missing.stderr

"""Real HTTP smoke, using original synthetic fixtures and the configured CLI worker.

Run only against the isolated test services documented in INGESTION_BACKEND.md.
"""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tests'))
from test_ingestion import text_pdf
from test_ingestion_db import metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:58000')
    args = parser.parse_args()
    def request(path, data=None, headers=None):
        try:
            response = urlopen(Request(args.base_url+path,data=data,headers=headers or {}),timeout=90)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            return response.status, json.loads(body) if response.headers.get_content_type()=='application/json' else body
    def upload(meta, data, key):
        boundary = 'errata-'+str(uuid4())
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="metadata"\r\n\r\n'
                +json.dumps(meta)+f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.pdf"\r\nContent-Type: application/pdf\r\n\r\n').encode()+data+f'\r\n--{boundary}--\r\n'.encode()
        return request('/v1/documents',body,{'Content-Type':f'multipart/form-data; boundary={boundary}','Idempotency-Key':key})
    assert request('/health/ready')[0]==200
    meta,key = metadata(),str(uuid4())
    status,first = upload(meta,text_pdf(),key)
    assert status==202,(status,first)
    assert upload(meta,text_pdf(),key)==(200,first)
    assert upload(dict(meta,title='changed'),text_pdf(),key)[0]==409
    status,second = upload(dict(meta,revision_label='B'),text_pdf(90),str(uuid4()))
    assert status==202 and first['document_id']==second['document_id']
    for _ in range(2):
        subprocess.run([sys.executable,'-m','errata.worker','--once'],check=True)
    for record in (first,second):
        status,job = request('/v1/jobs/'+record['job_id'])
        assert status==200 and job['status']=='needs_review',job
        status,page = request(f"/v1/versions/{record['version_id']}/pages/1")
        assert status==200 and len(page['regions'])==9,page
        assert request(page['image_url'])[1].startswith(b'\x89PNG')
        region = request('/v1/regions/'+page['regions'][0]['region_id'])[1]
        assert region['version_id']==record['version_id']
    assert upload(meta,b'not pdf',str(uuid4()))[0]==415
    print('PASS real HTTP: readiness, upload, replay, conflict, two revisions, CLI worker, page/image/region evidence')


if __name__=='__main__':
    main()

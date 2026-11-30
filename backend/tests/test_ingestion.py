import io
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from errata.api.app import create_app
from errata.settings import Settings


def pdf_bytes(rotation=0):
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    page.rotate(rotation)
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def test_invalid_metadata_and_pdf_are_rejected_before_database(tmp_path):
    with TestClient(create_app(Settings(artifact_root=tmp_path))) as client:
        response = client.post('/v1/documents', data={'metadata': '{}'},
                               files={'file': ('x.pdf', pdf_bytes(), 'application/pdf')},
                               headers={'Idempotency-Key': str(uuid4())})
        assert response.status_code == 422
        assert response.json()['error']['code'] == 'invalid_metadata'


def test_artifacts_are_atomic_immutable_and_path_safe(tmp_path):
    from errata.artifacts import ArtifactStore
    store = ArtifactStore(tmp_path)
    key = store.put(b'original')
    assert store.read(key) == b'original'
    assert store.put(b'original') == key
    with pytest.raises(ValueError):
        store.read('../private')
    assert len(list(tmp_path.glob('*/*'))) == 1


def test_bounded_parser_rejects_bad_encrypted_and_accepts_rotation(tmp_path):
    from errata.pdf import parse_pdf, InvalidPDF
    path = tmp_path / 'source.pdf'
    path.write_bytes(b'%PDF-1.7\nbroken')
    with pytest.raises(InvalidPDF):
        parse_pdf(path, tmp_path / 'bad', render=False)
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=200)
    writer.encrypt('password')
    with path.open('wb') as stream:
        writer.write(stream)
    with pytest.raises(InvalidPDF):
        parse_pdf(path, tmp_path / 'encrypted', render=False)
    path.write_bytes(pdf_bytes(90))
    result = parse_pdf(path, tmp_path / 'good', render=True)
    assert result['pages'][0]['width_pt'] == 200
    assert result['pages'][0]['height_pt'] == 300
    assert result['pages'][0]['rotation'] == 90
    assert (tmp_path / 'good' / '1.png').is_file()


@pytest.mark.parametrize('rotation', [0,90,180,270])
def test_cropped_rotated_text_overlay_matches_rendered_ink(tmp_path, rotation):
    from errata.pdf import parse_pdf
    from PIL import Image
    path = tmp_path / 'source.pdf'
    path.write_bytes(text_pdf(rotation))
    output = tmp_path / 'render'
    result = parse_pdf(path, output, render=True)
    page = result['pages'][0]
    assert ''.join(r['text'] for r in page['regions']) == 'SYNTHETIC'
    with Image.open(output / '1.png') as image:
        gray = image.convert('L')
        for region in page['regions']:
            x0,y0,x1,y1 = region['bbox']
            assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1
            crop = gray.crop((int(x0*image.width), int(y0*image.height),
                              int(x1*image.width)+1, int(y1*image.height)+1))
            assert crop.getextrema()[0] < 100
            assert region['review_status'] == 'unreviewed'


def text_pdf(rotation=0):
    """Original synthetic text, no vendor material or corpus review claim."""
    from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject, RectangleObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=200)
    font = DictionaryObject({NameObject('/Type'): NameObject('/Font'),
                             NameObject('/Subtype'): NameObject('/Type1'),
                             NameObject('/BaseFont'): NameObject('/Helvetica')})
    page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'):
        DictionaryObject({NameObject('/F1'): writer._add_object(font)})})
    stream = DecodedStreamObject()
    stream.set_data(b'BT /F1 20 Tf 60 100 Td (SYNTHETIC) Tj ET')
    page[NameObject('/Contents')] = writer._add_object(stream)
    page.cropbox = RectangleObject([20,30,280,180])
    page.rotate(rotation)
    data = io.BytesIO()
    writer.write(data)
    return data.getvalue()


def test_upload_byte_limit_and_disguised_pdf(tmp_path):
    import json
    from test_ingestion_db import metadata
    with TestClient(create_app(Settings(artifact_root=tmp_path))) as client:
        for data, expected in [(b'not pdf',415), (b'%PDF-'+b'x'*25_000_000,413),
                               (b'%PDF-'+b'x'*25_100_000,413)]:
            response = client.post('/v1/documents', data={'metadata':json.dumps(metadata())},
                                   files={'file': ('x.pdf',data,'application/pdf')},
                                   headers={'Idempotency-Key':str(uuid4())})
            assert response.status_code == expected, response.text
            assert 'error' in response.json()


def test_parser_wall_deadline(tmp_path):
    from errata.pdf import parse_pdf, InvalidPDF
    path = tmp_path / 'fixture.pdf'
    path.write_bytes(pdf_bytes())
    with pytest.raises(InvalidPDF, match='time limit'):
        parse_pdf(path, tmp_path / 'render', timeout=0.00001)


def test_parser_memory_watchdog(tmp_path):
    from errata.pdf import parse_pdf, InvalidPDF
    path = tmp_path / 'fixture.pdf'
    path.write_bytes(text_pdf())
    with pytest.raises(InvalidPDF, match='memory limit'):
        parse_pdf(path,tmp_path / 'render',rss_limit_kb=1)


@pytest.mark.parametrize('change', [dict(rights_status='public'),dict(review_by='  '),
    dict(source_url='file:///etc/passwd'),dict(terms_url='javascript:alert(1)'),
    dict(retrieved_at='2026-11-30T00:00:00'),dict(permitted_uses=''),dict(title='x'*501)])
def test_explicit_rights_and_bounded_provenance(change,tmp_path):
    from test_ingestion_db import metadata,upload
    with TestClient(create_app(Settings(artifact_root=tmp_path))) as client:
        response = upload(client,metadata(**change))
        assert response.status_code==422
        assert response.json()['error']['code']=='invalid_metadata'


def test_page_limit_and_truncated_pdf(tmp_path):
    from errata.pdf import parse_pdf,InvalidPDF
    writer = PdfWriter()
    for _ in range(201):
        writer.add_blank_page(width=100,height=100)
    source=tmp_path/'source.pdf'
    with source.open('wb') as stream:
        writer.write(stream)
    with pytest.raises(InvalidPDF):
        parse_pdf(source,tmp_path/'many')
    source.write_bytes(pdf_bytes()[:-10])
    with pytest.raises(InvalidPDF):
        parse_pdf(source,tmp_path/'truncated')


def test_safe_missing_database_failure(tmp_path):
    from test_ingestion_db import metadata,upload
    with TestClient(create_app(Settings(database_url=None,queue_url=None,artifact_root=tmp_path))) as client:
        response=upload(client,metadata())
        assert response.status_code==503
        assert response.json()['error']['retryable'] is True
        assert 'Traceback' not in response.text

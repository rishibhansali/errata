"""CLI-only parser. CPU/file limits supplement parent wall-clock termination.

This is process isolation, not an OS network/filesystem sandbox.
"""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import resource
import sys


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (60, 60))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64_000_000, 64_000_000))
    # macOS does not reliably enforce RLIMIT_AS; geometric bounds are also used.
    if sys.platform != 'darwin':
        resource.setrlimit(resource.RLIMIT_AS, (1_500_000_000, 1_500_000_000))
    import pypdf
    import pypdfium2 as pdfium
    source, output, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
    raw = source.read_bytes()
    if len(raw) > 25_000_000 or not raw.startswith(b'%PDF-') or not raw.rstrip().endswith(b'%%EOF'):
        raise ValueError('invalid PDF framing')
    reader = pypdf.PdfReader(source, strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 200:
        raise ValueError('encrypted or page limit')
    manifest = {'page_count': len(reader.pages), 'parser_version':
                f'pypdf-{pypdf.__version__}/pdfium-{pdfium.PYPDFIUM_INFO.version}',
                'config_hash': hashlib.sha256(b'v1-scale1-maxpixels16000000-charboxes').hexdigest(),
                'pages': []}
    with pdfium.PdfDocument(source) as document:
        total_chars = 0
        total_pixels = 0
        if len(document) != len(reader.pages):
            raise ValueError('parser disagreement')
        for index, source_page in enumerate(reader.pages):
            with closing(document[index]) as page:
                width, height = page.get_size()
                if width <= 0 or height <= 0 or width * height > 16_000_000 or max(width, height) > 8000:
                    raise ValueError('page geometry limit')
                rotation = page.get_rotation()
                record = {'page_number': index + 1, 'width_pt': width,
                          'height_pt': height, 'rotation': rotation, 'regions': []}
                if mode == 'render':
                    with closing(page.render(scale=1)) as bitmap:
                        render_width, render_height = bitmap.width, bitmap.height
                        total_pixels += render_width * render_height
                        if total_pixels > 100_000_000:
                            raise ValueError('document render budget exceeded')
                        bitmap.to_pil().save(output / f'{index+1}.png')
                    # PDFium's device transform accounts for native rotation and crop.
                    import ctypes
                    def point(x, y):
                        dx, dy = ctypes.c_int(), ctypes.c_int()
                        pdfium.raw.FPDF_PageToDevice(page, 0, 0, render_width, render_height,
                                                    0, x, y, dx, dy)
                        return dx.value / render_width, dy.value / render_height
                    with closing(page.get_textpage()) as text:
                        count = text.count_chars()
                        total_chars += count
                        if total_chars > 100_000:
                            raise ValueError('text limit')
                        for i in range(count):
                            token = text.get_text_range(i, 1)
                            if not token.strip():
                                continue
                            left, bottom, right, top = text.get_charbox(i)
                            corners = [point(x, y) for x in (left, right) for y in (bottom, top)]
                            bbox = [max(0, min(x for x,y in corners)), max(0, min(y for x,y in corners)),
                                    min(1, max(x for x,y in corners)), min(1, max(y for x,y in corners))]
                            if bbox[0] >= bbox[2] or bbox[1] >= bbox[3]:
                                continue
                            record['regions'].append({'kind': 'text', 'text': token, 'bbox': bbox,
                                'review_status': 'unreviewed', 'coordinate_transform': {
                                    'source_bbox': [left,bottom,right,top],
                                    'crop_box': list(page.get_cropbox()), 'rotation': rotation,
                                    'method': 'FPDF_PageToDevice', 'render_size': [render_width,render_height]}})
                manifest['pages'].append(record)
    (output / 'manifest.json').write_text(json.dumps(manifest))


if __name__ == '__main__':
    main()

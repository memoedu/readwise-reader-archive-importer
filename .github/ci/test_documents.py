from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import importlib.util
import json
import os
import subprocess

from reportlab.pdfgen.canvas import Canvas

PROJECT = Path(__file__).resolve().parents[2]


def test_pdf(folder):
    spec = importlib.util.spec_from_file_location("reader_pdf", PROJECT / "convert-pdf.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ROOT = folder
    source = folder / "sample.pdf"
    canvas = Canvas(str(source))
    canvas.drawString(25, 750, "First page")
    canvas.showPage()
    canvas.rect(10, 10, 200, 200)
    canvas.showPage()
    canvas.save()
    package = folder / "sample"
    package.mkdir()
    (package / "manifest.json").write_text(json.dumps({"source": {"copy_path": "source/sample.pdf"}, "assets": []}))
    module.convert(source)
    result = folder / "sample-pdf-ordered"
    quality = json.loads((result / "quality.json").read_text())
    assert [p["mode"] for p in quality["pages"]] == ["text_layer", "full_page_image"]
    body = (result / "raw.md").read_text(encoding="utf-8")
    assert "First page" in body and "assets/page-0002-full.png" in body
    assert (result / "source/sample.pdf").read_bytes() == source.read_bytes()


def test_epub_chapters(folder):
    source = folder / "sample.epub"
    with ZipFile(source, "w") as book:
        book.writestr("mimetype", "application/epub+zip")
        book.writestr("META-INF/container.xml", '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
        book.writestr("book.opf", '<package xmlns="http://www.idpf.org/2007/opf" version="3.0"><manifest><item id="one" href="one.xhtml" media-type="application/xhtml+xml"/><item id="two" href="two.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="one"/><itemref idref="two"/></spine></package>')
        for label in ("one", "two"):
            book.writestr(label + ".xhtml", f'<html xmlns="http://www.w3.org/1999/xhtml"><body><p>Chapter {label} text.</p></body></html>')
    # The public importer consumes chapter HTML supplied by the book extractor.
    with ZipFile(source) as book:
        chapters = [book.read(name).decode() for name in ("one.xhtml", "two.xhtml")]
    test = """
import assert from 'node:assert/strict';
import { convertHtml, loadDependencies } from './convert.mjs';
const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const chapters = JSON.parse(Buffer.concat(chunks).toString());
const deps = loadDependencies(process.env.READER_TEST_DEPS);
for (const [i, html] of chapters.entries()) {
  const quote = 'Chapter ' + ['one', 'two'][i] + ' text.';
  const result = convertHtml({id: 'book', html_content: html}, [{id: 'h', parent_id: 'book', content: quote}], [], deps);
  assert.deepEqual(result.issues, []);
  assert.equal(result.annotations.length, 1);
  assert.equal(result.annotations[0].originalText, quote);
}
"""
    subprocess.run(["node", "--input-type=module", "-e", test], cwd=PROJECT,
                   input=json.dumps(chapters), text=True, env=os.environ, check=True)


if __name__ == "__main__":
    with TemporaryDirectory() as temporary:
        test_pdf(Path(temporary))
        test_epub_chapters(Path(temporary))

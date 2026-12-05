"""index.html의 CSS·JS 주소에 ?v=<파일 지문> 붙이기"""

from scripts import stamp_assets as sa

HTML = """<link rel="stylesheet" href="css/a.css">
<script src="https://cdn.example.com/chart.js"></script>
<script src="js/b.js?v=old"></script>
"""


def make_site(tmp_path, a="body{}", b="let x=1;"):
    (tmp_path / "css").mkdir(exist_ok=True)
    (tmp_path / "js").mkdir(exist_ok=True)
    (tmp_path / "css" / "a.css").write_text(a, encoding="utf-8")
    (tmp_path / "js" / "b.js").write_text(b, encoding="utf-8")
    index = tmp_path / "index.html"
    index.write_text(HTML, encoding="utf-8")
    return index


def test_로컬_css_js에만_버전을_붙이고_CDN은_그대로(tmp_path):
    make_site(tmp_path)
    html, missing = sa.stamp_html(HTML, tmp_path)
    assert missing == []
    assert f'href="css/a.css?v={sa.file_version(tmp_path / "css" / "a.css")}"' in html
    assert f'src="js/b.js?v={sa.file_version(tmp_path / "js" / "b.js")}"' in html   # 예전 ?v=old는 바뀜
    assert 'src="https://cdn.example.com/chart.js"' in html


def test_파일을_고치면_그_파일_버전만_바뀐다(tmp_path):
    index = make_site(tmp_path)
    assert sa.stamp_index(index) is True
    first = index.read_text(encoding="utf-8")
    assert sa.stamp_index(index) is False          # 안 고쳤으면 그대로
    (tmp_path / "js" / "b.js").write_text("let x=2;", encoding="utf-8")
    assert sa.stamp_index(index) is True
    second = index.read_text(encoding="utf-8")
    css_line = [line for line in first.splitlines() if "a.css" in line]
    assert css_line[0] in second.splitlines()      # CSS 버전은 그대로
    assert first != second


def test_없는_파일을_가리키면_알려준다(tmp_path):
    _, missing = sa.stamp_html('<script src="js/none.js"></script>', tmp_path)
    assert missing == ["js/none.js"]

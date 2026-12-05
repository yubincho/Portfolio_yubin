"""
대시보드 index.html의 CSS·JS 주소 뒤에 ?v=<버전>을 붙여요 (캐시 문제 막기)

브라우저는 css/dashboard.css 같은 파일을 기억(캐시)해 둬서, 파일을 고쳐도 예전 것을 보여 줄 때가 있어요.
주소 뒤에 ?v=값을 붙이고 파일이 바뀔 때마다 값을 바꾸면, 브라우저가 "새 주소"로 보고 다시 받아요.

버전 값은 날짜가 아니라 "파일 내용의 지문(해시) 앞 10글자"예요.
- 손으로 바꿀 필요가 없어요: 파일을 고치면 지문이 저절로 바뀌어요.
- 안 고친 파일은 버전이 그대로라, 방문자가 그 파일을 다시 받지 않아요.

실행 (analysis-service 폴더에서, 서버 필요 없음):
  uv run python -m scripts.stamp_assets
export_dashboard도 저장이 끝나면 이걸 같이 불러요.
"""

import hashlib
import re
import sys
from pathlib import Path

DASHBOARD_DIR = Path(__file__).resolve().parents[2] / "dashboard"
INDEX_FILE = DASHBOARD_DIR / "index.html"
VERSION_LENGTH = 10

# href="css/x.css" / src="js/x.js" (이미 ?v=가 있으면 그 부분까지). http로 시작하는 CDN 주소는 건드리지 않아요
ASSET_PATTERN = re.compile(r'(?P<attr>href|src)="(?P<path>(?:css|js)/[\w\-./]+\.(?:css|js))(?:\?v=[^"]*)?"')


def file_version(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:VERSION_LENGTH]


def stamp_html(html: str, root: Path) -> tuple[str, list[str]]:
    """html 안의 css/js 주소마다 ?v=<지문>을 붙인 새 html과, 없는 파일 목록을 돌려줘요"""
    missing = []

    def replace(match: re.Match) -> str:
        asset = root / match["path"]
        if not asset.is_file():
            missing.append(match["path"])
            return match[0]
        return f'{match["attr"]}="{match["path"]}?v={file_version(asset)}"'

    return ASSET_PATTERN.sub(replace, html), missing


def stamp_index(index_file: Path = INDEX_FILE) -> bool:
    """index.html을 고쳐 써요. 바뀐 게 있으면 True"""
    html = index_file.read_bytes().decode("utf-8")   # 줄바꿈(CRLF/LF)을 그대로 두려고 bytes로 읽어요
    new_html, missing = stamp_html(html, index_file.parent)
    if missing:
        sys.exit(f"index.html이 가리키는 파일이 없어요: {', '.join(missing)}")
    if new_html == html:
        return False
    index_file.write_bytes(new_html.encode("utf-8"))
    return True


def main() -> None:
    changed = stamp_index()
    print("index.html의 ?v= 버전을 갱신했어요." if changed else "CSS·JS가 그대로라 ?v= 버전도 그대로예요.")


if __name__ == "__main__":
    main()

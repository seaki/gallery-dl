import re
# .. で階層を遡るのではなく、明示的に必要なモジュールを import する
from .common import Extractor
from .. import text
from ..model import ModuleMessage

class XtoonExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/episode/([^/]+)/viewer/?"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.episode_id = match.group(2)

    def items(self):
        # ページソースの取得
        content = self.request(self.url).text

        # タイトル抽出 (text.extract は index 0 を返す前提で処理)
        title_raw = text.extract(content, '<title>', '</title>')
        if isinstance(title_raw, (list, tuple)):
            title_raw = title_raw[0] if title_raw else ""
            
        if title_raw:
            # 区切り文字を考慮して作品タイトルのみ抽出
            title = re.split(r'[|／/]', title_raw)[0].strip()
        else:
            title = self.episode_id

        # 画像URLの抽出 (prdContentStandard版に限定)
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', content)
        
        seen = set()
        index = 1
        for url in image_urls:
            # Next.js特有のエスケープ文字を置換
            clean_url = url.replace('\\u0026', '&')
            
            if clean_url not in seen and "prdContentStandard" in clean_url:
                seen.add(clean_url)
                
                yield ModuleMessage.URL, clean_url, {
                    "user_id"   : self.user_id,
                    "episode_id": self.episode_id,
                    "title"     : title,
                    "page"      : index,
                    "extension" : "jpg",
                    "filename"  : f"{index:03d}"
                }
                index += 1
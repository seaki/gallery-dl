import re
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
        content = self.request(self.url).text

        # タイトル抽出の修正
        # extract() がタプルを返す可能性を考慮し、最初の要素を文字列として取得
        title_raw = text.extract(content, '<title>', '</title>')
        if isinstance(title_raw, tuple):
            title_raw = title_raw[0] if title_raw else ""
            
        if title_raw:
            # 「タイトル | Xtoon」のような形式からタイトル部分のみ抽出
            title = title_raw.split('|')[0].strip()
        else:
            title = self.episode_id

        # Cloudflare Image Delivery URLの抽出
        # re.findall は文字列のリストを返す
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', content)
        
        seen = set()
        index = 1
        for url in image_urls:
            # JSON/Next.jsのエスケープ文字を処理
            clean_url = url.replace('\\u0026', '&')
            
            # 重複を避け、かつ高画質版（prdContentStandard）のみを対象にする
            if clean_url not in seen and "prdContentStandard" in clean_url:
                seen.add(clean_url)
                
                # gallery-dl 1.32.0 の仕様に合わせた yield 形式
                yield ModuleMessage.URL, clean_url, {
                    "user_id"   : self.user_id,
                    "episode_id": self.episode_id,
                    "title"     : title,
                    "page"      : index,
                    "extension" : "jpg",
                    "filename"  : f"{index:03d}"
                }
                index += 1
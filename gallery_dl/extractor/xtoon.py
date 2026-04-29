import re
from .common import Extractor
from .. import text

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

        # タイトルの抽出
        title = text.extract(content, '<title>', '</title>')
        if title:
            title = title.split('|')[0].strip()
        else:
            title = self.episode_id

        # Cloudflare Image Delivery URLの抽出
        # 重複を排除しつつ順番を維持
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', content)
        
        seen = set()
        index = 1
        for url in image_urls:
            # Unicodeエスケープの解除
            clean_url = url.encode().decode('unicode_escape') if '\\u' in url else url
            # 重複チェックと、必要な画質版(prdContentStandard等)に限定
            if clean_url not in seen and "prdContentStandard" in clean_url:
                seen.add(clean_url)
                
                # gallery-dlが期待する形式 (Message.Directory, URL, Metadata)
                # metadata辞書に必要な情報を詰める
                yield (1, clean_url, {
                    "user_id"   : self.user_id,
                    "episode_id": self.episode_id,
                    "title"     : title,
                    "page"      : index,
                    "extension" : "jpg",
                    "filename"  : f"{index:03d}"
                })
                index += 1
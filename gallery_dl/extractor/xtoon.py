import re
# 相対インポートから絶対インポートに変更
from gallery_dl.extractor.common import Extractor
from gallery_dl import text
from gallery_dl.model import ModuleMessage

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

        # タイトル抽出の安全な処理
        title_raw = text.extract(content, '<title>', '</title>')
        
        # タプルで返ってきた場合の処理
        if isinstance(title_raw, (list, tuple)):
            title_raw = title_raw[0] if title_raw else ""
            
        if title_raw:
            # 「作品名 ／ ユーザー名 | Xtoon」のような形式を分割
            # 全角／半角のスラッシュやパイプに対応
            title = re.split(r'[|／/]', title_raw)[0].strip()
        else:
            title = self.episode_id

        # 画像URLの抽出
        # Cloudflare Image DeliveryのURLを抜き出す
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', content)
        
        seen = set()
        index = 1
        for url in image_urls:
            # Next.jsのJSON文字列内にあるURLのアンエスケープ
            clean_url = url.replace('\\u0026', '&').replace('\\u003e', '>').replace('\\u003c', '<')
            
            # 高画質版(prdContentStandard)をターゲットにする
            if clean_url not in seen and "prdContentStandard" in clean_url:
                seen.add(clean_url)
                
                # gallery-dlが期待する (Message, URL, Metadata) のタプルを返す
                yield ModuleMessage.URL, clean_url, {
                    "user_id"   : self.user_id,
                    "episode_id": self.episode_id,
                    "title"     : title,
                    "page"      : index,
                    "extension" : "jpg",
                    "filename"  : f"{index:03d}"
                }
                index += 1
import re
import json
from .common import Extractor
from .. import ytdl

class XtoonExtractor(Extractor):
    """Xtoon.com から画像を抽出するエクストラクター"""
    category = "xtoon"
    # 対応するURLパターン
    pattern = r"https?://xtoon\.com/user/([^/]+)/episode/([^/]+)/viewer"
    example = "https://xtoon.com/user/kusui-chan/episode/10522cb7-716f-4b5e-86b1-e49fcb689ce8/viewer"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.episode_id = match.group(2)

    def _get_images(self):
        # ページソースを取得
        response = self.request(self.url)
        content = response.text

        # Next.js の __next_f データを抽出 (App Router 特有のデータ形式)
        # JSONの一部が文字列として分割されているため、一括でimageUrlを探す
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', content)
        
        # タイトル情報の抽出（SEOメタデータ等から）
        title_match = re.search(r'<title>(.*?)</title>', content)
        title = title_match.group(1).split('|')[0].strip() if title_match else self.episode_id

        # 重複を除去しつつ、順番を維持
        seen = set()
        index = 1
        for url in image_urls:
            # Unicodeエスケープの解除
            clean_url = url.encode().decode('unicode_escape') if '\\u' in url else url
            # 重複チェック（prdContentStandard 等が含まれる本番用URLのみ採用）
            if clean_url not in seen and "prdContentStandard" in clean_url:
                yield {
                    "url": clean_url,
                    "title": title,
                    "user_id": self.user_id,
                    "episode_id": self.episode_id,
                    "page": index,
                    "extension": "jpg" # 実際はフォーマットに合わせて調整
                }
                seen.add(clean_url)
                index += 1

    def items(self):
        for img in self._get_images():
            yield img
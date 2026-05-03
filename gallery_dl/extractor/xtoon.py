# -*- coding: utf-8 -*-

"""Extractors for https://xtoon.com/"""

import re
from .common import Extractor, Message
from .. import text

class XtoonExtractor(Extractor):
    """Xtoon用Extractor - PixivExtractorの設計思想を一部反映"""
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/episode/([^/]+)/viewer/?"
    
    # Pixiv版のように、ディレクトリとファイル名のフォーマットを明示
    directory_fmt = ("{category}", "{user_id}", "{episode_id} {title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.episode_id = match.group(2)

    def items(self):
        page = self.request(self.url).text
        metadata = self._extract_metadata(page)

        # --- 重要: ここを追加 ---
        # 保存先ディレクトリを初期化するためのメッセージを送出します
        yield Message.Directory, "", metadata
        # ------------------------

        # Cloudflare Image DeliveryのURLを抽出
        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', page)
        
        seen = set()
        index = 1

        for url in image_urls:
            clean_url = url.replace('\\u0026', '&')
            
            if "prdContentStandard" in clean_url and clean_url not in seen:
                seen.add(clean_url)
                
                item_data = metadata.copy()
                item_data["page"] = index
                
                # Pixiv実装同様、各アイテムのURLを送出
                yield Message.Url, clean_url, item_data
                index += 1

    def _extract_metadata(self, page):
        """PixivExtractor.metadata() に相当する処理"""
        title_raw = text.extract(page, '<title>', '</title>')
        if title_raw:
            title = re.split(r'[|／/]', title_raw)[0].strip()
        else:
            title = self.episode_id

    def _extract_metadata(self, page):
        """PixivExtractor.metadata() に相当する処理"""
        title_raw = text.extract(page, '<title>', '</title>')
        
        # title_raw がタプルやリストで返ってきた場合、最初の要素を取り出す
        if isinstance(title_raw, (tuple, list)):
            title_raw = title_raw[0] if title_raw else ""

        if title_raw:
            # ここで re.split に渡されるのは確実に文字列になります
            title = re.split(r'[|／/]', title_raw)[0].strip()
        else:
            title = self.episode_id

        return {
            "user_id"   : self.user_id,
            "episode_id": self.episode_id,
            "title"     : title,
            "extension" : "jpg"
        }
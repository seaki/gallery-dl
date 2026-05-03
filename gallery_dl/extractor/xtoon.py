# -*- coding: utf-8 -*-

"""Extractors for https://xtoon.com/"""

import re
from .common import Extractor, Message
from .. import text
from .. import util

class XtoonExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/(episode|series)/([^/]+)"
    
    # dateを使用してディレクトリ名やタイムスタンプを制御できるように変更
    directory_fmt = ("{category}", "{user_id}", "{parent_title}", "{date:%Y-%m-%d} {episode_id} {title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.mode = match.group(2)
        self.content_id = match.group(3)

    def items(self):
        if self.mode == "series":
            yield from self._handle_series()
        else:
            yield from self._handle_episode()

    def _handle_series(self):
        """APIから全エピソードを取得し、投稿日時もキューに送る"""
        api_url = f"https://api.xtoon.com/api/v1/series/{self.content_id}/episodes?limit=100"
        data = self.request(api_url).json()

        # シリーズタイトルの取得
        page = self.request(self.url).text
        series_title = text.extr(page, '<title>', '</title>')
        if series_title:
            series_title = re.split(r'[|／/]', series_title)[0].strip()

        episodes = data if isinstance(data, list) else data.get("items", [])
        
        for ep in episodes:
            uuid = ep.get("id") or ep.get("episode_id")
            if not uuid:
                continue
            
            # 投稿日時の取得（ISO 8601形式を想定: 2024-05-03T18:00:00Z）
            # gallery-dlのutil.parsedateを使用してdatetimeオブジェクトに変換
            pub_date = util.parsedate(ep.get("published_at") or ep.get("created_at"))
            
            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{uuid}/viewer"
            
            # Message.Queueに日付データも同梱して送る
            yield Message.Queue, full_url, {
                "parent_title": series_title,
                "date": pub_date
            }

    def _handle_episode(self):
        page = self.request(self.url).text
        metadata = self._extract_metadata(page)

        # 投稿日時がキューから渡されていない場合、HTMLから抽出を試みる
        if not metadata.get("date"):
            # Next.jsのJSON内にある published_at を探す
            date_match = re.search(r'"published_at"\s*:\s*"([^"]+)"', page)
            if date_match:
                metadata["date"] = util.parsedate(date_match.group(1))

        yield Message.Directory, "", metadata

        image_urls = re.findall(r'https://imagedelivery\.net/[^"\\ ]+', page)
        seen = set()
        index = 1

        for url in image_urls:
            clean_url = url.replace('\\u0026', '&')
            if "prdContentStandard" in clean_url and clean_url not in seen:
                seen.add(clean_url)
                item_data = metadata.copy()
                item_data["page"] = index
                
                # gallery-dlのコア機能が item_data["date"] を見て
                # ファイルの mtime を自動的に設定してくれる
                yield Message.Url, clean_url, item_data
                index += 1

    def _extract_metadata(self, page):
        title_raw = text.extr(page, '<title>', '</title>')
        title = re.split(r'[|／/]', title_raw)[0].strip() if title_raw else self.content_id

        # kwdict (Queueから引き継いだデータ) を優先して取得
        return {
            "user_id"     : self.user_id,
            "episode_id"  : self.content_id,
            "title"        : title,
            "extension"    : "jpg",
            "parent_title" : self.kwdict.get("parent_title", "Unknown Series"),
            "date"         : self.kwdict.get("date")
        }
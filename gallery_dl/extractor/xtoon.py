# -*- coding: utf-8 -*-

"""Extractors for https://xtoon.com/"""

import re
from .common import Extractor, Message
from .. import text

class XtoonExtractor(Extractor):
    """Xtoon用Extractor - ViewerとSeriesの両方に対応"""
    category = "xtoon"
    # PatternをViewer用とSeries用の両方にマッチするように拡張
    pattern = r"https?://xtoon\.com/user/([^/]+)/(episode|series)/([^/]+)"
    
    directory_fmt = ("{category}", "{user_id}", "{parent_title}", "{episode_id} {title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.mode = match.group(2)  # 'episode' か 'series'
        self.content_id = match.group(3)

    def items(self):
        if self.mode == "series":
            # --- シリーズモード: 各エピソードのURLを抽出して再帰的に呼び出す ---
            yield from self._handle_series()
        else:
            # --- エピソードモード: 既存の画像抽出ロジック ---
            yield from self._handle_episode()

    def _handle_series(self):
        """シリーズページからエピソード一覧を抽出（強化版）"""
        page = self.request(self.url).text
        
        # シリーズタイトルの取得
        series_title = text.extr(page, '<title>', '</title>')
        if series_title:
            series_title = re.split(r'[|／/]', series_title)[0].strip()
        
        # 正規表現を緩和: /user/ID/episode/ID/viewer 形式を柔軟に探す
        # バックスラッシュによるエスケープ (\/) にも対応
        pattern = r"/user/[^/\" ]+/episode/[^/\" ]+/viewer"
        episodes = re.findall(pattern, page.replace('\\/', '/'))
        
        # 重複除去
        seen = set()
        count = 0
        for ep_path in episodes:
            # クオーテーションなどが混じっていた場合のクリーンアップ
            ep_path = ep_path.strip('\\" ')
            full_url = "https://xtoon.com" + ep_path
            
            if full_url not in seen:
                seen.add(full_url)
                count += 1
                yield Message.Queue, full_url, {"parent_title": series_title}

        # 1件も見つからなかった場合、デバッグ用に情報を出す
        if count == 0:
            self.log.debug("HTML source length: %d", len(page))
            self.log.info("No episode links found with pattern: %s", pattern)
        else:
            self.log.info("Found %d episodes in series: %s", count, series_title)

    def _handle_series(self):
        """シリーズページからAPI経由で全エピソードを抽出"""
        # APIエンドポイントの構築
        api_url = f"https://api.xtoon.com/api/v1/series/{self.content_id}/episodes?limit=100"
        
        # APIリクエストの実行
        self.log.debug("Fetching episode list from API: %s", api_url)
        response = self.request(api_url)
        data = response.json()

        # シリーズタイトルの取得（HTMLから取得、またはAPIレスポンスに含まれていればそこから）
        # ※APIレスポンスにタイトルが含まれていない場合はHTML側から取得
        series_title = self.kwdict.get("parent_title")
        if not series_title:
            page = self.request(self.url).text
            series_title = text.extr(page, '<title>', '</title>')
            if series_title:
                series_title = re.split(r'[|／/]', series_title)[0].strip()

        # JSONからエピソードIDを抽出
        # APIレスポンスの構造が [ { "id": "uuid", ... }, ... ] と仮定
        count = 0
        
        # dataがリスト形式、または "items" などのキーに入っている場合に対応
        episodes = data if isinstance(data, list) else data.get("items", [])
        
        for ep in episodes:
            # エピソードIDの取得（キー名はAPIのレスポンスに合わせて調整してください）
            uuid = ep.get("id") or ep.get("episode_id")
            if not uuid:
                continue
                
            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{uuid}/viewer"
            
            count += 1
            yield Message.Queue, full_url, {"parent_title": series_title}

        if count == 0:
            self.log.warning("No episodes found in API response. Response: %s", data)
        else:
            self.log.info("Found %d episodes via API in series: %s", count, series_title)

    def _extract_metadata(self, page):
        title_raw = text.extr(page, '<title>', '</title>')
        if title_raw:
            title = re.split(r'[|／/]', title_raw)[0].strip()
        else:
            title = self.content_id

        return {
            "user_id"   : self.user_id,
            "episode_id": self.content_id,
            "title"     : title,
            "extension" : "jpg",
            "parent_title": self.kwdict.get("parent_title", "") # シリーズ経由ならシリーズ名が入る
        }
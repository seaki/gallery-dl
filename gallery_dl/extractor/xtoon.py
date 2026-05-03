# -*- coding: utf-8 -*-

"""Extractors for https://xtoon.com/"""

import re
import os
from datetime import datetime
from .common import Extractor, Message
from .. import text
from .. import util

class XtoonExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/(episode|series)/([^/]+)"
    
    # LTO管理を意識したディレクトリ構造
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
        """APIから全エピソードを取得し、シリーズ情報を保存する"""
        api_url = f"https://api.xtoon.com/api/v1/series/{self.content_id}/episodes?limit=100"
        data = self.request(api_url).json()

        page = self.request(self.url).text
        series_title = text.extr(page, '<title>', '</title>')
        if series_title:
            series_title = re.split(r'[|／/]', series_title)[0].strip()
        
        description = text.extr(page, 'property="og:description" content="', '"') or ""

        # --- 設定からベースディレクトリを取得 ---
        base_dir = self.config(("extractor", "base-directory"), "./gallery-dl")
        base_dir = os.path.abspath(os.path.expanduser(base_dir))
        
        series_dir = os.path.join(base_dir, self.category, self.user_id, series_title)
        os.makedirs(series_dir, exist_ok=True)
        
        # 作品情報の書き出し
        timestamp_obj = datetime.now()
        timestamp_str = timestamp_obj.strftime("%Y-%m-%d_%H%M%S")
        info_path = os.path.join(series_dir, f"{timestamp_str}_series_info.txt")
        
        with open(info_path, "w", encoding="utf-8") as f:
            f.write(f"Title: {series_title}\n")
            f.write(f"URL: {self.url}\n")
            f.write(f"User: {self.user_id}\n")
            f.write(f"Description:\n{description}\n")
            f.write("-" * 30 + "\n")
            f.write(f"Archived at: {timestamp_str}\n")

        self.log.info("Saved series metadata to: %s", info_path)

        # エピソード処理
        episodes = data if isinstance(data, list) else data.get("items", [])
        for ep in episodes:
            uuid = ep.get("id") or ep.get("episode_id")
            if not uuid: continue
            
            # 投稿日時のパース ( ISO 8601 形式等に対応 )
            raw_date = ep.get("published_at") or ep.get("created_at")
            # util.datetimeConvert 等の代わりにより確実な util.strptime を検討
            # 多くの場合、gallery-dlでは util.parsedate ではなく util.parse_datetime を使います
            pub_date = util.parse_datetime(raw_date) if raw_date else None
            
            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{uuid}/viewer"
            
            yield Message.Queue, full_url, {
                "parent_title": series_title,
                "date": pub_date
            }

    def _handle_episode(self):
        page = self.request(self.url).text
        metadata = self._extract_metadata(page)

        # 個別実行時などの日付補完
        if not metadata.get("date"):
            # Next.jsのJSON内の published_at を正規表現で抽出
            date_match = re.search(r'"published_at"\s*:\s*"([^"]+)"', page)
            if date_match:
                metadata["date"] = util.parse_datetime(date_match.group(1))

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
                yield Message.Url, clean_url, item_data
                index += 1

    def _extract_metadata(self, page):
        title_raw = text.extr(page, '<title>', '</title>')
        title = re.split(r'[|／/]', title_raw)[0].strip() if title_raw else self.content_id
        return {
            "user_id"     : self.user_id,
            "episode_id"  : self.content_id,
            "title"        : title,
            "extension"    : "jpg",
            "parent_title" : self.kwdict.get("parent_title", "Unknown Series"),
            "date"         : self.kwdict.get("date")
        }
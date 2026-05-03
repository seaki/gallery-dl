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

    def _clean_title(self, title):
        """タイトルからサイト名や装飾文字を除去する"""
        if not title:
            return ""
        # 1. 「～を読む」やサイト名、区切り文字以降を削除
        title = re.split(r'」を読む| - Xtoon|\||／|/', title)[0]
        # 2. 先頭の「」を除去（もし残っていたら）
        title = re.sub(r'^「', '', title)
        return title.strip()

    def _handle_series(self):
        """APIから作品詳細とエピソード一覧を両方取得する"""
        
        # 1. シリーズの基本情報を取得（Descriptionが含まれているはず）
        # エピソード一覧APIにシリーズ情報が載っていない場合、詳細APIを叩く
        info_api_url = f"https://api.xtoon.com/api/v1/series/{self.content_id}"
        try:
            series_info = self.request(info_api_url).json()
            # APIのフィールド名を確認（恐らく 'description' か 'caption'）
            description = series_info.get("description") or series_info.get("caption") or ""
            # タイトルもAPIから取ったほうが確実
            series_title = self._clean_title(series_info.get("title"))
        except Exception:
            description = ""
            series_title = self.content_id

        # 2. エピソード一覧を取得
        episodes_api_url = f"https://api.xtoon.com/api/v1/series/{self.content_id}/episodes?limit=100"
        data = self.request(episodes_api_url).json()

        # ベースディレクトリ取得
        base_dir = self.config(("extractor", "base-directory"), "./gallery-dl")
        base_dir = os.path.abspath(os.path.expanduser(base_dir))
        
        series_dir = os.path.join(base_dir, self.category, self.user_id, series_title)
        os.makedirs(series_dir, exist_ok=True)
        
        # 作品情報の書き出し
        timestamp_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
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
            
            # 投稿日時
            raw_date = ep.get("published_at") or ep.get("created_at")
            pub_date = util.parse_datetime(raw_date) if raw_date else None
            
            # 各エピソードのタイトルもクリーンにする
            ep_title = self._clean_title(ep.get("title"))
            
            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{uuid}/viewer"
            
            yield Message.Queue, full_url, {
                "parent_title": series_title,
                "date": pub_date,
                "title": ep_title  # クリーンなエピソードタイトルを渡す
            }

    def _handle_episode(self):
        page = self.request(self.url).text
        metadata = self._extract_metadata(page)

        if not metadata.get("date"):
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
        # 既にQueueからクリーンなタイトルが渡されている場合はそれを使う
        title = self.kwdict.get("title")
        if not title:
            title_raw = text.extr(page, '<title>', '</title>')
            title = self._clean_title(title_raw) or self.content_id

        return {
            "user_id"     : self.user_id,
            "episode_id"  : self.content_id,
            "title"        : title,
            "extension"    : "jpg",
            "parent_title" : self.kwdict.get("parent_title", "Unknown Series"),
            "date"         : self.kwdict.get("date")
        }
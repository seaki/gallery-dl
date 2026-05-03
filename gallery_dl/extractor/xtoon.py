# -*- coding: utf-8 -*-

"""Extractors for https://xtoon.com/"""

import re
import os
from datetime import datetime
from .common import Extractor, Message
from .. import util

class XtoonExtractor(Extractor):
    category = "xtoon"
    # ユーザー名/ID、モード、コンテンツIDをキャプチャ
    pattern = r"https?://xtoon\.com/user/([^/]+)/(episode|series)/([^/]+)(?:/.*)?"
    
    # 保存ディレクトリとファイル名のフォーマット
    directory_fmt = ("{category}", "{user_id}", "{parent_id} {parent_title}", "{episode_id} {title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.mode = match.group(2)
        self.content_id = match.group(3)
        # APIのベースURL
        self.api_base = "https://api.xtoon.com/api/v1"

    def items(self):
        self.log.info("mode: %s", self.mode)
        if self.mode == "series":
            yield from self._handle_series()
        else:
            yield from self._handle_episode()

    def _clean_title(self, title):
        """タイトルから不要な装飾を除去"""
        if not title:
            return ""
        title = re.split(r'」を読む| - Xtoon|\||／|/', title)[0]
        title = re.sub(r'^「', '', title)
        return title.strip()

    def _handle_series(self):
        """シリーズ詳細とエピソード一覧をAPIから取得"""
        
        # 1. 作品詳細情報の取得
        series_api = f"{self.api_base}/series/{self.content_id}"
        series_data = self.request(series_api).json()
        
        series_title = self._clean_title(series_data.get("title"))
        description = series_data.get("synopsis") or ""
        author_name = series_data.get("author", {}).get("name", self.user_id)
        tags = [t.get("name") for t in series_data.get("tags", [])]
        is_ai = series_data.get("isAiGenerated", False)

        # メタデータ保存
        base_dir = self.config(("extractor", "base-directory"), "./gallery-dl")
        base_dir = os.path.abspath(os.path.expanduser(base_dir))
        series_dir = os.path.join(base_dir, self.category, self.user_id, f"{self.content_id} {series_title}")
        os.makedirs(series_dir, exist_ok=True)
        
        timestamp_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        info_path = os.path.join(series_dir, f"{timestamp_str}_series_info.txt")
        
        with open(info_path, "w", encoding="utf-8") as f:
            f.write(f"Title: {series_title}\n")
            f.write(f"Author: {author_name}\n")
            f.write(f"URL: {self.url}\n")
            f.write(f"AI Generated: {'Yes' if is_ai else 'No'}\n")
            f.write(f"Tags: {', '.join(tags)}\n")
            f.write(f"Description:\n{description}\n")
            f.write("-" * 30 + "\n")
            f.write(f"Last Updated: {series_data.get('updatedAt', 'Unknown')}\n")
            f.write(f"Archived at: {timestamp_str}\n")

        self.log.info("Saved series metadata to: %s", info_path)

        # 2. エピソード一覧の取得
        episodes_api = f"{self.api_base}/series/{self.content_id}/episodes?limit=100"
        ep_data = self.request(episodes_api).json()
        episodes = ep_data.get("items", [])

        self.log.info("Found %d episodes", len(episodes))   # ← 追加

        for i, ep in enumerate(episodes, 1):
            uuid = ep.get("id") or ep.get("episode_id")
            if not uuid:
                self.log.warning("Episode %d has no id", i)
                continue
                
            ep_title = self._clean_title(ep.get("title"))
            # 投稿日時
            raw_date = ep.get("publishedAt") or ep.get("published_at") or ep.get("created_at")
            pub_date = None
            if raw_date:
                try:
                    # ISO形式の日付をそのまま渡す（gallery-dlは自動で扱える）
                    pub_date = raw_date
                except Exception:
                    pass            

            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{uuid}"   # /viewer 削除
            
            self.log.info("Queueing episode %d: %s (%s)", i, uuid, ep_title)   # ← 重要：ログ追加
            
            yield Message.Queue, full_url, {
                "parent_title": series_title,
                "parent_id": self.content_id,
                "episode_title": ep_title,      # title → episode_title に変更推奨
                "date": pub_date,
            }

    def _handle_episode(self):
        """エピソード内の画像一覧をAPIから取得"""
        
        # HTMLをパースする代わりに、APIから直接画像リストを取得可能
        pages_api = f"{self.api_base}/episodes/{self.content_id}/pages"
        try:
            pages_data = self.request(pages_api).json()
        except Exception:
            # 万が一APIが失敗した場合は従来のHTMLパースへフォールバック
            return self._handle_episode_fallback()

        metadata = self._extract_metadata(None)
        yield Message.Directory, "", metadata

        for i, page in enumerate(pages_data, 1):
            image_url = page.get("url")
            if not image_url: continue
            
            item_data = metadata.copy()
            item_data["page"] = i
            yield Message.Url, image_url, item_data

    def _handle_episode_fallback(self):
        """従来のHTML正規表現による画像抽出"""
        page = self.request(self.url).text
        metadata = self._extract_metadata(page)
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
        # Queue経由のデータがあれば優先、なければページから取得
        title = self.kwdict.get("title")
        if not title and page:
            from .. import text
            title_raw = text.extr(page, '<title>', '</title>')
            title = self._clean_title(title_raw)
        
        return {
            "user_id"     : self.user_id,
            "episode_id"  : self.content_id,
            "title"        : title or self.content_id,
            "extension"    : "jpg",
            "parent_title" : self.kwdict.get("parent_title", "Unknown Series"),
            "date"         : self.kwdict.get("date")
        }
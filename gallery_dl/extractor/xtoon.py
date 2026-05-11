# -*- coding: utf-8 -*-

# Copyright 2026 @seaki
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License version 2 as
# published by the Free Software Foundation.

"""Extractors for https://xtoon.com/"""

from .common import Extractor, Message
from .. import dt

class XtoonUserExtractor(Extractor):
    category = "xtoon"
    subcategory = "user"
    pattern = r"https?://xtoon\.com/user/([^/?#]+)/?(?:[?#].*)?$"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_name = match.group(1)
        self.api_base = "https://api.xtoon.com/api/v1"
        self.cookies_domain = "xtoon.com"

    def initialize(self):
        Extractor.initialize(self)
        if session := self.cookies.get("__session", domain="xtoon.com"):
            self.log.debug("Found session cookie: %s", session)
            self.session.headers["Authorization"] = f"Bearer {session}"

    def items(self):
        # Step 1: name → userId (UUID)
        try:
            user_data = self.request(
                f"{self.api_base}/users/{self.user_name}"
            ).json()
        except Exception as e:
            self.log.warning("Failed to fetch user info: %s", e)
            return

        user_id = user_data.get("userId")
        if not user_id:
            self.log.warning("userId not found in user data")
            return

        self.log.debug("Resolved %s -> %s", self.user_name, user_id)

        # Step 2: userId → series list
        try:
            series_data = self.request(
                f"{self.api_base}/creators/{user_id}/series"
            ).json()
        except Exception as e:
            self.log.warning("Failed to fetch series list: %s", e)
            return

        series_list = series_data.get("items", [])
        self.log.debug("Found %d series for %s", len(series_list), self.user_name)

        for series in series_list:
            series_id = series.get("id")
            if not series_id:
                self.log.warning("Series has no id: %s", series)
                continue

            url = f"https://xtoon.com/user/{self.user_name}/series/{series_id}"
            self.log.debug("Queueing series: %s", url)

            yield Message.Queue, url, {
                "_extractor": XtoonSeriesExtractor,
            }

class XtoonSeriesExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/series/([^/]+)(?:/.*)?"

    directory_fmt = ("{category}", "{user_id}", "{parent_id} {parent_title}", "{episode_number:>04} {episode_id} {episode_title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.content_id = match.group(2)
        # APIのベースURL
        self.api_base = "https://api.xtoon.com/api/v1"

    def items(self):
        yield from self._handle_series()

    def _handle_series(self):
        self.log.debug("Processing series: %s", self.content_id)
        series_api = f"{self.api_base}/series/{self.content_id}"
        try:
            series_data = self.request(series_api).json()
            # self.log.debug("Series data: %s", series_data)
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return

        series_episodes_api = f"{self.api_base}/series/{self.content_id}/episodes?limit=100"
        try:
            series_episodes_data = self.request(series_episodes_api).json()
            # self.log.debug("Series episodes data: %s", series_episodes_data)
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return
        
        episodes = series_episodes_data.get("items", [])
        self.log.debug("API returned %d episodes", len(episodes))
        for episode in episodes:
            episode_id = episode.get("id")
            if not episode_id:
                self.log.warning("Episode has no id: %s", episode)
                continue
            # self.log.debug("Processing episode: %s", episode_id)

            full_url = f"https://xtoon.com/user/{self.user_id}/episode/{episode_id}/viewer"
            self.log.debug("Queueing URL: %s", full_url)
            
            yield Message.Queue, full_url, {
                "_extractor": XtoonEpisodeExtractor,
                "parent_title": series_data.get("title", ""),
                "parent_id": self.content_id,
                "episode_title": episode.get("title", "")
            }

class XtoonEpisodeExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/episode/([^/]+)(?:/.*)?"

    directory_fmt = ("{category}", "{user_id}", "{parent_id} {parent_title}", "{episode_number:>04} {episode_id} {episode_title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.content_id = match.group(2)
        # APIのベースURL
        self.api_base = "https://api.xtoon.com/api/v1"

    def items(self):
        yield from self._handle_episode()
            
    def _handle_episode(self):
        self.log.debug("Processing episode: %s", self.content_id)
        
        directory_data = {}
        
        directory_data["user_id"] = self.user_id

        # APIからエピソードの詳細情報を取得する処理
        episode_api = f"{self.api_base}/episodes/{self.content_id}"
        try:
            episode_data = self.request(episode_api).json()
            self.log.debug("Episode data: %s", episode_data)
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return
        
        directory_data["episode_id"] = self.content_id
        directory_data["episode_title"] = episode_data.get("title", "")
        series_id = episode_data.get("seriesId")
        
        # エピソードのIDを使用してシリーズの情報を取得する
        # TODO: シリーズURLを指定されている場合、_handle_series() から dict が渡されているはずなので、それを優先する
        series_api = f"{self.api_base}/series/{series_id}"
        try:
            series_data = self.request(series_api).json()
            self.log.debug("Series data: %s", series_data)
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return
        
        # エピソードの詳細情報を取得する
        # TODO: シリーズURLを指定されている場合、_handle_series() から dict が渡されているはずなので、それを優先する
        series_episodes_api = f"{self.api_base}/series/{series_id}/episodes?limit=100"
        try:
            series_episodes_data = self.request(series_episodes_api).json()
            self.log.debug("Series episodes data: %s", series_episodes_data)
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return

        episode_number = next(
            item["number"] for item in series_episodes_data.get("items", []) if item.get("id") == self.content_id
        )
        directory_data["episode_number"] = episode_number

        directory_data["parent_id"] = series_id
        directory_data["parent_title"] = series_data.get("title", "")
        
        pub_date = episode_data.get("publishedAt") or episode_data.get("published_at")
        mtime = dt.to_ts(dt.parse_iso(pub_date)) if pub_date else None

        # ページ一覧を取得
        pages_api = f"{self.api_base}/episodes/{self.content_id}/pages"
        try:
            pages_data = self.request(pages_api).json()
            self.log.debug("Pages data: %s", pages_data)
            self.log.debug("API returned %d pages", len(pages_data))
        except Exception as e:
            self.log.warning("API request failed: %s", e)
            return

        # TODO: メタデータをpackして Message.Diretory を呼ぶ
        yield Message.Directory, "", directory_data
        
        for i, page in enumerate(pages_data, 1):
            image_url = page.get("url") or page.get("imageUrl")
            if not image_url:
                self.log.warning("Page %d has no url", i)
                continue

            self.log.debug("mtime: %s", mtime)

            yield Message.Url, image_url, {
                "page": i,
                "extension": "jpg",
                "_mtime_meta": mtime
            }
            
        self.log.debug("Finished processing episode: %s", self.content_id)

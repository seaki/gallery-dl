# -*- coding: utf-8 -*-

# Copyright 2026 @seaki
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License version 2 as
# published by the Free Software Foundation.

"""Extractors for https://xtoon.com/"""

from .common import Extractor, Message

class XtoonExtractor(Extractor):
    category = "xtoon"
    pattern = r"https?://xtoon\.com/user/([^/]+)/(episode|series)/([^/]+)(?:/.*)?"

    directory_fmt = ("{category}", "{user_id}", "{parent_id} {parent_title}", "{episode_number:>04} {episode_id} {episode_title}")
    filename_fmt = "{page:>03}.{extension}"

    def __init__(self, match):
        Extractor.__init__(self, match)
        self.user_id = match.group(1)
        self.mode = match.group(2)
        self.content_id = match.group(3)
        # APIのベースURL
        self.api_base = "https://api.xtoon.com/api/v1"

    def items(self):
        self.log.debug("mode: %s", self.mode)
        if self.mode == "series":
            self.log.debug("Entering series mode")
        else:
            self.log.debug("Entering episode mode")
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

        # ページ一覧を取得
        pages_api = f"{self.api_base}/episodes/{self.content_id}/pages"
        try:
            pages_data = self.request(pages_api).json()
            self.log.debug("Pages data: %s", pages_data)
            self.log.info("API returned %d pages", len(pages_data))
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

            yield Message.Url, image_url, {"page": i, "extension": "jpg"}
            
        self.log.info("Finished processing episode: %s", self.content_id)

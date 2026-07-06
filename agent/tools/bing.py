#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import logging
import os
import time
from abc import ABC

import requests

from agent.tools.base import ToolBase, ToolMeta, ToolParamBase
from common.connection_utils import timeout


class BingParam(ToolParamBase):
    """
    Define the Bing component parameters.
    """

    def __init__(self):
        self.meta: ToolMeta = {
            "name": "bing_search",
            "description": "Search webpages or news with the Bing Search API.",
            "parameters": {
                "query": {
                    "type": "string",
                    "description": "The search keywords to execute with Bing.",
                    "default": "{sys.query}",
                    "required": True,
                },
                "channel": {
                    "type": "string",
                    "description": "Search channel. Use Webpages for general web search or News for news search.",
                    "enum": ["Webpages", "News"],
                    "default": "Webpages",
                    "required": False,
                },
            },
        }
        super().__init__()
        self.top_n = 10
        self.channel = "Webpages"
        self.api_key = ""
        self.country = "US"
        self.language = "en"

    def check(self):
        self.check_positive_integer(self.top_n, "Top N")
        self.check_valid_value(self.channel, "Bing channel", ["Webpages", "News"])

    def get_input_form(self) -> dict[str, dict]:
        return {
            "query": {
                "name": "Query",
                "type": "line",
            },
            "channel": {
                "name": "Channel",
                "type": "options",
                "value": "Webpages",
                "options": ["Webpages", "News"],
            },
        }


class Bing(ToolBase, ABC):
    component_name = "Bing"

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 12)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("Bing processing"):
            return

        query = kwargs.get("query")
        if not query:
            self.set_output("formalized_content", "")
            return ""

        api_key = (self._param.api_key or "").strip()
        if not api_key or api_key.startswith("YOUR_API_KEY"):
            msg = "Bing API key is required."
            self.set_output("_ERROR", msg)
            self.set_output("formalized_content", "")
            return msg

        channel = kwargs.get("channel") or self._param.channel
        endpoint = (
            "https://api.bing.microsoft.com/v7.0/news/search"
            if channel == "News"
            else "https://api.bing.microsoft.com/v7.0/search"
        )
        params = {
            "q": query,
            "count": self._param.top_n,
            "cc": self._param.country,
            "setLang": self._param.language,
            "textFormat": "Raw",
        }
        headers = {"Ocp-Apim-Subscription-Key": api_key}

        last_e = None
        for _ in range(self._param.max_retries + 1):
            if self.check_if_canceled("Bing processing"):
                return

            try:
                resp = requests.get(endpoint, params=params, headers=headers, timeout=10)
                resp.raise_for_status()
                data = resp.json()

                if self.check_if_canceled("Bing processing"):
                    return

                if channel == "News":
                    results = data.get("value", [])
                else:
                    results = data.get("webPages", {}).get("value", [])
                results = results[: self._param.top_n]

                self._retrieve_chunks(
                    results,
                    get_title=lambda r: r.get("name", ""),
                    get_url=lambda r: r.get("url", ""),
                    get_content=lambda r: r.get("snippet") or r.get("description", ""),
                )
                self.set_output("json", results)
                return self.output("formalized_content")
            except Exception as e:
                if self.check_if_canceled("Bing processing"):
                    return

                last_e = e
                logging.exception("Bing error: %s", e)
                time.sleep(self._param.delay_after_error)

        if last_e:
            self.set_output("_ERROR", str(last_e))
            return f"Bing error: {last_e}"

        assert False, self.output()

    def thoughts(self) -> str:
        return """
Keywords: {}
Looking for the most relevant articles.
        """.format(self.get_input().get("query", "-_-!"))

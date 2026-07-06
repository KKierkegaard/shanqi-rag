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
import json
import logging
import os
import re
import time
from abc import ABC

import requests

from agent.component.base import ComponentBase, ComponentParamBase
from common.connection_utils import timeout
from deepdoc.parser import HtmlParser


class InvokeParam(ComponentParamBase):
    """
    Define the Crawler component parameters.
    """

    def __init__(self):
        super().__init__()
        self.proxy = None
        self.headers = ""
        self.method = "get"
        self.variables = []
        self.url = ""
        self.timeout = 60
        self.clean_html = False
        self.datatype = "json"  # New parameter to determine data posting type
        self.outputs = {
            "result": {"value": "", "type": "string"},
            "json": {"value": {}, "type": "json"},
            "response": {"value": {}, "type": "json"},
            "status_code": {"value": 0, "type": "number"},
            "ok": {"value": False, "type": "boolean"},
            "headers": {"value": {}, "type": "json"},
        }

    def check(self):
        self.check_valid_value(self.method.lower(), "Type of content from the crawler", ["get", "post", "put"])
        self.check_empty(self.url, "End point URL")
        self.check_positive_integer(self.timeout, "Timeout time in second")
        self.check_boolean(self.clean_html, "Clean HTML")
        self.check_valid_value(self.datatype.lower(), "Data post type", ["json", "formdata"])  # Check for valid datapost value


class Invoke(ComponentBase, ABC):
    component_name = "Invoke"

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 10 * 60)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("Invoke processing"):
            return

        args = {}
        for para in self._param.variables:
            if para.get("value"):
                args[para["key"]] = para["value"]
            else:
                args[para["key"]] = self._canvas.get_variable_value(para["ref"])

        url = self._param.url.strip()

        def replace_variable(match):
            var_name = match.group(1)
            try:
                value = self._canvas.get_variable_value(var_name)
                return str(value or "")
            except Exception:
                return ""

        # {base_url} or {component_id@variable_name}
        url = re.sub(r"\{([a-zA-Z_][a-zA-Z0-9_.@-]*)\}", replace_variable, url)

        if url.find("http") != 0:
            url = "http://" + url

        method = self._param.method.lower()
        headers = self._load_headers()
        proxies = self._load_proxies()

        last_e = ""
        for _ in range(self._param.max_retries + 1):
            if self.check_if_canceled("Invoke processing"):
                return

            try:
                if method == "get":
                    response = requests.get(url=url, params=args, headers=headers, proxies=proxies, timeout=self._param.timeout)
                elif method == "put":
                    if self._param.datatype.lower() == "json":
                        response = requests.put(url=url, json=args, headers=headers, proxies=proxies, timeout=self._param.timeout)
                    else:
                        response = requests.put(url=url, data=args, headers=headers, proxies=proxies, timeout=self._param.timeout)
                elif method == "post":
                    if self._param.datatype.lower() == "json":
                        response = requests.post(url=url, json=args, headers=headers, proxies=proxies, timeout=self._param.timeout)
                    else:
                        response = requests.post(url=url, data=args, headers=headers, proxies=proxies, timeout=self._param.timeout)
                else:
                    raise ValueError(f"Unsupported HTTP method: {method}")

                self._set_response_outputs(response)
                return self.output("result")
            except Exception as e:
                if self.check_if_canceled("Invoke processing"):
                    return

                last_e = e
                logging.exception(f"Http request error: {e}")
                time.sleep(self._param.delay_after_error)

        if last_e:
            self.set_output("_ERROR", str(last_e))
            return f"Http request error: {last_e}"

        assert False, self.output()

    def _load_headers(self) -> dict:
        if not self._param.headers or not self._param.headers.strip():
            return {}

        headers = json.loads(self._param.headers)
        if not isinstance(headers, dict):
            raise ValueError("Headers must be a JSON object")
        return headers

    def _load_proxies(self):
        proxy = (self._param.proxy or "").strip()
        if not re.sub(r"https?:?/?/?", "", proxy):
            return None
        return {"http": proxy, "https": proxy}

    def _response_text(self, response: requests.Response) -> str:
        if self._param.clean_html:
            sections = HtmlParser()(None, response.content)
            return "\n".join(sections)
        return response.text

    def _parse_json_body(self, response: requests.Response, text: str):
        try:
            return response.json(), True
        except ValueError:
            pass

        if self._param.clean_html:
            return {"text": text}, False

        try:
            return json.loads(text), True
        except (TypeError, ValueError):
            return {"text": text}, False

    def _set_response_outputs(self, response: requests.Response):
        text = self._response_text(response)
        body, is_json = self._parse_json_body(response, text)
        headers = dict(response.headers)
        response_json = {
            "ok": response.ok,
            "status_code": response.status_code,
            "url": response.url,
            "headers": headers,
            "body": body,
            "text": text,
            "is_json": is_json,
            "elapsed_ms": int(response.elapsed.total_seconds() * 1000),
        }

        self.set_output("result", text)
        self.set_output("json", body)
        self.set_output("response", response_json)
        self.set_output("status_code", response.status_code)
        self.set_output("ok", response.ok)
        self.set_output("headers", headers)

    def thoughts(self) -> str:
        return "Waiting for the server respond..."

#
#  Copyright 2025 The InfiniFlow Authors. All Rights Reserved.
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

from __future__ import annotations

import re

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_EXACT_MESSAGES = {
    "success": "成功",
    "Error": "错误",
    "Unauthorized": "未授权",
    "Unauthorized!": "未授权！",
    "Tenant not found": "租户不存在",
    "Tenant not found!": "租户不存在！",
    "Tenant not found.": "租户不存在。",
    "No authorization.": "无权限访问。",
    "No authorization!": "无权限访问！",
    "No authorization": "无权限访问",
    "User isn't active, please activate first.": "用户未激活，请先激活。",
    "API-KEY is invalid!": "API Key 无效！",
    "API-KEY is invalid.": "API Key 无效。",
    "Authentication error: API key is invalid!": "认证失败：API Key 无效！",
    "`Authorization` can't be empty": "Authorization 不能为空",
    "Please check your authorization format.": "请检查授权格式。",
    "No file part!": "缺少文件。",
    "No selected file!": "未选择文件。",
    "No file selected!": "未选择文件。",
    "Folder not found!": "文件夹不存在！",
    "Folder not found.": "文件夹不存在。",
    "Parent folder not found!": "父文件夹不存在！",
    "Parent Folder Doesn't Exist!": "父文件夹不存在！",
    "Parent Folder not found!": "父文件夹不存在！",
    "Root folder not found!": "根文件夹不存在！",
    "File not found!": "文件不存在！",
    "File not found.": "文件不存在。",
    "File or Folder not found!": "文件或文件夹不存在！",
    "File or folder not found!": "文件或文件夹不存在！",
    "Document not found!": "文档不存在！",
    "Document not found.": "文档不存在。",
    "Documents not found": "文档不存在",
    "Knowledgebase not found!": "知识库不存在！",
    "Knowledge base not found!": "知识库不存在！",
    "Knowledge base not found.": "知识库不存在。",
    "Can't find this knowledgebase!": "找不到该知识库！",
    "Can't find this knowledgebase.": "找不到该知识库。",
    "Dataset not found!": "数据集不存在！",
    "Dataset not found.": "数据集不存在。",
    "Search App not found!": "搜索应用不存在！",
    "Dialog not found!": "对话不存在！",
    "Dialog not found": "对话不存在",
    "Conversation not found!": "会话不存在！",
    "Assistant message not found!": "助手消息不存在！",
    "User not found.": "用户不存在。",
    "Can't find this folder!": "找不到该文件夹！",
    "Can't find this Search App!": "找不到该搜索应用！",
    "Can't find this Connector!": "找不到该连接器！",
    "Can't not identify downloaded file": "无法识别下载的文件",
    "This type of file has not been supported yet!": "暂不支持此类文件！",
    "This type of file has not been supported yet.": "暂不支持此类文件。",
    "Only administrators can perform this operation.": "只有管理员可以执行此操作。",
    "Only administrators can access this page!": "只有管理员可以访问此页面！",
    "Only owner of conversation authorized for this operation.": "只有会话所有者可以执行此操作。",
    "No available embedding model. Please ask an administrator to distribute one.": "没有可用的嵌入模型，请联系管理员分配。",
    "No available chat model. Please ask an administrator to distribute one.": "没有可用的聊天模型，请联系管理员分配。",
    "No available users to add.": "没有可添加的用户。",
    "Please select users.": "请选择用户。",
    "Invalid url.": "URL 无效。",
    "Invalid URL.": "URL 无效。",
    "The URL format is invalid": "URL 格式无效",
    "Invalid email address": "邮箱地址无效",
    "Invalid email address:": "邮箱地址无效：",
    "Invalid thumbup value!": "点赞值无效！",
    "Invalid filter operation_status status conditions": "筛选条件无效",
    "No MCP servers provided.": "未提供 MCP 服务。",
    "No MCP server IDs provided.": "未提供 MCP 服务 ID。",
    "No MCP server ID provided.": "未提供 MCP 服务 ID。",
    "Unsupported MCP server type.": "不支持的 MCP 服务类型。",
    "Require provide tool name and arguments.": "请提供工具名称和参数。",
    "File name can't be empty.": "文件名不能为空。",
    "File name must be": "文件名长度不能超过",
    "Search name can't be empty.": "搜索名称不能为空。",
    "Search name must be string.": "搜索名称必须是字符串。",
    "Dataset name can't be empty.": "数据集名称不能为空。",
    "Dataset name must be string.": "数据集名称必须是字符串。",
    "Dialog name can't be empty.": "对话名称不能为空。",
    "Dialog name must be string.": "对话名称必须是字符串。",
    "Can not upload file because upload quota exceeded.": "上传数量已超限，无法继续上传。",
    "No chunks found": "未找到分块",
    "No chunk found! Check the chunk status please!": "未找到分块，请检查分块状态。",
    "Lack of \"KB ID\"": "缺少“知识库 ID”",
    "Lack of \"Document ID\"": "缺少“文档 ID”",
    "Lack of \"Pipeline log ID\"": "缺少“流水线日志 ID”",
    "No file part": "缺少文件",
    "No file selected": "未选择文件",
    "No selected file": "未选择文件",
    "Fail to new a dialog!": "创建对话失败！",
    "Fail to update a dialog!": "更新对话失败！",
    "Fail to update search": "更新搜索失败",
    "Fail to fetch updated search": "获取更新后的搜索失败",
    "Fail to decrypt password": "密码解密失败",
    "Email and password do not match!": "邮箱和密码不匹配！",
    "Only owner of knowledgebase authorized for this operation.": "只有知识库所有者可以执行此操作。",
    "Has no permission for this operation.": "没有执行此操作的权限。",
    "Permission error": "权限错误",
    "Operating error": "操作错误",
    "Invalid arguments": "参数无效",
    "Data missing": "数据缺失",
}

_ENTITY_REPLACEMENTS = [
    ("Knowledgebase", "知识库"),
    ("Knowledge base", "知识库"),
    ("Dataset", "数据集"),
    ("Dialog", "对话"),
    ("Conversation", "会话"),
    ("Assistant", "助手"),
    ("Tenant", "租户"),
    ("Document", "文档"),
    ("Folder", "文件夹"),
    ("File", "文件"),
    ("Search App", "搜索应用"),
    ("Search", "搜索"),
    ("Chunk", "分块"),
    ("MCP server", "MCP 服务"),
    ("MCP Server", "MCP 服务"),
    ("API key", "API Key"),
    ("API-KEY", "API Key"),
    ("Authorization", "授权"),
    ("Authentication", "认证"),
    ("Permission", "权限"),
    ("Model", "模型"),
    ("Server", "服务"),
    ("Token", "令牌"),
    ("Email", "邮箱"),
    ("Password", "密码"),
    ("URL", "URL"),
]

_REGEX_RULES = [
    (re.compile(r"^(.+?) not found[!.]?$", re.I), lambda m: f"未找到{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^can't find (.+)$", re.I), lambda m: f"找不到{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^cannot find (.+)$", re.I), lambda m: f"找不到{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^(.+?) can't be empty[!.]?$", re.I), lambda m: f"{_translate_phrase(m.group(1))}不能为空。"),
    (re.compile(r"^(.+?) is required[!.]?$", re.I), lambda m: f"必须提供{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^invalid (.+)$", re.I), lambda m: f"无效的{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^failed to (.+)$", re.I), lambda m: f"{_translate_action(m.group(1))}失败。"),
    (re.compile(r"^unable to (.+)$", re.I), lambda m: f"无法{_translate_action(m.group(1))}。"),
    (re.compile(r"^no available (.+)$", re.I), lambda m: f"没有可用的{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^only (.+?) can (.+)$", re.I), lambda m: f"只有{_translate_phrase(m.group(1))}可以{_translate_action(m.group(2))}。"),
    (re.compile(r"^please select (.+)$", re.I), lambda m: f"请选择{_translate_phrase(m.group(1))}。"),
    (re.compile(r"^(.+?) does not exist$", re.I), lambda m: f"{_translate_phrase(m.group(1))}不存在。"),
    (re.compile(r"^(.+?) does not exist\.$", re.I), lambda m: f"{_translate_phrase(m.group(1))}不存在。"),
    (re.compile(r"^(.+?) not authorized[!.]?$", re.I), lambda m: f"{_translate_phrase(m.group(1))}未授权。"),
    (re.compile(r"^([^:]+): (.+)$", re.I), lambda m: f"{_translate_phrase(m.group(1))}：{translate_error_message(m.group(2))}"),
]


def _has_cjk(text: str) -> bool:
    return bool(_CJK_RE.search(text))


def _translate_phrase(text: str) -> str:
    result = text.strip().strip("`'\"")
    for source, target in sorted(_ENTITY_REPLACEMENTS, key=lambda item: len(item[0]), reverse=True):
        result = re.sub(re.escape(source), target, result, flags=re.I)
    return result


def _translate_action(text: str) -> str:
    translated = _translate_phrase(text)
    translated = translated.replace(" to ", "")
    translated = translated.replace(" be ", " ")
    return translated


def translate_error_message(message) -> str:
    if message is None:
        return ""
    text = str(message).strip()
    if not text or _has_cjk(text):
        return text

    if text in _EXACT_MESSAGES:
        return _EXACT_MESSAGES[text]

    for prefix in ("'","\""):
        if text.startswith(prefix) and text.endswith(prefix):
            inner = text[1:-1].strip()
            if inner in _EXACT_MESSAGES:
                return _EXACT_MESSAGES[inner]

    for regex, repl in _REGEX_RULES:
        match = regex.match(text)
        if match:
            translated = repl(match)
            return translated if translated else text

    return _translate_phrase(text)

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
import logging
import os
import re
from typing import Any

from agent.component.base import ComponentBase, ComponentParamBase
from agent.component.llm import LLMParam
from api.db.services.llm_service import LLMBundle
from api.db.services.tenant_llm_service import TenantLLMService
from common.connection_utils import timeout


class KeywordExtractorParam(LLMParam):
    """
    关键词提取组件参数定义
    """
    def __init__(self):
        super().__init__()
        # 输入参数：原始问题
        self.query = "sys.query"  # 默认使用系统查询变量
        self.inputs = {
            "query": {
                "type": "str",
                "description": "需要提取关键词的问题"
            }
        }
        # 输出参数：关键词数组（用分号分隔的字符串）
        self.outputs = {
            "keywords": {
                "type": "str"
            }
        }
        # 组件描述
        self.description = "从用户问题中提取关键词，返回用分号分隔的关键词列表"
        # 自定义参数
        self.custom_prompt = ""  # 历史兼容字段；前端不展示，执行时固定使用内置提示词

    def check(self):
        """参数验证"""
        super().check()  # 调用父类验证（验证LLM相关参数）
        return True

    def get_input_form(self) -> dict[str, dict]:
        """定义前端表单"""
        return {
            "query": {
                "type": "line",
                "name": "Query"
            }
        }


class KeywordExtractor(ComponentBase):
    """
    关键词提取组件实现
    功能：从用户问题中提取关键词，返回用分号分隔的关键词列表
    """
    component_name = "KeywordExtractor"

    def __init__(self, canvas, component_id, param: KeywordExtractorParam):
        super().__init__(canvas, component_id, param)
        # 初始化LLM
        self.chat_mdl = LLMBundle(
            self._canvas.get_tenant_id(),
            TenantLLMService.llm_id2llm_type(self._param.llm_id),
            self._param.llm_id,
            max_retries=self._param.max_retries,
            retry_interval=self._param.delay_after_error
        )

    def get_input_elements(self) -> dict[str, Any]:
        """获取输入元素"""
        # 默认使用 sys.query，也可以从上游组件获取
        query = self._canvas.get_variable_value("sys.query") or ""
        return {
            "query": {
                "name": "待提取文本",
                "type": "string",
                "value": query
            }
        }

    def _get_default_prompt_template(self, language: str = "zh") -> str:
        """获取默认的关键词提取提示词模板"""
        return """你是企业工作流中的关键词提取组件。请从输入文本中提取最能代表语义、实体和业务意图的关键词。

提取规则：
1. 保留产品、系统、人员、组织、文档名、标准号、版本号、日期、批次、故障码、指标、数值、单位、流程节点等关键信息。
2. 去掉语气词、连接词、泛化词和无意义修饰词，例如“这个”“那个”“一下”“怎么弄”等。
3. 不编造输入中不存在的关键词，不扩写成句子。
4. 关键词数量控制在 3 到 8 个；文本很短时可以少于 3 个。
5. 只输出关键词，多个关键词用英文分号 ; 分隔，不要输出解释、标题、编号或 Markdown。

输入文本：
{original_query}

关键词："""

    def _detect_language(self, text: str) -> str:
        """检测文本语言"""
        if not text:
            return "zh"
        # 简单的语言检测：统计中文字符比例
        chinese_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
        total_chars = len(text.replace(' ', ''))
        if total_chars == 0:
            return "zh"
        chinese_ratio = chinese_chars / total_chars
        return "zh" if chinese_ratio > 0.3 else "en"

    def _clean_keywords(self, response: str) -> str:
        """清理和格式化关键词响应"""
        if not response:
            return ""
        
        # 首先移除 <think> 标签及其内容（模型的推理过程）
        # 移除所有 <think>...</think> 标签及其内容
        response = re.sub(r'<think>.*?</think>', '', response, flags=re.DOTALL | re.IGNORECASE)
        
        # 移除可能的引号
        response = response.strip().strip('"').strip("'")
        
        # 移除常见的LLM输出前缀和解释性文字
        prefixes_to_remove = [
            "关键词：",
            "Keywords:",
            "提取的关键词：",
            "Extracted keywords:",
            "关键词列表：",
            "Keyword list:",
            "最终的关键词应该是",
            "The keywords are:",
            "Keywords extracted:",
            "所以最终的关键词应该是",
            "The final keywords are:",
        ]
        for prefix in prefixes_to_remove:
            if prefix in response:
                # 找到前缀后的内容
                idx = response.find(prefix)
                if idx >= 0:
                    response = response[idx + len(prefix):].strip()
        
        # 移除可能的markdown格式
        response = re.sub(r'^```[\w]*\n?', '', response, flags=re.MULTILINE)
        response = re.sub(r'\n?```$', '', response, flags=re.MULTILINE)
        
        # 移除编号和列表标记（如 "1. keyword1; 2. keyword2"）
        response = re.sub(r'^\d+[\.\)]\s*', '', response, flags=re.MULTILINE)
        response = re.sub(r'^[-*•]\s*', '', response, flags=re.MULTILINE)
        
        # 如果包含分号，提取关键词部分
        if ';' in response:
            # 分割成分号分隔的部分
            parts = [p.strip() for p in response.split(';')]
            # 过滤掉明显是解释性文字的片段（包含常见解释词汇或过长）
            keywords_parts = []
            for p in parts:
                p = p.strip()
                # 跳过空字符串
                if not p:
                    continue
                # 跳过明显是解释的片段（包含解释性词汇或过长）
                if len(p) > 100 or any(word in p for word in [
                    '应该', '需要', '要求', '符合', '检查', '分析', '处理', '提取',
                    'should', 'need', 'require', 'check', 'analyze', 'process', 'extract',
                    '首先', '接下来', '然后', '最后', 'first', 'next', 'then', 'finally'
                ]):
                    continue
                keywords_parts.append(p)
            
            if keywords_parts:
                response = ';'.join(keywords_parts)
            else:
                # 如果过滤后为空，尝试使用所有较短的片段
                short_parts = [p for p in parts if len(p) < 50 and p.strip()]
                if short_parts:
                    response = ';'.join(short_parts)
        
        # 清理多余的分号
        response = re.sub(r';\s*;+', ';', response)  # 多个连续分号
        response = response.strip(';').strip()  # 首尾分号
        
        # 确保关键词之间用分号分隔
        # 如果包含换行符，替换为分号
        response = re.sub(r'[\n\r]+', ';', response)
        # 如果包含逗号，替换为分号
        response = re.sub(r',\s*', ';', response)
        
        # 移除所有标点符号和多余空格，只保留关键词和分号
        # 但保留中文字符、英文字母、数字和分号
        response = re.sub(r'[^\u4e00-\u9fff\w\s;]', '', response)
        # 将多个空格替换为单个空格，然后替换为分号
        response = re.sub(r'\s+', ' ', response)
        # 如果关键词之间有空格，替换为分号
        response = re.sub(r'\s+', ';', response)
        
        # 再次清理多余的分号
        response = re.sub(r';\s*;+', ';', response)
        response = response.strip(';').strip()
        
        return response.strip()

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 10 * 60)))
    def _invoke(self, **kwargs):
        """组件执行入口"""
        if self.check_if_canceled("Keyword extraction"):
            return

        # 获取输入问题
        # 优先从 kwargs 中获取（前端直接传入的参数）
        query = kwargs.get("query")
        if not query:
            # 从参数中获取（表单中设置的变量引用）
            query = getattr(self._param, "query", None)
        if not query:
            # 从 get_input 获取（可能来自上游组件或系统变量）
            query = self.get_input("query")
        if not query:
            # 尝试从系统变量获取
            query = self._canvas.get_variable_value("sys.query") or ""
        
        # 如果 query 是字符串且包含变量引用，需要解析
        if isinstance(query, str) and self._canvas.is_reff(query):
            query = self._canvas.get_variable_value(query) or ""
        
        if not query or (isinstance(query, str) and not query.strip()):
            error_msg = "Query is empty"
            self.set_output("_ERROR", error_msg)
            self.set_output("keywords", "")
            return error_msg

        query = str(query).strip()
        # 设置输入值以便后续使用
        self.set_input_value("query", query)

        template = self._get_default_prompt_template()

        # 构建提示词
        prompt = template.format(original_query=query)

        try:
            # 调用LLM进行关键词提取
            # 使用较低的temperature以获得更稳定的结果
            gen_conf = self._param.gen_conf()
            gen_conf["temperature"] = min(0.3, gen_conf.get("temperature", 0.1))
            gen_conf["max_tokens"] = min(200, gen_conf.get("max_tokens", 256))

            # 使用 chat_streamly 方法以支持只支持流式模式的模型
            response = ""
            for chunk in self.chat_mdl.chat_streamly(
                "",  # system prompt（空字符串，因为提示词已经包含在 user message 中）
                [{"role": "user", "content": prompt}],  # history：包含 user message
                gen_conf
            ):
                if isinstance(chunk, int):
                    # 如果是整数，表示 token 数量，忽略
                    continue
                response = chunk  # 每次更新为最新的完整响应
            
            if not response:
                raise Exception("Empty response from LLM")

            # 首先移除推理内容（<think> 标签）
            # 使用与 LLMBundle 相同的方法
            first_think_start = response.find("<think>")
            if first_think_start >= 0:
                last_think_end = response.rfind("</think>")
                if last_think_end > first_think_start:
                    # 只保留标签后的内容（最终答案）
                    response = response[last_think_end + len("</think>"):].strip()

            # 清理和格式化关键词
            keywords = self._clean_keywords(response)
            
            if not keywords:
                # 如果清理后为空，尝试从原始响应中提取
                # 移除所有非关键词字符，保留中文、英文、数字和分号
                keywords = re.sub(r'[^\u4e00-\u9fff\w\s;]', '', response).strip()
                # 将空格替换为分号
                keywords = re.sub(r'\s+', ';', keywords)
                keywords = keywords.strip(';').strip()

            if not keywords:
                keywords = query  # 如果提取失败，返回原问题作为关键词

            # 设置输出
            self.set_output("keywords", keywords)
            logging.info(f"Keywords extracted from '{query}': '{keywords}'")
            
            # 返回结果
            return keywords

        except Exception as e:
            logging.exception(f"Error in keyword extraction: {e}")
            error_msg = f"Keyword extraction failed: {str(e)}"
            self.set_output("_ERROR", error_msg)
            # 失败时返回原问题作为关键词
            self.set_output("keywords", query)
            return query

    def thoughts(self) -> str:
        """返回组件的思考过程描述"""
        query = self.get_input("query") or self._canvas.get_variable_value("sys.query") or ""
        if query:
            return f"正在从输入文本中提取关键词：'{query[:50]}{'...' if len(query) > 50 else ''}'"
        return "正在从输入文本中提取关键词..."

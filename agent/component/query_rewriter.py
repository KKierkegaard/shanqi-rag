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
import asyncio
import logging
import os
import re
from typing import Any

from agent.component.base import ComponentBase, ComponentParamBase
from agent.component.llm import LLMParam
from api.db.services.llm_service import LLMBundle
from api.db.services.tenant_llm_service import TenantLLMService
from common.connection_utils import timeout


class QueryRewriterParam(LLMParam):
    """
    问题改写组件参数定义
    """
    def __init__(self):
        super().__init__()
        # 输入参数：原始问题
        self.query = "sys.query"  # 默认使用系统查询变量
        self.inputs = {
            "query": {
                "type": "str",
                "description": "需要改写的问题"
            }
        }
        # 输出参数：改写后的问题
        self.outputs = {
            "rewritten_query": {
                "type": "str"
            }
        }
        # 组件描述
        self.description = "将用户问题改写为更适合检索和理解的优化版本"
        # 自定义参数
        self.rewrite_template = ""  # 历史兼容字段；前端不展示，执行时固定使用内置提示词
        self.max_length = 200  # 改写后问题的最大长度

    def check(self):
        """参数验证"""
        super().check()  # 调用父类验证（验证LLM相关参数）
        self.check_nonnegative_number(int(self.max_length), "[QueryRewriter] Max length")
        return True

    def get_input_form(self) -> dict[str, dict]:
        """定义前端表单"""
        return {
            "query": {
                "type": "line",
                "name": "Query"
            }
        }


class QueryRewriter(ComponentBase):
    """
    问题改写组件实现
    功能：将用户问题改写为更适合检索和理解的优化版本
    """
    component_name = "QueryRewriter"

    def __init__(self, canvas, component_id, param: QueryRewriterParam):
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
                "name": "待优化问题",
                "type": "string",
                "value": query
            }
        }

    def _get_default_prompt_template(self) -> str:
        """获取默认的改写提示词模板（中文）"""
        return """你是企业知识检索工作流中的问题优化组件。请把用户输入优化成更适合知识库检索、条件判断和后续回答生成的问题。

优化规则：
1. 必须保留原问题的核心意图、限制条件、实体名称、时间、数字、单位和业务对象。
2. 将口语化、指代不清或省略严重的表达改成清晰完整的业务问题。
3. 补足必要的检索关键词，但不要编造输入中没有的事实、结论或背景。
4. 如果原问题包含多个意图，合并为一句结构清晰的问题；不要拆成多条。
5. 输出长度控制在 {max_length} 字以内。
6. 只输出优化后的问题，不要输出解释、标题、编号、引号或 Markdown。

原问题：
{original_query}

优化后问题："""

    def _clean_response(self, response: str) -> str:
        """清理LLM响应，只保留最终结果"""
        if not response:
            return ""
        
        # 首先移除推理内容（<think> 和 <think> 标签）
        # 处理 <think> 标签
        first_think_start = response.find("<think>")
        if first_think_start >= 0:
            last_think_end = response.rfind("</think>")
            if last_think_end > first_think_start:
                # 只保留标签后的内容（最终答案）
                response = response[last_think_end + len("</think>"):].strip()
        
        # 处理 <think> 标签
        first_think_start = response.find("<think>")
        if first_think_start >= 0:
            last_think_end = response.rfind("</think>")
            if last_think_end > first_think_start:
                # 只保留标签后的内容（最终答案）
                response = response[last_think_end + len("</think>"):].strip()
        
        # 移除可能的引号
        response = response.strip().strip('"').strip("'")
        
        # 移除常见的LLM输出前缀和解释性文字
        prefixes_to_remove = [
            "改写后的问题：",
            "Rewritten question:",
            "优化后的问题：",
            "Optimized question:",
            "改写结果：",
            "Rewriting result:",
            "所以改写后的问题是",
            "The rewritten question is:",
            "最终改写后的问题是",
            "The final rewritten question is:",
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
        
        # 移除解释性文字（如果包含"因为"、"所以"等词汇，只保留后面的内容）
        explanation_markers = [
            "因为", "所以", "因此", "原因是", "由于",
            "because", "so", "therefore", "the reason is", "due to"
        ]
        for marker in explanation_markers:
            if marker in response:
                # 找到标记后的内容
                idx = response.find(marker)
                if idx >= 0:
                    # 检查标记后是否有冒号或换行，如果有，取后面的内容
                    after_marker = response[idx + len(marker):].strip()
                    if ':' in after_marker or '\n' in after_marker:
                        # 如果标记后是解释，尝试找到实际答案
                        # 通常答案在最后，或者用引号包围
                        if '"' in response:
                            # 提取引号中的内容
                            quoted = re.findall(r'"([^"]+)"', response)
                            if quoted:
                                response = quoted[-1]
                                break
        
        # 移除所有多余的空格和换行
        response = re.sub(r'\s+', ' ', response)
        response = response.strip()
        
        return response.strip()

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 10 * 60)))
    def _invoke(self, **kwargs):
        """组件执行入口"""
        if self.check_if_canceled("Query rewriting"):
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
            self.set_output("rewritten_query", "")
            return error_msg

        query = str(query).strip()
        # 设置输入值以便后续使用
        self.set_input_value("query", query)

        template = self._get_default_prompt_template()

        # 构建提示词
        prompt = template.format(
            original_query=query,
            max_length=self._param.max_length
        )

        try:
            # 调用LLM进行改写
            # 使用较低的temperature以获得更稳定的结果
            gen_conf = self._param.gen_conf()
            gen_conf["temperature"] = min(0.3, gen_conf.get("temperature", 0.1))
            gen_conf["max_tokens"] = min(
                int(self._param.max_length * 2),
                gen_conf.get("max_tokens", 256)
            )

            # 使用 chat_streamly 方法以支持只支持流式模式的模型
            # 第一个参数是 system prompt，第二个参数是 history（消息列表）
            # prompt 应该作为 user message 放在 history 中
            # chat_streamly 返回一个生成器，需要收集所有响应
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

            # 首先移除推理内容（<think> 和 <think> 标签）
            # 处理 <think> 标签
            first_think_start = response.find("<think>")
            if first_think_start >= 0:
                last_think_end = response.rfind("</think>")
                if last_think_end > first_think_start:
                    # 只保留标签后的内容（最终答案）
                    response = response[last_think_end + len("</think>"):].strip()
            
            # 处理 <think> 标签
            first_think_start = response.find("<think>")
            if first_think_start >= 0:
                last_think_end = response.rfind("</think>")
                if last_think_end > first_think_start:
                    # 只保留标签后的内容（最终答案）
                    response = response[last_think_end + len("</think>"):].strip()

            # 清理响应
            rewritten_query = self._clean_response(response)

            # 长度限制
            if len(rewritten_query) > self._param.max_length:
                # 在单词边界处截断
                truncated = rewritten_query[:self._param.max_length]
                last_space = truncated.rfind(' ')
                if last_space > self._param.max_length * 0.8:  # 如果截断点不太靠前
                    rewritten_query = truncated[:last_space]
                else:
                    rewritten_query = truncated

            if not rewritten_query:
                rewritten_query = query  # 如果改写失败，返回原问题

            # 设置输出
            self.set_output("rewritten_query", rewritten_query)
            logging.info(f"Query rewritten: '{query}' -> '{rewritten_query}'")
            
            # 返回结果
            return rewritten_query

        except Exception as e:
            logging.exception(f"Error in query rewriting: {e}")
            error_msg = f"Query rewriting failed: {str(e)}"
            self.set_output("_ERROR", error_msg)
            # 失败时返回原问题
            self.set_output("rewritten_query", query)
            return query

    def thoughts(self) -> str:
        """返回组件的思考过程描述"""
        query = self.get_input("query") or self._canvas.get_variable_value("sys.query") or ""
        if query:
            return f"正在优化问题以便后续检索：'{query[:50]}{'...' if len(query) > 50 else ''}'"
        return "正在优化问题以便后续检索..."

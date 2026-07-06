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
import re
from abc import ABC
from agent.tools.base import ToolParamBase, ToolMeta, ToolBase
from api.db.services.llm_service import LLMBundle, LLMType
from common.connection_utils import timeout


class CalculatorParam(ToolParamBase):
    """
    Define the Calculator component parameters.
    """

    def __init__(self):
        self.meta: ToolMeta = {
            "name": "calculator",
            "description": "数值计算工具，用大模型解析自然语言计算题，输出计算过程和最终答案。",
            "parameters": {
                "query": {
                    "type": "string",
                    "description": "需要计算的数学表达式、业务计算题或自然语言数值问题。",
                    "default": "{sys.query}",
                    "required": True
                }
            }
        }
        super().__init__()
        self.query = "sys.query"  # 默认使用系统查询变量
        self.llm_id = ""  # LLM模型ID
        # 定义输出字段
        self.outputs = {
            "detailed_process": {"value": "", "type": "string"},
            "final_answer": {"value": "", "type": "string"}
        }

    def check(self):
        self.check_empty(self.llm_id, "[Calculator] LLM ID")

    def get_input_form(self) -> dict[str, dict]:
        return {
            "query": {
                "name": "计算问题",
                "type": "line"
            }
        }


class Calculator(ToolBase, ABC):
    component_name = "Calculator"

    def __init__(self, canvas, component_id, param: CalculatorParam):
        super().__init__(canvas, component_id, param)
        # 初始化LLM，使用用户选择的LLM模型
        from api.db.services.tenant_llm_service import TenantLLMService
        self.chat_mdl = LLMBundle(
            self._canvas.get_tenant_id(),
            TenantLLMService.llm_id2llm_type(self._param.llm_id),
            self._param.llm_id,
            max_retries=self._param.max_retries,
            retry_interval=self._param.delay_after_error
        )

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 60)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("Calculator processing"):
            return

        query = kwargs.get("query")
        if not query:
            # 从参数中获取（表单中设置的变量引用）
            query = getattr(self._param, "query", None)
        if not query:
            query = self.get_input("query")
        if not query:
            query = self._canvas.get_variable_value("sys.query") or ""

        # 如果 query 是字符串且包含变量引用，需要解析
        if isinstance(query, str) and self._canvas.is_reff(query):
            query = self._canvas.get_variable_value(query) or ""

        if not query or (isinstance(query, str) and not query.strip()):
            error_msg = "计算问题为空"
            self.set_output("_ERROR", error_msg)
            self.set_output("detailed_process", "")
            self.set_output("final_answer", "")
            return error_msg

        query = str(query).strip()
        self.set_input_value("query", query)

        try:
            # 第一次调用LLM：获取详细计算过程和答案
            detailed_process, first_answer = self._first_calculation(query)
            
            if self.check_if_canceled("Calculator processing"):
                return

            # 第二次调用LLM：根据第一次的结果验证并得到最终答案
            final_answer = self._second_verification(query, detailed_process, first_answer)
            
            if self.check_if_canceled("Calculator processing"):
                return

            # 设置输出
            self.set_output("detailed_process", detailed_process)
            self.set_output("final_answer", final_answer)
            
            # 格式化返回结果，供 Agent 使用
            result = f"""计算过程：
{detailed_process}

最终答案：{final_answer}"""
            
            logging.info(f"Calculator: query='{query}', detailed_process='{detailed_process[:100] if len(detailed_process) > 100 else detailed_process}...', final_answer='{final_answer}'")
            
            return result

        except Exception as e:
            logging.exception(f"Error in calculator: {e}")
            error_msg = f"计算失败：{str(e)}"
            self.set_output("_ERROR", error_msg)
            self.set_output("detailed_process", "")
            self.set_output("final_answer", "")
            return error_msg

    def _first_calculation(self, query: str) -> tuple[str, str]:
        """
        第一次调用LLM：获取详细计算过程和答案
        
        Returns:
            tuple: (详细过程, 答案)
        """
        # 构建提示词
        prompt = f"""你是严谨的数值计算组件。请解析并计算下面的问题，输出可复核的计算过程和明确答案。

问题：{query}

要求：
1. 明确列出已知条件、公式或计算方法。
2. 分步骤计算，避免跳步；涉及百分比、汇率、税率、折扣、单位换算时要写清楚。
3. 不要编造题目中没有给出的数据；缺少关键数据时说明无法精确计算。
4. 最终答案必须单独给出；如果问题涉及单位，请保留单位。

请按照以下格式输出：
计算过程：
[详细的计算步骤]

最终答案：[答案]
"""

        # 生成配置
        gen_conf = {
            "temperature": 0.1,
            "max_tokens": 2000,
        }

        # 调用LLM
        response = ""
        for chunk in self.chat_mdl.chat_streamly(
            "",  # system prompt
            [{"role": "user", "content": prompt}],
            gen_conf
        ):
            if isinstance(chunk, int):
                continue
            response = chunk

        if not response:
            raise Exception("Empty response from LLM in first calculation")

        # 解析响应，提取详细过程和答案
        detailed_process, answer = self._parse_first_response(response)
        
        return detailed_process, answer

    def _second_verification(self, query: str, detailed_process: str, first_answer: str) -> str:
        """
        第二次调用LLM：根据第一次的结果验证并得到最终答案
        
        Args:
            query: 原始问题
            detailed_process: 第一次计算的详细过程
            first_answer: 第一次计算的答案
            
        Returns:
            str: 最终答案
        """
        # 构建提示词
        prompt = f"""你是计算校验组件。请根据原题和第一次计算结果进行复核，只输出最终确认答案。

原始问题：{query}

第一次计算的详细过程：
{detailed_process}

第一次计算的答案：{first_answer}

要求：
1. 检查公式、单位、四则运算、百分比和取整是否正确。
2. 如果第一次计算错误，以正确结果为准。
3. 只输出最终答案，不要输出解释过程。

请直接输出最终答案（如果答案有单位，请包含单位）："""

        # 生成配置
        gen_conf = {
            "temperature": 0.1,
            "max_tokens": 500,
        }

        # 调用LLM
        response = ""
        for chunk in self.chat_mdl.chat_streamly(
            "",  # system prompt
            [{"role": "user", "content": prompt}],
            gen_conf
        ):
            if isinstance(chunk, int):
                continue
            response = chunk

        if not response:
            raise Exception("Empty response from LLM in second verification")

        # 清理响应，只保留答案
        final_answer = self._clean_final_answer(response)
        
        return final_answer

    def _parse_first_response(self, response: str) -> tuple[str, str]:
        """
        解析第一次LLM响应的详细过程和答案
        
        Args:
            response: LLM的原始响应
            
        Returns:
            tuple: (详细过程, 答案)
        """
        # 移除推理标签
        response = self._remove_reasoning_tags(response)
        
        # 尝试提取"计算过程"和"最终答案"
        detailed_process = ""
        answer = ""
        
        # 查找"计算过程："或"计算过程："
        process_patterns = [
            r"计算过程[：:]\s*(.*?)(?=最终答案|答案|$)",
            r"计算步骤[：:]\s*(.*?)(?=最终答案|答案|$)",
            r"详细过程[：:]\s*(.*?)(?=最终答案|答案|$)",
        ]
        
        for pattern in process_patterns:
            match = re.search(pattern, response, re.DOTALL | re.IGNORECASE)
            if match:
                detailed_process = match.group(1).strip()
                break
        
        # 如果没有找到，使用整个响应作为详细过程
        if not detailed_process:
            detailed_process = response.strip()
        
        # 查找"最终答案："或"答案："
        answer_patterns = [
            r"最终答案[：:]\s*(.+?)(?:\n|$)",
            r"答案[：:]\s*(.+?)(?:\n|$)",
            r"Final answer[：:]\s*(.+?)(?:\n|$)",
            r"Answer[：:]\s*(.+?)(?:\n|$)",
        ]
        
        for pattern in answer_patterns:
            match = re.search(pattern, response, re.IGNORECASE)
            if match:
                answer = match.group(1).strip()
                break
        
        # 如果没有找到答案，尝试从响应末尾提取
        if not answer:
            # 移除markdown格式
            clean_response = re.sub(r'```[\w]*\n?', '', response)
            clean_response = re.sub(r'\n?```', '', clean_response)
            # 取最后一行作为答案
            lines = [line.strip() for line in clean_response.split('\n') if line.strip()]
            if lines:
                answer = lines[-1]
        
        # 如果还是没有答案，使用详细过程的最后一部分
        if not answer:
            lines = [line.strip() for line in detailed_process.split('\n') if line.strip()]
            if lines:
                answer = lines[-1]
        
        # 清理答案
        answer = answer.strip().strip('"').strip("'").strip('。').strip('.')
        
        return detailed_process, answer

    def _clean_final_answer(self, response: str) -> str:
        """
        清理最终答案，只保留答案本身
        
        Args:
            response: LLM的原始响应
            
        Returns:
            str: 清理后的答案
        """
        # 移除推理标签
        response = self._remove_reasoning_tags(response)
        
        # 移除可能的引号
        response = response.strip().strip('"').strip("'")
        
        # 移除常见的前缀
        prefixes_to_remove = [
            "最终答案：",
            "最终答案:",
            "答案：",
            "答案:",
            "Final answer:",
            "Answer:",
            "所以答案是",
            "因此答案是",
            "The answer is:",
        ]
        
        for prefix in prefixes_to_remove:
            if response.startswith(prefix):
                response = response[len(prefix):].strip()
            elif prefix in response:
                idx = response.find(prefix)
                if idx >= 0:
                    response = response[idx + len(prefix):].strip()
        
        # 移除markdown格式
        response = re.sub(r'^```[\w]*\n?', '', response, flags=re.MULTILINE)
        response = re.sub(r'\n?```$', '', response, flags=re.MULTILINE)
        
        # 移除解释性文字
        explanation_markers = [
            "因为", "所以", "因此", "原因是", "由于",
            "because", "so", "therefore", "the reason is", "due to"
        ]
        
        for marker in explanation_markers:
            if marker in response:
                idx = response.find(marker)
                if idx >= 0:
                    # 尝试提取引号中的内容
                    quoted = re.findall(r'["""]([^"""]+)["""]', response)
                    if quoted:
                        response = quoted[-1]
                        break
                    # 或者提取最后一个句号后的内容
                    last_period = response.rfind('。')
                    if last_period > idx:
                        response = response[last_period + 1:].strip()
                        break
        
        # 移除多余的空格和换行
        response = re.sub(r'\s+', ' ', response)
        response = response.strip().strip('。').strip('.')
        
        return response.strip()

    def _remove_reasoning_tags(self, text: str) -> str:
        """
        移除推理标签（<think> 和 <think> 标签）
        
        Args:
            text: 原始文本
            
        Returns:
            str: 移除标签后的文本
        """
        # 处理 <think> 标签
        first_think_start = text.find("<think>")
        if first_think_start >= 0:
            last_think_end = text.rfind("</think>")
            if last_think_end > first_think_start:
                text = text[last_think_end + len("</think>"):].strip()
        
        # 处理 <think> 标签
        first_think_start = text.find("<think>")
        if first_think_start >= 0:
            last_think_end = text.rfind("</think>")
            if last_think_end > first_think_start:
                text = text[last_think_end + len("</think>"):].strip()
        
        return text

    def thoughts(self) -> str:
        return f"""
计算问题：{self.get_input().get("query", "-_-!")}
正在分步骤计算并复核最终答案。
        """

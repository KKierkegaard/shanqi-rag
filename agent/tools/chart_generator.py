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
import html
import json
import logging
import math
import os
import re
from abc import ABC
from typing import Any

from agent.tools.base import ToolBase, ToolMeta, ToolParamBase
from api.db.services.file_service import FileService
from api.db.services.llm_service import LLMBundle
from api.db.services.tenant_llm_service import TenantLLMService
from common.connection_utils import timeout
from common.misc_utils import get_uuid


class ChartGeneratorParam(ToolParamBase):
    """
    根据自然语言中的结构化数据生成可下载图表。
    """

    def __init__(self):
        self.meta: ToolMeta = {
            "name": "chart_generator",
            "description": (
                "根据自然语言中的明确数据生成柱状图、折线图或饼图。"
                "如果输入缺少可绘图数据，则返回无法生成的原因。"
            ),
            "parameters": {
                "query": {
                    "type": "string",
                    "description": "包含图表类型、标题、分类和值的自然语言绘图需求。",
                    "default": "{sys.query}",
                    "required": True,
                }
            },
        }
        super().__init__()
        self.query = "{sys.query}"
        self.llm_id = ""
        self.outputs = {
            "download_url": {"value": "", "type": "string"},
            "file_url": {"value": "", "type": "string"},
            "image_url": {"value": "", "type": "string"},
        }

    def check(self):
        self.check_empty(self.llm_id, "[ChartGenerator] LLM")

    def get_input_form(self) -> dict[str, dict]:
        return {
            "query": {
                "name": "图表需求",
                "type": "line",
            }
        }


class ChartGenerator(ToolBase, ABC):
    component_name = "ChartGenerator"

    def __init__(self, canvas, component_id, param: ChartGeneratorParam):
        super().__init__(canvas, component_id, param)
        self.chat_mdl = LLMBundle(
            self._canvas.get_tenant_id(),
            TenantLLMService.llm_id2llm_type(self._param.llm_id),
            self._param.llm_id,
            max_retries=self._param.max_retries,
            retry_interval=self._param.delay_after_error,
        )

    @timeout(int(os.environ.get("COMPONENT_EXEC_TIMEOUT", 180)))
    def _invoke(self, **kwargs):
        if self.check_if_canceled("Chart generation"):
            return

        self._normalize_public_outputs()

        query = kwargs.get("query") or getattr(self._param, "query", "") or self.get_input("query")
        if isinstance(query, str) and self._canvas.is_reff(query):
            query = self._canvas.get_variable_value(query)
        if not query or not str(query).strip():
            return self._fail("图表生成条件不足：缺少图表需求或数据。")

        spec = self._build_chart_spec(str(query).strip())
        spec = self._normalize_spec(spec)
        if not spec.get("can_generate"):
            return self._fail(spec.get("reason") or "图表生成条件不足：缺少可用于绘图的数据。")

        rows = spec.get("rows") or []
        columns = spec.get("columns") or []
        chart_type = str(spec.get("chart_type") or "bar").lower()
        title = str(spec.get("title") or "生成图表")

        if chart_type not in {"bar", "line", "pie"}:
            chart_type = "bar"
        if len(rows) == 0 or len(columns) < 2:
            return self._fail("图表生成条件不足：至少需要两列数据和一行数据。")

        svg_content = self._to_svg(title, chart_type, columns, rows)
        image_url = self._save_image(svg_content)

        self._set_download_outputs(image_url)

        logging.info("图表绘制已生成 %s 图表，数据行数：%d", chart_type, len(rows))
        return f"图表已生成，download_url={image_url}"

    def _build_chart_spec(self, query: str) -> dict[str, Any]:
        prompt = f"""
你是工作流中的图表规划组件。请判断用户输入是否包含足够明确的数据来生成图表，并把数据规范化为图表规格。

只能返回合法 JSON，不要输出解释、Markdown 或多余文字。JSON 结构如下：
{{
  "can_generate": true,
  "reason": "",
  "chart_type": "bar | line | pie",
  "title": "short title",
  "columns": ["category", "value"],
  "rows": [
    {{"category": "A", "value": 10}}
  ]
}}

规则：
1. 输入没有明确分类、指标或数值时，can_generate 必须为 false。
2. 不允许编造业务数据，只能整理用户已经提供的数据。
3. chart_type 只能选择 bar、line、pie；没有明确要求时优先使用 bar。
4. columns 是列名数组，rows 中每个对象必须严格使用 columns 里的列名。
5. 数值保持为数字类型，不要带单位字符串；单位可体现在 title 或列名里。
6. reason 用中文说明无法生成的原因；可以生成时 reason 为空字符串。

用户输入：
{query}
"""
        response = ""
        for chunk in self.chat_mdl.chat_streamly(
            "",
            [{"role": "user", "content": prompt}],
            {"temperature": 0.1, "max_tokens": 2000},
        ):
            if isinstance(chunk, int):
                continue
            response = chunk
        return self._parse_json(response)

    def _parse_json(self, text: str) -> dict[str, Any]:
        text = (text or "").strip()
        if not text:
            return {"can_generate": False, "reason": "模型没有返回图表规格。"}

        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()
        try:
            return json.loads(text)
        except Exception:
            match = re.search(r"\{.*\}", text, flags=re.DOTALL)
            if match:
                try:
                    return json.loads(match.group(0))
                except Exception:
                    pass
        return {"can_generate": False, "reason": "模型未返回有效的 JSON 图表规格。"}

    def _normalize_spec(self, spec: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(spec, dict):
            return {"can_generate": False, "reason": "图表规格格式错误。"}
        if not spec.get("can_generate"):
            return {"can_generate": False, "reason": spec.get("reason") or "缺少生成图表所需的数据。"}

        rows = spec.get("rows")
        columns = spec.get("columns")
        if not isinstance(rows, list) or not rows:
            return {"can_generate": False, "reason": "缺少表格行数据。"}

        if not isinstance(columns, list) or not columns:
            if isinstance(rows[0], dict):
                columns = list(rows[0].keys())
            else:
                return {"can_generate": False, "reason": "缺少表格列定义。"}

        columns = [str(col).strip() for col in columns if str(col).strip()]
        normalized_rows = []
        for row in rows[:200]:
            if isinstance(row, dict):
                normalized_rows.append({col: row.get(col, "") for col in columns})
            elif isinstance(row, list):
                normalized_rows.append({col: row[idx] if idx < len(row) else "" for idx, col in enumerate(columns)})

        if not normalized_rows or len(columns) < 2:
            return {"can_generate": False, "reason": "至少需要两列有效数据。"}

        spec["columns"] = columns
        spec["rows"] = normalized_rows
        return spec

    def _save_image(self, svg_content: str) -> str:
        tenant_id = self._canvas.get_tenant_id()
        svg_id = f"chart_generator/{get_uuid()}.svg"
        FileService.put_blob(tenant_id, svg_id, svg_content.encode("utf-8"))
        return self._download_url(svg_id, tenant_id)

    def _download_url(self, file_id: str, tenant_id: str) -> str:
        return f"/v1/canvas/download?id={file_id}&created_by={tenant_id}&download=1"

    def _set_download_outputs(self, url: str) -> None:
        self.set_output("download_url", url)
        self.set_output("file_url", url)
        self.set_output("image_url", url)

    def _pick_axes(self, columns: list[str], rows: list[dict[str, Any]]) -> tuple[str, str]:
        numeric_cols = []
        for col in columns:
            values = [self._to_float(row.get(col)) for row in rows]
            if any(value is not None for value in values):
                numeric_cols.append(col)
        y_col = numeric_cols[0] if numeric_cols else columns[-1]
        x_col = next((col for col in columns if col != y_col), columns[0])
        return x_col, y_col

    def _to_svg(self, title: str, chart_type: str, columns: list[str], rows: list[dict[str, Any]]) -> str:
        x_col, y_col = self._pick_axes(columns, rows)
        labels = [str(row.get(x_col, ""))[:32] for row in rows[:30]]
        values = [self._to_float(row.get(y_col)) or 0.0 for row in rows[:30]]
        if chart_type == "pie":
            return self._pie_svg(title, labels, values)
        if chart_type == "line":
            return self._line_svg(title, labels, values, y_col)
        return self._bar_svg(title, labels, values, y_col)

    def _bar_svg(self, title: str, labels: list[str], values: list[float], y_label: str) -> str:
        width, height = 960, 560
        left, right, top, bottom = 72, 32, 70, 105
        plot_w, plot_h = width - left - right, height - top - bottom
        max_value = max(values) if values else 1
        max_value = max_value if max_value > 0 else 1
        bar_gap = 10
        bar_w = max((plot_w - bar_gap * max(len(values) - 1, 0)) / max(len(values), 1), 8)
        colors = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2"]
        bars = []
        for idx, value in enumerate(values):
            h = plot_h * value / max_value
            x = left + idx * (bar_w + bar_gap)
            y = top + plot_h - h
            bars.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="{colors[idx % len(colors)]}" rx="3" />'
            )
            bars.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - 62}" text-anchor="middle" font-size="11">{html.escape(labels[idx])}</text>')
        return self._svg_shell(title, width, height, left, top, plot_w, plot_h, y_label, "\n".join(bars))

    def _line_svg(self, title: str, labels: list[str], values: list[float], y_label: str) -> str:
        width, height = 960, 560
        left, right, top, bottom = 72, 32, 70, 105
        plot_w, plot_h = width - left - right, height - top - bottom
        max_value = max(values) if values else 1
        max_value = max_value if max_value > 0 else 1
        step = plot_w / max(len(values) - 1, 1)
        points = []
        dots = []
        for idx, value in enumerate(values):
            x = left + idx * step
            y = top + plot_h - plot_h * value / max_value
            points.append(f"{x:.1f},{y:.1f}")
            dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="#2563eb" />')
            dots.append(f'<text x="{x:.1f}" y="{height - 62}" text-anchor="middle" font-size="11">{html.escape(labels[idx])}</text>')
        shape = f'<polyline fill="none" stroke="#2563eb" stroke-width="3" points="{" ".join(points)}" />\n' + "\n".join(dots)
        return self._svg_shell(title, width, height, left, top, plot_w, plot_h, y_label, shape)

    def _pie_svg(self, title: str, labels: list[str], values: list[float]) -> str:
        width, height = 900, 560
        cx, cy, r = 300, 290, 170
        total = sum(value for value in values if value > 0)
        if total <= 0:
            return self._bar_svg(title, labels, values, "value")
        colors = ["#2563eb", "#059669", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#be123c", "#4d7c0f"]
        start = -math.pi / 2
        parts = [f'<text x="32" y="42" font-size="24" font-weight="700">{html.escape(title)}</text>']
        legend = []
        for idx, value in enumerate(values):
            if value <= 0:
                continue
            angle = (value / total) * math.tau
            end = start + angle
            x1, y1 = cx + r * math.cos(start), cy + r * math.sin(start)
            x2, y2 = cx + r * math.cos(end), cy + r * math.sin(end)
            large_arc = 1 if angle > math.pi else 0
            color = colors[idx % len(colors)]
            parts.append(
                f'<path d="M {cx} {cy} L {x1:.1f} {y1:.1f} A {r} {r} 0 {large_arc} 1 {x2:.1f} {y2:.1f} Z" fill="{color}" />'
            )
            legend.append(
                f'<rect x="560" y="{120 + idx * 28}" width="14" height="14" fill="{color}" />'
                f'<text x="584" y="{132 + idx * 28}" font-size="14">{html.escape(labels[idx])}: {value:g}</text>'
            )
            start = end
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">\n' + "\n".join(parts + legend) + "\n</svg>"

    def _svg_shell(self, title: str, width: int, height: int, left: int, top: int, plot_w: int, plot_h: int, y_label: str, body: str) -> str:
        grid = []
        for i in range(6):
            y = top + plot_h * i / 5
            grid.append(f'<line x1="{left}" y1="{y:.1f}" x2="{left + plot_w}" y2="{y:.1f}" stroke="#e5e7eb" />')
        return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
<rect width="100%" height="100%" fill="#ffffff" />
<text x="32" y="42" font-size="24" font-weight="700">{html.escape(title)}</text>
<text x="24" y="{top + 16}" font-size="13" fill="#4b5563">{html.escape(y_label)}</text>
{''.join(grid)}
<line x1="{left}" y1="{top}" x2="{left}" y2="{top + plot_h}" stroke="#111827" />
<line x1="{left}" y1="{top + plot_h}" x2="{left + plot_w}" y2="{top + plot_h}" stroke="#111827" />
{body}
</svg>'''

    def _to_float(self, value: Any) -> float | None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
        text = str(value).strip().replace(",", "")
        match = re.search(r"-?\d+(?:\.\d+)?", text)
        if not match:
            return None
        try:
            return float(match.group(0))
        except Exception:
            return None

    def _fail(self, reason: str) -> str:
        self._set_download_outputs("")
        self.set_output("_ERROR", reason)
        return reason

    def _normalize_public_outputs(self):
        system_outputs = {
            k: v for k, v in self._param.outputs.items() if k.startswith("_") and k != "_ERROR"
        }
        system_outputs["download_url"] = {"value": "", "type": "string"}
        system_outputs["file_url"] = {"value": "", "type": "string"}
        system_outputs["image_url"] = {"value": "", "type": "string"}
        self._param.outputs = system_outputs

    def thoughts(self) -> str:
        return "正在检查输入数据是否足够，并生成图表下载地址。"

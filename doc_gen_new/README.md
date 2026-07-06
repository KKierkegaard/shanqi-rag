# Flask 文档生成 Demo（改进版）

## 这版改了什么
- `app.py` 不再写死绝对路径，默认直接以 `app.py` 所在目录作为项目根目录。
- 模板预览和结果预览不再一直占据右侧，而是通过“查看模板 / 查看结果”按钮弹窗展示。
- UI 做了重新排版，按钮、状态区和日志区更清晰。

## 推荐目录
把 `app.py`、`templates/`、`static/` 放在你的 `doc_gen` 根目录下：

```text
/data/doc_gen/
├── app.py
├── requirements.txt
├── templates/
├── static/
├── runtime/
├── a1/
├── a2-1/
├── a2-2/
└── a2-3/
```

## 路径规则
默认情况下：
- `DOC_GEN_ROOT = app.py 所在目录`
- 所以只要 `a1/`、`a2-1/`、`a2-2/`、`a2-3/` 跟 `app.py` 同级即可。

如果你确实想单独指定根目录，也可以临时设置环境变量：

```bash
export DOC_GEN_ROOT=/your/doc_gen/path
python app.py
```

## Python 解释器
默认使用：

```bash
python
```

如果你要强制走某个虚拟环境，可以设置：

```bash
export DOC_GEN_PYTHON=/path/to/venv/bin/python
python app.py
```

## 运行
```bash
pip install -r requirements.txt
python app.py
```

## 依赖
服务器要有 LibreOffice：

```bash
apt install libreoffice
```

用于把 docx / pptx 转成 pdf 预览。

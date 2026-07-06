---
sidebar_position: -10
slug: /configure_knowledge_base
---

# Configure dataset

Most of RAGFlow's chat assistants and Agents are based on datasets. Each of RAGFlow's datasets serves as a knowledge source, *parsing* files uploaded from your local machine and file references generated in **File Management** into the real 'knowledge' for future AI chats. This guide demonstrates some basic usages of the dataset feature, covering the following topics:

- Create a dataset
- Configure a dataset
- Search for a dataset
- Delete a dataset

## Create dataset

With multiple datasets, you can build more flexible, diversified question answering. To create your first dataset:

![create dataset](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/create_knowledge_base.jpg)

_Each time a dataset is created, a folder with the same name is generated in the **root/.knowledgebase** directory._

## Configure dataset

The following screenshot shows the configuration page of a dataset. A proper configuration of your dataset is crucial for future AI chats. For example, choosing the wrong embedding model or chunking method would cause unexpected semantic loss or mismatched answers in chats. 

![dataset configuration](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/configure_knowledge_base.jpg)

This section covers the following topics:

- Select chunking method
- Select embedding model
- Upload file
- Parse file
- Intervene with file parsing results
- Run retrieval testing

### Select chunking method

RAGFlow offers multiple built-in chunking template to facilitate chunking files of different layouts and ensure semantic integrity. From the **Built-in** chunking method dropdown under **Parse type**, you can choose the default template that suits the layouts and formats of your files. The following table shows the descriptions and the compatible file formats of each supported chunk template:

| **Template** | Description                                                           | File format                                                                                   |
|--------------|-----------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| General      | Files are consecutively chunked based on a preset chunk token number. | MD, MDX, DOCX, XLSX, XLS (Excel 97-2003), PPT, PDF, TXT, JPEG, JPG, PNG, TIF, GIF, CSV, JSON, EML, HTML |
| Q&A          | Retrieves relevant information and generates answers to respond to questions.     | XLSX, XLS (Excel 97-2003), CSV/TXT                                                             |
| Resume       | Enterprise edition only. You can also try it out on demo.ragflow.io.  | DOCX, PDF, TXT                                                                                |
| Manual       |                                                                       | PDF                                                                                           |
| Table        | The table mode uses TSI technology for efficient data parsing. | XLSX, XLS (Excel 97-2003), CSV/TXT                                                             |
| Paper        |                                                                       | PDF                                                                                           |
| Book         |                                                                       | DOCX, PDF, TXT                                                                                |
| Laws         |                                                                       | DOCX, PDF, TXT                                                                                |
| Presentation |                                                                       | PDF, PPTX                                                                                     |
| Picture      |                                                                       | JPEG, JPG, PNG, TIF, GIF                                                                      |
| One          | Each document is chunked in its entirety (as one).                    | DOCX, XLSX, XLS (Excel 97-2003), PDF, TXT                                                      |
| Tag          | The dataset functions as a tag set for the others.             | XLSX, CSV/TXT                                                                                 |

You can also change a file's chunking method on the **Files** page.

![change chunking method](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/change_chunking_method.jpg)

<details>
  <summary>From v0.21.0 onward, RAGFlow supports ingestion pipeline for customized data ingestion and cleansing workflows.</summary>
   
  To use a customized data pipeline:

  1. On the **Agent** page, click **+ Create agent** > **Create from blank**.
  2. Select **Ingestion pipeline** and name your data pipeline in the popup, then click **Save** to show the data pipeline canvas.
  3. After updating your data pipeline, click **Save** on the top right of the canvas.
  4. Navigate to the **Configuration** page of your dataset, select **Choose pipeline** in **Ingestion pipeline**.
     
     *Your saved data pipeline will appear in the dropdown menu below.*

</details>

### Select embedding model

An embedding model converts chunks into embeddings. It cannot be changed once the dataset has chunks. To switch to a different embedding model, you must delete all existing chunks in the dataset. The obvious reason is that we *must* ensure that files in a specific dataset are converted to embeddings using the *same* embedding model (ensure that they are compared in the same embedding space).

:::danger IMPORTANT
Some embedding models are optimized for specific languages, so performance may be compromised if you use them to embed documents in other languages.
:::

### Upload file

- RAGFlow's **File Management** allows you to link a file to multiple datasets, in which case each target dataset holds a reference to the file.
- In **Knowledge Base**, you are also given the option of uploading a single file or a folder of files (bulk upload) from your local machine to a dataset, in which case the dataset holds file copies. 

While uploading files directly to a dataset seems more convenient, we *highly* recommend uploading files to **File Management** and then linking them to the target datasets. This way, you can avoid permanently deleting files uploaded to the dataset. 

### Parse file

File parsing is a crucial topic in dataset configuration. The meaning of file parsing in RAGFlow is twofold: chunking files based on file layout and building embedding and full-text (keyword) indexes on these chunks. After having selected the chunking method and embedding model, you can start parsing a file:

![parse file](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/parse_file.jpg)

- As shown above, RAGFlow allows you to use a different chunking method for a particular file, offering flexibility beyond the default method. 
- As shown above, RAGFlow allows you to enable or disable individual files, offering finer control over dataset-based AI chats. 

### Intervene with file parsing results

RAGFlow features visibility and explainability, allowing you to view the chunking results and intervene where necessary. To do so: 

1. Click on the file that completes file parsing to view the chunking results: 

   _You are taken to the **Chunk** page:_

   ![chunks](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/file_chunks.jpg)

2. Hover over each snapshot for a quick view of each chunk.

3. Double-click the chunked texts to add keywords, questions, tags, or make *manual* changes where necessary:

   ![update chunk](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/add_keyword_question.jpg)

:::caution NOTE
You can add keywords to a file chunk to increase its ranking for queries containing those keywords. This action increases its keyword weight and can improve its position in search list.  
:::

4. In Retrieval testing, ask a quick question in **Test text** to double-check if your configurations work:

   _As you can tell from the following, RAGFlow responds with truthful citations._

   ![retrieval test](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/retrieval_test.jpg)

### Run retrieval testing

RAGFlow uses multiple recall of both full-text search and vector search in its chats. Prior to setting up an AI chat, consider adjusting the following parameters to ensure that the intended information always turns up in answers:

- Similarity threshold: Chunks with similarities below the threshold will be filtered. By default, it is set to 0.2.
- Vector similarity weight: The percentage by which vector similarity contributes to the overall score. By default, it is set to 0.3.

See [Run retrieval test](./run_retrieval_test.md) for details.

### Optional: Build a golden-set baseline

Before real data arrives, you can prepare an evidence-first evaluation baseline without tuning embedding models or matching strategies at scale. The baseline focuses on:

- a fixed golden set schema,
- a frozen retrieval configuration snapshot,
- dry-run validation before datasets exist,
- a small smoke fixture for end-to-end retrieval checks,
- reproducible reports under `reports/eval-baseline-*`.

The scaffold is available in `evals/rag_baseline/`, and the runner is `tools/rag_baseline_eval.py`.

Run a no-data dry run:

```bash
python tools/rag_baseline_eval.py \
  --config evals/rag_baseline/baseline_config.json \
  --golden-set evals/rag_baseline/golden_set.smoke.jsonl \
  --dry-run
```

After a dataset is created and parsed, run an API-backed baseline:

```bash
export RAGFLOW_BASE_URL=http://127.0.0.1:9380
export RAGFLOW_API_KEY=your_api_key

python tools/rag_baseline_eval.py \
  --config evals/rag_baseline/baseline_config.json \
  --golden-set evals/rag_baseline/golden_set.smoke.jsonl \
  --dataset-id your_dataset_id
```

| 更新模块 | 更新内容 | 实现状态 | 影响范围 |
|----------|----------|----------|----------|
| 评测目录 | 新增 `evals/rag_baseline/`，包含 baseline 配置、golden set schema、smoke golden set 与最小 fixture 文档 | 已实现 | 影响评测资产组织，不改变线上检索和问答逻辑 |
| 评测脚本 | 新增 `tools/rag_baseline_eval.py`，支持无数据 `--dry-run`、API 检索评测、报告生成与质量门禁 | 已实现 | 影响本地/CI 评测流程，不影响运行时服务 |
| 日志观测 | 每次运行输出 `config.json`、`protected_config.json`、`retrieval_results.jsonl`、`metrics.json`、`failures.md` 与 `baseline_report.md` | 已实现 | 影响评测证据留存和回归分析 |
| 配置保护 | 对 `similarity_threshold`、`vector_similarity_weight`、`top_k`、`rerank_id`、`use_kg`、验证链开关等字段生成保护快照和 hash | 已实现 | 影响后续优化的变更审计和回滚依据 |
| 流程冒烟 | 提供 3 条 smoke golden cases 和 1 个最小 Markdown fixture，用于验证上传、解析、检索、引用和报告链路 | 已实现 | 影响无真实数据阶段的最小可用验证 |

### Optional: SimBERT semantic expansion

For Chinese datasets with many colloquial or semantically fuzzy queries, you can enable a modular SimBERT expansion layer. It is disabled by default and supports two stages:

- Offline enhancement: during document parsing, expand existing `question_kwd` values with SimBERT and reuse the current embedding path.
- Conditional online branch: during retrieval, trigger SimBERT query expansion only when the query is short, low-confidence, empty after thresholding, or has a small top-result margin.

Recommended rollout order:

1. Enable offline expansion first and rebuild the target dataset index.
2. Run the retrieval baseline and compare recall, empty-result rate, and latency.
3. Enable conditional online expansion only if low-confidence or fuzzy queries still miss relevant chunks.

Example configuration:

```yaml
simbert_expansion:
  enabled: true
  provider: http
  endpoint: http://127.0.0.1:8899/simbert/expand
  offline:
    enabled: true
    topn: 3
  online:
    enabled: false
```

| 更新模块 | 更新内容 | 实现状态 | 影响范围 |
|----------|----------|----------|----------|
| SimBERT 扩展模块 | 新增独立 `rag/nlp/simbert_expansion.py`，通过 HTTP 适配 SimBERT 服务，默认关闭且不新增硬依赖 | 已实现 | 影响可选语义扩展能力，不改变默认检索行为 |
| 离线索引增强 | 在解析任务中对 chunk 的 `question_kwd` 做 SimBERT 同义扩展，并继续沿用现有 embedding 逻辑 | 已实现 | 仅在 `simbert_expansion.offline.enabled=true` 且重新解析/建索引时生效 |
| 在线条件分支 | 在检索低置信、无有效结果、短 query 或 top 分差过小时触发 SimBERT query expansion，并只在扩展结果更好时采用 | 已实现 | 仅在 `simbert_expansion.online.enabled=true` 时影响检索延迟和召回 |
| 配置与评测保护 | 新增 `simbert_expansion` 服务配置，并把离线/在线开关纳入 baseline 保护字段 | 已实现 | 影响实验开关、配置审计和 A/B 回归对比 |

### Optional: Add a lightweight verification chain

If your target scenario is sensitive to unsupported claims, you can add a lightweight verification chain after answer generation. The recommended structure is:

`Retrieval -> Answer LLM -> Verify LLM -> Switch -> Message`

Compared with a second full rewrite pass, a lightweight verification chain keeps latency and token cost under control. The verifier should only judge whether the generated answer is supported by the retrieved chunks and decide whether to:

- pass the original answer through, or
- degrade to a conservative fallback answer such as "The current knowledge base does not provide enough evidence to confirm this conclusion."

The built-in recommended QA workflow template now includes this lightweight verification step by default.

| 更新模块 | 更新内容 | 实现状态 | 影响范围 |
|----------|----------|----------|----------|
| 工作流模板 | 在默认知识库问答流程中新增 `LLM:Verify` 与 `Switch:Verify`，将链路调整为 `Retrieval -> Answer -> Verify -> Message` | 已实现 | 新建知识库问答工作流时默认生效 |
| 验证逻辑 | 验证节点仅判断答案是否被检索片段支撑，并输出 `pass`、`reason`、`safe_answer` 三个结构化字段 | 已实现 | 仅影响问答结果放行与降级，不改变检索行为 |
| 降级输出 | 当验证失败时，不重写长答案，直接输出保守的 `safe_answer`，降低幻觉扩散风险 | 已实现 | 影响低置信度问答结果的最终展示 |
| 数据集文档 | 补充轻量化验证链的设计目的、推荐链路和适用场景说明 | 已实现 | 影响知识库/RAG 配置说明文档 |

## Search for dataset

As of RAGFlow v0.22.1, the search feature is still in a rudimentary form, supporting only dataset search by name.

![search dataset](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/search_datasets.jpg)

## Delete dataset

You are allowed to delete a dataset. Hover your mouse over the three dot of the intended dataset card and the **Delete** option appears. Once you delete a dataset, the associated folder under **root/.knowledge** directory is AUTOMATICALLY REMOVED. The consequence is:

- The files uploaded directly to the dataset are gone;  
- The file references, which you created from within **File Management**, are gone, but the associated files still exist in **File Management**. 

![delete dataset](https://raw.githubusercontent.com/infiniflow/ragflow-docs/main/images/delete_datasets.jpg)

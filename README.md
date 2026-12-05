# novel-import-cli

独立的小说导入与章节切分命令行模块。该目录不依赖 AI Reader V2、FastAPI、SQLite 或前端，可直接移动到单独 GitHub 仓库。

## 两阶段协议

1. `probe` 接收原始文件，在磁盘工件目录中探测编码、文本特征和推荐切分配置。
2. `split` 接收探测工件及用户可修改后的切分配置，生成章节候选和可入库章节工件。

跨进程数据流中不传递完整小说正文，只传工件目录和配置/结果 JSON 路径。

## 安装

```bash
cd novel-import-cli
python -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

## 命令

```bash
# 创建探测工件并推荐切分配置
novel-import probe --original /path/book.txt --artifact-dir /tmp/import-001

# 查看探测结果
cat /tmp/import-001/probe.json

# 按配置切分
novel-import split \
  --artifact-dir /tmp/import-001 \
  --config /tmp/import-001/split-request.json \
  --result /tmp/import-001/split.json

# 列出可用切分方式
novel-import list-modes

# 手动切点推断模式
novel-import infer-pattern --artifact-dir /tmp/import-001 --points '[0,1200,2600]'

# 清理噪声并重切
novel-import clean --artifact-dir /tmp/import-001 --mode conservative

# 验证工件完整性
novel-import validate --artifact-dir /tmp/import-001
```

## 目录结构

```text
novel-import-cli/
├── README.md
├── pyproject.toml
├── docs/
│   └── protocol.md
├── src/novel_import_cli/
│   ├── artifact.py
│   ├── encoding.py
│   ├── splitter.py
│   ├── processor.py
│   └── cli.py
├── tests/
└── fixtures/
```

## 独立化边界

本模块不得依赖：

- FastAPI、HTTP 或前端。
- SQLite。
- 小说分析、LLM、实体抽取或管线。
- 源文件迁移。

调用方负责工件生命周期、用户确认、数据库事务和分析任务创建。

## 最近兼容性修订

- 章节正文不再包含章节标题行。
- 正文章节偏移和章节工件边界保持一致。
- 中文章标题剥离 `第X章` 前缀，兼容追加章节去重和现有书籍展示。
- 手动切点可推断中文章回、数字编号、Markdown 标题等常见模式。

## 设计文档

- [`docs/architecture.md`](docs/architecture.md)：上下游边界、工件生命周期和模块演进边界。
- [`docs/protocol.md`](docs/protocol.md)：CLI、JSON、退出码、工件结构和跨语言兼容规则。
- [`tests/`](tests)：编码、切分、工件、校验和 CLI 协议测试。

## 快速验证

```bash
cd novel-import-cli
PYTHONPATH=src python -m pytest tests -q
PYTHONPATH=src python -m novel_import_cli.cli list-modes
```

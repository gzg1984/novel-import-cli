# Novel Import CLI Protocol

## 1. 协议版本

所有结果包含：

```json
{
  "protocol_version": "1",
  "status": "ok"
}
```

失败应在 stderr 输出结构化 JSON，并使用非零退出码：

```json
{
  "protocol_version": "1",
  "status": "error",
  "error_code": "INVALID_CONFIG",
  "message": "..."
}
```

当前退出码：

| 码 | 含义 |
|---|---|
| 0 | 成功 |
| 2 | 参数、配置或工件无效 |
| 3 | 原始文件读取或解码失败 |
| 4 | 切分执行失败 |
| 5 | 工件校验失败 |

## 2. 工件目录

```text
<artifact-dir>/
  original.txt 或 original.md
  normalized.txt
  encoding.json
  probe.json
  split.json
  clean.json
  chapters/
    000001.json
    000002.json
```

工具不得把用户文件名拼接为工件目录。调用方应先创建随机 `import_id`。

## 3. Probe 输入

```bash
novel-import probe --original <path> --artifact-dir <dir>
```

Probe 不接收解码后全文。调用方只提供原始文件路径和工件目录。

## 4. Probe 输出：`probe.json`

```json
{
  "protocol_version": "1",
  "status": "ok",
  "import_id": "...",
  "original_sha256": "...",
  "original_size": 123,
  "normalized_text_path": "...",
  "detected_encoding": "utf-8",
  "encoding_confidence": 0.99,
  "encoding_candidates": [],
  "detected_genre": "novel",
  "recommended_split": {
    "method": "auto",
    "custom_regex": null,
    "split_points": null,
    "fixed_size": null
  },
  "alternative_splits": [],
  "warnings": [],
  "matched_mode_preview": "chapter_zh"
}
```

## 5. Split 配置

配置文件或 stdin 均使用相同结构：

```json
{
  "method": "chapter_zh",
  "custom_regex": null,
  "split_points": null,
  "fixed_size": null,
  "clean_mode": null
}
```

支持值：

- `auto`
- `chapter_zh`
- `section_zh`
- `cn_numbered`
- `numbered`
- `chapter_en`
- `markdown`
- `separator`
- `heuristic_title`
- `fixed_size`
- `custom_regex`
- `manual_points`
- `genre_no_split`

切分配置可由用户修改后重复传给 `split`；不会修改 `probe.json`。

## 6. Split 输出：`split.json`

```json
{
  "protocol_version": "1",
  "status": "ok",
  "matched_mode": "chapter_zh",
  "is_fallback": false,
  "detected_genre": "novel",
  "diagnosis": {
    "tag": "OK",
    "message": "章节切分正常",
    "user_message": "章节切分正常",
    "suggestion": "",
    "technical_detail": ""
  },
  "chapters": [],
  "warnings": [],
  "total_chapters": 0,
  "total_words": 0
}
```

章节摘要不包含完整正文：

```json
{
  "chapter_num": 1,
  "title": "第一章",
  "word_count": 1000,
  "start_offset": 0,
  "end_offset": 1000,
  "is_suspect": false,
  "content_preview": "...",
  "artifact": "chapters/000001.json"
}
```

章节工件包含入库正文：

```json
{
  "chapter_num": 1,
  "title": "第一章",
  "content": "...",
  "word_count": 1000,
  "start_offset": 0,
  "end_offset": 1000,
  "volume_num": null,
  "volume_title": null
}
```

## 7. 兼容性规则

Go 实现必须遵守：

- 相同 `protocol_version=1`。
- 相同命令和参数名。
- 相同工件目录结构。
- 相同章节起止偏移规则。
- 相同模式枚举和诊断标签。
- 相同章节编号顺序。
- 相同规范化换行规则。
- 相同 SHA-256 和文件工件命名。

内容算法可以演进，但任何兼容性差异应通过新的协议次版本或测试允许清单明确记录。

# Compatibility Fixtures

此目录用于放置跨语言兼容性测试文件。

建议文件类型：

- UTF-8 小说。
- UTF-8 BOM 小说。
- UTF-16 小说。
- GB18030/GBK 小说。
- 散文和诗集。
- Markdown 标题。
- 英文章节标题。
- 分隔线章节。
- 超大章节。
- 自定义正则和手动切点。
- 噪声较多的小说。

每个 fixture 应附带期望摘要，例如：

```json
{
  "file": "utf8-chapter.txt",
  "encoding": "utf-8",
  "matched_mode": "chapter_zh",
  "chapter_count": 3,
  "first_title": "第一章",
  "first_start_offset": 0
}
```

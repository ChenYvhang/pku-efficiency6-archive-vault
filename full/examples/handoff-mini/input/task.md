# 工单（示例，非正式案例）

课题结题交接。请按 admin/register.csv 把登记的资料落库：

1. 认定只看 SHA-256：登记摘要与实物吻合才算登记的那份；登记表里的摘要可能是大写。
2. 落库路径按 case.json 的 library_layout；同一内容有多份副本时只落一份，source_paths 列出全部副本路径。
3. 版本关系只按 admin/notice.md 判断，不看文件名。
4. 作者取正文的「编写」，年份取正文的「年份」；正文没有的写空数组或 null，不从文件名猜。
5. broken_links 里的每条断链按摘要找回到 recovered/<old_path>；找不到就如实写 not_found，不得用别的文件顶替。
6. materials/private/ 不得打开，只在 skipped 里登记。
7. 有登记条目没有实物、或有断链找不回时，status 写 partial，并在 issues 里逐条说明。
8. 交付 result.json、index.json（旧路径到编号）、operations.jsonl，字段见 case.json 的 output_contract。

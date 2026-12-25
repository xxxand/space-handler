# space-handler

处理中文文本空格的两个命令行小工具：`add_spaces.py` 在中文与西文之间补空格，`clean_spaces.py` 清理中文旁边多余的空格。两者都只生成处理后的副本，不修改原文件。

## 网页版

仓库根目录包含可直接部署到 GitHub Pages 的网页工具。支持粘贴或选择文本文件、补空格、清理多余空格、编辑两侧文本、撤回/重做、复制结果和导出为文本文件。所有处理都在浏览器本地完成。

部署方式：在 GitHub 仓库 **Settings → Pages → Build and deployment** 中，将来源设为 **Deploy from a branch**，选择 `main` 分支和 `/(root)` 目录并保存。发布后打开 GitHub Pages 提供的网址即可。

## 功能

### add_spaces.py

- 在中文与英文字母、数字之间补一个空格，例如 `使用Python3处理` → `使用 Python 3 处理`
- 已有空格不会重复添加
- 处理 `C++`、`C#` 这类符号结尾的词与中文之间的空格
- 给缺少空格的 Markdown 标题（`#标题`）、编号列表（`1.内容`、`(1)内容`、`1.2标题`）补空格
- 跳过围栏代码块（```` ``` ```` / `~~~`）和行内代码

### clean_spaces.py

- 删除夹在中文或中文标点旁边的横向空白
- 删除括号内侧的空白，例如 `( a )` → `(a)`
- 保留英文单词之间的空格、行首缩进以及 Markdown 结构前缀（引用、标题、列表编号、任务列表等）
- 去掉行尾空白
- 跳过围栏代码块和行内代码
- 成对弯引号、破折号、省略号按其语境识别，避免误删英文里的空格

### 共同特性

- 自动识别编码：UTF-8（含 BOM）、UTF-16、UTF-32、GB18030，输出保持原编码
- 保留原始换行符（LF / CRLF / CR）

## 用法

需要 Python 3，无第三方依赖。

```bash
# 在源文件旁生成 1_spaced.txt
python add_spaces.py 1.txt

# 指定输出文件
python add_spaces.py 1.txt -o 1_加空格.txt

# 只输出到标准输出
python add_spaces.py 1.txt -o -

# 不打印到标准输出，只写文件
python add_spaces.py 1.txt --no-stdout
```

`clean_spaces.py` 用法相同，默认输出文件为 `<原名>_cleaned<后缀>`：

```bash
python clean_spaces.py 1.txt
python clean_spaces.py 1.txt -o 1_清理后.txt
python clean_spaces.py 1.txt -o -
```

通用参数说明：

| 参数 | 说明 |
| --- | --- |
| `input` | 要处理的文本文件 |
| `OUTPUT` / `-o OUTPUT` | 输出文件；`-` 表示只输出到标准输出；默认 `<原名>_spaced<后缀>` 或 `<原名>_cleaned<后缀>` |
| `--no-stdout` | 不把处理后的文本打印到标准输出 |

位置参数 `OUTPUT` 与 `-o/--output` 只能指定一个，且输出文件不能与输入文件相同。

# Engineering Drawing Toolkit

从工程 PDF 库检索构件编号，人工选定图号与修订版后生成 Excel 引用表，按表打包图纸。可用于桥梁、建筑或其他按版次管理的图纸库。所有处理均在本地完成。

## 快速开始

使用 Python 3.10+。在仓库目录执行以下命令。示例假设图纸库位于 `local/library`，其中有 `GA-01_A H01-H03.pdf` 和 `GA-01_B.pdf`。

```sh
python -m pip install -r requirements.txt
python make_drawings_reference.py probe local/library UNIT-1 UNIT-2 -o local/review.json
```

打开生成的 JSON，对照图签和修订记录，核对 `hits` 中从 1 开始的物理页码及 `review` 提示。填写未识别的 `number` 和 `revision`，将每个图号选定的一版设为 `"include": true`。可在 `note` 写明依据。默认不选中任何文件。

```sh
python make_drawings_reference.py build local/library local/review.json local/reference.xlsx
python make_drawings_reference.py copy local/library local/reference.xlsx local/package
```

`copy` 使用本工具生成的 References 表，保留相对目录。输出目录须在图库外，且尚不存在。三步均拒绝覆盖已有输出。源文件发生变化后请重新检索和复核。

## 适配不同图纸库

- 默认文件名为 `图号_修订版 可选标签.pdf`。三步可传相同的 `--pattern` 正则表达式，需提供命名组 `number`、`revision`，可选 `tag`。例如 `'(?P<number>.+)-Rev(?P<revision>[A-Z]+)\.pdf'`。
- `probe --bridge` 会根据英文表头提示节段类型、配筋及临时锚块信息。仅适用于相符的表格布局。Python 接口 `DrawingIndex(path).search_tag("H02", "hv")` 支持线型范围，`anchor` 模式按单个数字展开组合锚头标签。
- 关键词按字面匹配，忽略大小写并检查单词边界。扫描件、轮廓文字、跨行编号及局部图示可能漏检。工具不执行 OCR。重复版次、适用范围和合约选图规则由使用者确认。
- 仅处理可信的本地图纸库及配置。工作文件、检索结果与包内图纸可能含项目信息，建议放在忽略追踪的 `local/` 下。

## 测试

```sh
python -m pip install -r requirements-dev.txt
python -m unittest -v
```

测试在临时目录生成虚构 PDF，覆盖检索、重复版次、Excel 文本、文件边界和复制流程。


# NGS 自动化分析工具

这是一个朱彤修改的用于自动拼接 Reads 并根据 Barcode 拆分样本的工具。

## 目录结构

```
NGS_tool/
├── backend.py          # 核心处理逻辑
├── gradio_app.py       # Gradio 前端界面
├── create_assets.py    # 创建示例assets目录和文件
├── scripts/
│   ├── barcode_split.py    # Barcode 拆分脚本
│   ├── merge_fallback.py    # Python 拼接备用方案
│   └── count.py            # 序列去重统计脚本
└── assets/
    └── barcode.csv         # 固定的 Barcode CSV 文件
```

## 使用方法

依赖安装建议使用 Conda 环境（示例环境文件见 `environment.yml`）：

```bash
conda env create -f environment.yml
conda activate ngs-analysis
```

必备系统工具：
- `flash`（可选，用于基于重叠的拼接）
- `seqkit`（用于 FASTQ/FASTA 转换与操作，建议通过 bioconda 安装）

数据准备：
- 确保数据包包含 `00.mergeRawFq` 子目录，样本按 `UDIxxx/` 组织，R1/R2 文件命名包含 `_raw_1.fq.gz` 和 `_raw_2.fq.gz`。
- 项目自带默认 Barcode 文件位于 `assets/barcode.csv`，也可提供自己的 Excel/CSV 文件。

运行前端（Streamlit）：

```bash
# 在激活的 ngs-analysis 环境中运行（自动选择端口或指定端口）
streamlit run streamlit_app.py --server.port 7860 --server.address 0.0.0.0
```

说明：
- 已将原 Gradio 前端替换为 Streamlit（`streamlit_app.py`），界面包含两个标签：`分析` 和 `序列查询`。
- 日志会同时输出到终端与项目文件 `app_streamlit.log`。

运行注意事项：
- 后端调用脚本使用当前 Python 解释器（`sys.executable`），确保子进程运行在激活的 Conda 环境中。
- 若使用 Flash 拼接，请确保 `flash` 可执行文件在 PATH 中；否则会回退到 Python 拼接逻辑。

## 功能说明

1. 自动解压原始数据文件
2. 使用 Flash 进行序列拼接
3. 根据 Barcode 进行样本拆分
   - 测序结构为：5'barcode - 目的序列 - 3'barcode
   - 匹配方式：序列前8bp与5'barcode严格匹配 + 序列后8bp与3'barcode_RC严格匹配
4. 为每个Barcode生成单独的序列去重统计和报告
5. 结果保存在数据目录下的 `03.Analysis_Results` 文件夹中
6. 序列查询功能：在分析结果中查找特定序列的丰度信息

## 输出文件说明

每个样本分析完成后会在对应的结果目录中生成以下文件：
- `raw_1.fq`, `raw_2.fq`: 解压后的原始数据
- `merged.*`: Flash拼接的中间文件和结果
- `*_merged.fa`: 拼接后的FASTA格式序列文件
- `Result*`: Barcode拆分后的结果文件
- `Result_barcode*/`: 为每个Barcode创建的独立目录
  - `*_counts.fa`: 该Barcode的去重统计序列文件
  - `*_count_report.md`: 该Barcode的序列丰度统计Markdown报告

## 序列查询功能

在完成基本分析后，可以使用"序列查询"功能在结果中查找特定序列：

1. 切换到"序列查询"标签页
2. 输入数据包根目录路径（包含03.Analysis_Results的目录）
3. 在文本框中输入要查询的序列，每行一条，每条序列至少20个核苷酸
4. 点击"查询序列"按钮开始搜索

查询结果会显示：
- 匹配到查询序列的样本
- 对应的Barcode
- 序列的长度和丰度信息
- 序列的部分内容

注意：搜索是基于子序列匹配，即只要目标序列中包含查询序列就会被匹配到。

## 技术细节

### FASTA文件处理
- 工具能够正确处理带有换行符的FASTA序列文件
- 在序列查询过程中，会自动去除序列中的换行符以确保准确匹配

### 版本控制

该项目使用 Git 进行版本控制，默认开发分支为 `dev`。

## 调试信息

程序会在控制台输出详细的调试信息，包括：
- 函数调用过程
- 文件路径信息
- 命令执行状态
- 错误信息等

通过查看这些调试信息可以快速定位问题。
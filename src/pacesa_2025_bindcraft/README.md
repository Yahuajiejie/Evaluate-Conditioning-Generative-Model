# BindCraft 2025 首例核查

Pacesa 等，[One-shot design of functional protein binders with BindCraft](https://pmc.ncbi.nlm.nih.gov/articles/PMC12507698/)，Nature 646, 483–492 (2025)，[正式版](https://doi.org/10.1038/s41586-025-09429-6)。结构采用作者 [Zenodo v3](https://zenodo.org/records/15277801)（CC BY 4.0）。出版社附件许可待核对。检查日期 2026-12-26。

## 样例能回答什么

这批从头设计的蛋白结合子可用于考察送测候选的预测界面和实验标签。依据项目 discussion/gpt/method 的既有清点，正式 Supplementary Data 1 有 212 条、13 个 Target，Binding 为 1、0、空白的数量分别为 65、87、60。空白保留未知。没有全体轨迹、被淘汰序列或零产出任务的逐条清单，无法按表位计算生成成功率。

## 只获取原件

在仓库根目录运行 `bash src/run_all.sh --only pacesa_2025_bindcraft`。默认位置为 `src/pacesa_2025_bindcraft/raw/`。三个文件共 23,085,453 字节，按项目已有 download_manifest.json 的 SHA-256 核验。网页版 Zenodo 直接下载的 `DesignModels.zip` 也能识别，须为 v3。

也可以先将已有的 `bindcraft2025.zip` 放入上述 raw 目录，再运行同一命令。只复制归档内的 v3 结构原包、MOESM1 和 MOESM4，保留它们各自的原始格式。也支持 `BINDCRAFT_ARCHIVE` 指定外层包路径、仓库根目录下的同名包或项目 discussion 中原有的位置。旧版脚本已下载的三个原件可以直接放入新 raw 目录。

## 之前的解析样例（暂停）

总入口不会调用 collect.py。以下内容仅说明之前的样例，待原件收齐后再讨论。

默认结果位于 `data/pacesa_2025_bindcraft/nature_v3/`。

1. 查看 audit.json 中的匹配分组、未归属模型、空值和标签计数。raw/ 留存 MOESM1、MOESM4 和 DesignModels v3。避免混入早期 SupplementaryTable1.csv。
2. 核对 input/input.json 的页码和原文片段与 raw/ 中的 MOESM1 Supplementary Table 1。input/supplement.txt 保留完整排版文本。片段用靶点名和表头定位，可能漏行或跨行，故热点、链和长度未自动确认为事实。Data availability 的八个参考 PDB 编号仅作溯源，尚未取得实际运行输入坐标。config.json 记录论文方法阶段，逐次运行参数未知。
3. outputs/candidates.csv 保留原列和全部送测行。用 Target + DesignName 标识候选，Trajectory 保留父轨迹。遍历 outputs/models/ 的预测复合物，用完整 Sequence 与 CA 链序列唯一精确匹配，再核对文件名前缀与 Target。重名、重复序列和靶点别名冲突待复核。archive_member 可定位到 ZIP 原路径。Binding 与 Affinity_nM（nM）单独保留，不解释为表位命中。
4. outputs/scores.csv 保留可识别的 AF2 复预测置信度及原列名。pLDDT、i_pTM 无量纲，越高越可信，i_pAE 越低越好，保留原尺度。其他指标仍在宽表。方法中每设计有两个复预测，尚未证实公开模型对应哪个分数，structure_id 留空。核实输入和结构版本前，严格合格数保持为零。

本地仅用 python3 -B src/pacesa_2025_bindcraft/test_collect.py 验证合成样例。真实表头、PDF 提取、网络可用性和逐条映射待集群检查。

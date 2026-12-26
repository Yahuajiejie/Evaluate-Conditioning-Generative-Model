# 第一阶段 · 只获取原始文件

[原始文件下载清单](DOWNLOADS.md)列出首批 10 个来源的 26 个文件。25 个直链合计约 33.12 GB，另有一个手动下载项。这个数字按文件总长计算，未扣除已下载项目。来源登记不等于通过纳入审核。

## 云端运行

使用 Python 3.9+ 和 curl，在仓库的 src 目录运行以下命令。无需提供 SSH 凭据或管理员权限。

```bash
bash run_all.sh                              # 默认逐一下载
bash run_all.sh --only pacesa_2025_bindcraft # 只下载指定来源，可重复 --only
bash run_all.sh --list                       # 只显示文件和链接
bash run_all.sh --check                      # 离线检查，不写文件
bash run_all.sh --test                       # 合成测试，临时目录自动清理
```

默认写入各来源目录下的 raw/，Git 忽略这些目录。设置 BINDER_DATA_ROOT 时改用该路径下的「来源目录/raw/」。只在服务器执行下载。旧版 collect.py 是早期解析样例，不参与这一阶段。

脚本按清单顺序尝试直链和备用入口。下载中使用 .part，重跑时尝试续传。先校验，再改为正式文件名。文件校验方式见清单，只有大小及格式的项目不能保证版本完全一致。官方没有给出 MD5 时不会把分段上传的 ETag 当成 MD5。已有同名文件校验失败时不会覆盖。

终端结尾汇总缺件的绝对路径、原因和下载地址。把手动下载的文件按显示的名字放到对应位置，重新运行即可。退出码 1 表示仍有缺件，其他来源已经尝试。RFdiffusion 2023 使用论文提供的 Figshare 分享页，原始 ZIP 需命名为 rfdiffusion2023.zip 或 PUBLIC_RELEASE.zip。BindCraft 另支持[已有外层包](pacesa_2025_bindcraft/README.md)。

## 检索与范围

2026-12-26 首轮通过 Nature、PMC 论文数据可用性声明、Zenodo、项目主页与 IPD 下载目录核对链接。关键词包括 binder design、experimental designs、designed binders、benchmark、BindCraft、RFdiffusion、PXDesign。版本以各目录 source.json 为准。Zenodo 条目按记录编号固定。运行 `bash run_all.sh --list > DOWNLOADS.md` 可重新生成清单。

最值得先看的是 [BOLTRA](https://zenodo.org/records/22872771) 的保留候选和 [β-pairing RFdiffusion](https://doi.org/10.1038/s41467-025-67866-3) 的基准数据、送测结构与失败文库。竞赛提交、汇编、复预测、成功样例和全轨迹记录必须区分。PXDesign 的序列资料只作线索。Overath 等汇编只作补充。没有把仅有论文报告、模型代码或二次打分的记录作为独立合格数据集。

待核实线索包括 [MMDesign](https://zenodo.org/records/23321531) 的逐候选附件和 [动力学基准](https://zenodo.org/records/24703914) 的原始生成研究。Bits to Binders 采用 [v2](https://zenodo.org/records/20451404) 的主数据包，未合并其他版本的实验附件。该清单尚未覆盖全部公开研究。未进行真实数据解析、跨来源去重或集群联网实测。

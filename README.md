# Oracle Decipherment Observatory · 甲骨文双轨评测

**v0.1.0 先导版** ｜ [模型配置](configs/v1.json) · [方法与路线图](spec.md) · [文献](docs/research.md) · [字库契约](docs/union.md)

本项目比较同一个视觉模型在两种条件下的甲骨文释读表现。A 轨只看匿名图像。B 轨在相同图片上额外获得参考材料。两轨独立输出，全部完成后才读取评分表。未释字仅作为候选研究，不统计“破译准确率”。

## 最新实验 · 2,000 个写例

[研究结果和六个待复核候选](results/round2000/README.md) · [逐项数据](results/round2000/items.json) · [原始请求与响应](results/round2000/requests.json) · [合作方向](docs/collaboration-draft.md)

在 700 个已释字的正确标签被遮断时，提供五个近邻标签后误判从 82 个升至 281 个。完整统计只统一了弃答问号的宽度。严格排除异常板后，665 例的误判从 76 个升至 267 个。本轮采用百图拼板，不纳入单图榜。

## 当前可复现的内容

[百字双轨压缩实验与 500 字检索验证](results/compression/README.md) · [配对首选与用量](results/compression/paired.json) · [逐图参考](results/compression/check.json)

百图精简拼图中，直接盲推命中 7 字，提供平移检索结果后命中 56 字，直接取平移检索首位命中 62 字。去掉参考库中全部目标标签后，原始检索辅助仅命中 8 字。此组测试评估已释字识别和用量，单独列出，不纳入匿名单图榜。

**首轮 Codex Medium 实测** · [直接盲推](results/pilot/direct.jsonl) · [近邻辅助](results/pilot/evidence.jsonl) · [配对计分](results/medium.json) · [哈希](results/pilot/manifest.json)

4 张全新匿名 HUST-OBC 图，固定种子 20261215，排除前两批 110 图。8 个独立临时会话。已释样本仅 2 张。A 轨均未给出整字候选。B 轨在「寧」上给出正确首选，另外一张「濘」未识别。两张未释样本均无整字候选。「寧」的五个近邻标签全部为「寧」，这是有同类参考的识别，不能归为独立破译。样本不足以比较模型强度或证据收益。

- [三库盘点](results/catalog.json)与[跨库像素比对](results/union.json)。以灰度尺寸与像素哈希分组，保留每个来源。OBIMD 摹本与拓本按同一字位关联。未完成异体审订或跨库同片定位。不同像素数不代表字数。
- [历史 100 图重算](results/legacy.json)。此前实验的模型快照不明。已释主库唯一参考字 55 张，第一候选命中 7 张。包含一张低可靠单标签样本的旧口径为 7/56。均不计为本版 Medium 成绩。
- 首发配置为 GPT-6.3 Astra，推理强度 medium。Codex 先导只记录请求配置，服务端快照未独立核实。API 后端供另获授权的独立复现实验使用。
- 目前自动检索只有 E1 的 24×24 灰度余弦近邻，返回五项标签及相似度。E2–E5 接受人工审核的资料卡，E6 由模型作综合判断。倒数排名融合及逐路移除仅检验候选排序，不能替代完整重跑。模型未标注的证据不会自动补全。

## 运行

Python 3.12。先在仓库外准备私有数据目录。所有命令从本仓库根目录运行。

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 -m unittest discover -s tests
python3 -m odo.catalog ../private hust --folder ../HUST-OBC
python3 -m odo.catalog ../private obimd
python3 -m odo.catalog ../private evobc
python3 -m odo.union ../private
python3 -m odo.prepare ../private ../HUST-OBC ../private/run01 --mode pilot --n 4
```

来源与文件位置见 [准备说明](docs/sources.md)。只做 HUST 先导可跳过另外两库。已有暴露样本通过 --exclude 附加 SHA-256 清单。抽样顺序按像素键与固定种子，匿名编号每次重新随机。union 模式从跨库去重视图抽样。heldout 模式屏蔽同标签近邻，尚未验证全部别名与同片关系，只能用于开发检查。

以下命令会向外部模型提交匿名图像和相应提示，运行前须确认资料权限与账户额度。Codex 需预先登录。每项启动新临时只读会话，出现非文本工具事件时停止。--limit 是本次最多新增请求数。勿将工作目录或 key.json 公开。

```bash
python3 -m odo.run ../private/run01 --backend codex --limit 8 --authorize
python3 -m odo.report ../private/run01 codex
python3 -m odo.export ../private/run01 codex ../private/approved.sha256 results/run01
```

已完成项按请求摘要跳过。异常会保留 .pending，需要审核并封存失败记录后才能另开重试，禁止按预测质量择优。导出前逐项审阅来源权限与预测内容，approved.sha256 每行填一份获准预测文件的完整 SHA-256。两个轨道分别导出 JSONL，校验文件为 manifest.json。统计只纳入可验证 K 类，未识别保留在分母。宏平均按参考字分组。

当前是研究先导工具。严格隔离的隐藏评测、全量付费运行、完整六路材料采集、专家结论与申奖均未完成。代码使用 [Apache-2.0](LICENSE)，第三方数据按各自条款获取。

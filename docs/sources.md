# 本地资料准备

本仓库不附带第三方图像。以来源方的最新有效授权为准，分别检查下载、图像变换、外发、评测、再发布与使用目的。以下目录与项目根目录同级。

| 来源 | 放置路径 | 处理 |
|---|---|---|
| [HUST-OBC](https://doi.org/10.6084/m9.figshare.25040543.v3) | ../HUST-OBC/ | 解压到包含 deciphered、undeciphered 和 GuoXueDaShi_1390 的目录。按 CC BY-NC 4.0 研究条件管理 |
| [OBIMD](https://huggingface.co/datasets/KLOBIP/OBIMD/tree/main) | ../private/data.json、rubbing.zip、facsimile.zip | 无需解压。按字位裁切，SeatFont 为 1 的位置不造图，超界框只保留可见区。下载页 LICENSE 写明 CC BY 4.0，[作者代码仓库](https://github.com/libang1991/OBIMD)另有学术用途约束，暂仅本地编目 |
| [EVOBC](https://huggingface.co/datasets/HaisuGuan/EVOBC/tree/main) | ../private/Data-CN.zip | 使用中文包，保持压缩状态。将[官方映射](https://github.com/RomanticGodVAN/character-Evolution-Dataset/blob/main/Key%26Value.json)另存 ../private/evo-labels.json。作者标示 CC BY-NC-SA 4.0。甲骨文目录和演变序列重复项保留来源，其他时代图像不计入甲骨文目标数 |

## 如何解释结果

- source_positions 对 OBIMD 是配对字位。HUST 和 EVOBC 仅为来源记录占位，不代表已证实的独立刻写。
- native_groups 是来源目录或原生 UID。不同库不可直接相加视为字数。低可靠或尚未确认的映射留在 Q。
- gaps 中一个缺字位会按两种媒介各记录一次。bbox outside 是有裁切风险的警告，可见部分保留，但不用于主榜。
- 相似检索以去掉纯色边缘后的 24×24 灰度强度为特征，按余弦相似度排序。低分辨率近邻仅是参考，不能据此确认字形相同。
- JSON 卡片按各通道原有顺序排列。E2–E5 要有来源、来源族、定位、摘录、方向和审核记录，E5 另需音韵锚点。校验程序只能检查字段和审核标记，无法证明材料真实。先导样本不自动生成这些材料。

## 2026-12-15 导入核验

[本次输入摘要](source-hashes.txt)标识本地快照。总数 483,738 条视图记录，按尺寸和灰度像素合计 405,029 组。其中 10 组跨两库像素完全相同。这只能检出完全一致的视图，不能据此判断其余图片均为不同刻写。2,512 组出现多个非空参考字符串，包括未审定的异体关系。

| 库 | 视图记录 | 库内不同灰度像素组 |
|---|---:|---:|
| HUST-OBC | 145,072 | 142,778 |
| OBIMD | 187,304 | 187,244 |
| EVOBC | 151,362 | 75,017 |

EVOBC 中文包中两条目录路径各含 75,681 个甲骨文视图。OBIMD 的两个字位原始框分别向左超出 9 像素、向下超出 3 像素。四个视图按边缘裁切并记录警告，均在 Q 区。

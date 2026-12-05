# LitScope 检索评测结果（10,031 语料）

模型：BAAI/bge-small-en-v1.5（query 前缀 "Represent this sentence for searching relevant passages: "）
语料：papers_classified.csv = 10,031 篇（AIS Basket-of-8）

## 主结果（macro，30 查询）

| 指标 | ① TF-IDF-only gold (237对) | ② +bge pooling gold (379对) |
|------|------|------|
| **nDCG@10** | 0.425 | **0.843** |
| recall@10 | 0.446 | 0.667 |
| MRR@10 | 0.615 | 0.919 |

- ① 日期 2026-09-06。候选池只用 TF-IDF → 有 pooling bias，**系统性低估**（q13 假零：bge top-10 全切题却无一在 gold）。
- ② 日期 2026-09-08。候选池加入 bge-small top-10（185 新候选，判出 142 相关并入 gold）。q13 从 0.00→0.727。
- **⚠️ self-pooling 偏差**：② 的候选池含 bge 自己的 top-10，再用 bge 测，**对 bge 偏高**。bge-small 真实水平在 0.425 与 0.843 **之间**。
- 旧基线 recall@10=0.583 是旧 5,451 语料 + 旧宽松 gold，**不可与本表比**。

## ③ 无偏多模型池化结果（2026-09-08，最终）

候选池 = TF-IDF ∪ bge-small ∪ gte-small ∪ e5-small 各 top-10，判并集。最终 gold = **458 相关对**。
（gte/e5 又补 130 候选、79 相关；判断存 judgment_v6_pool.tsv。）

| 模型 | nDCG@10 | recall@10 | MRR@10 |
|------|---------|-----------|--------|
| **gte-small** | **0.840** | 0.558 | 0.950 |
| **bge-small** | 0.822 | 0.546 | 0.919 |
| e5-small-v2 | 0.801 | 0.515 | 0.961 |

- 这是**公平排名**：三模型的 top-10 都进了池、都被判过，无单一主场优势。
- bge 从自体池化的 0.843 回落到 0.822（gold 加入 gte/e5 的相关论文，denominator 增大）——去偏生效。
- **结论：gte-small ≈ bge-small 并列最佳（nDCG@10 0.84/0.82），远高于 TF-IDF-only 的 0.425。** 印证最初 9 模型对比（bge≈gte 并列）。
- 残余偏差：最初 9 模型里未池化的另 6 个（SPECTER2/SciNCL 等）仍有轻微劣势，若要纳入排名需再池化它们的 top-10。

## ⚠️ 生产打分加权（behavioral_boost / theory_bonus）已验证为有害，已关闭

评测口径是**纯余弦相似度**；但生产 searcher.py 曾在其上加 `+0.12 behavioral_boost` 和 `+0.08 theory_bonus`。
在无偏 gold（gte-small）上实测：

| 打分 | nDCG@10 | recall@10 |
|------|---------|-----------|
| 纯相似度 | **0.840** | 0.558 |
| +behavioral_boost | 0.342 | 0.164 |
| +behavioral+theory（旧生产） | 0.336 | 0.163 |

+0.12 远大于相邻结果 0.01–0.05 的相似度差，把行为学论文无脑顶到前面。**2026-09-08 已将两个权重设为 0**（searcher.py）。想筛行为学论文用 `only_behavioral` 过滤器，不用加分污染默认排序。

## 生产配置变更（2026-09-08）
- SEARCH_MODEL: bge-small → **gte-small**（无前缀）；papers_embeddings.npy 换成 gte 编码（bge 版备份 papers_embeddings.bge-small.bak.npy）。
- BEHAVIORAL_BOOST / THEORY_MATCH_BONUS: 0.12/0.08 → **0/0**。

## 三版 gold 演进小结
| 版本 | 候选池 | gold对数 | bge nDCG@10 | 性质 |
|------|--------|---------|-------------|------|
| ① | TF-IDF | 237 | 0.425 | 偏低（pooling bias） |
| ② | +bge | 379 | 0.843 | 偏高（self-pooling） |
| ③ | +bge+gte+e5 | 458 | 0.822 | 无偏（三模型公平） |

## 金标准来源构成（gold_with_source.csv）

- 全文裁决（v3 全文审计 30 + v4 全文攻坚 77）= 107 条
- 双人共识（v1==v2）= 302 条
- v1 兜底（付费墙未取到全文的分歧，17 条）
- 敏感性检验：17 条兜底全部翻面，recall@10 仅变化 −1.1pp → 对结论无实质影响

## 三人 + 全文审计判断规模

| 版本 | 方法 | 相关数 | 说明 |
|------|------|--------|------|
| v1 | 盲判摘要（标 ?） | 233/426 | 硬案准确率 90%（对照全文） |
| v2 | 查摘要+部分全文 | 312/426 | 偏松，硬案准确率 31% |
| v3 | 严格全文审计 | 11/30 判过 | 仅全文可得才判 |
| v4 | 全文攻坚（分歧100条） | 8 相关/77 判过 | 23 条付费墙 UNAVAIL |

结论：**v1（严）最可靠，v2（松）最不准，全文审计是唯一仲裁**。

## 已知局限 —— gold 的 pooling bias（重要）

候选池由 `build_review.py` 用 **TF-IDF 关键词** 捞取（每查询 ~12 候选），人只在候选内判相关。
bge-small 是语义检索，会找到 TF-IDF 未匹配但语义高度相关的论文，这些从未进入候选池 → 未被判 → 不在 gold → 被算作 miss。

**典型：q13「IT governance aligned with business strategy」nDCG@10=0.00**
- bge-small top-10 全是高度切题的 business-IT alignment / IT governance 论文（sim 0.79–0.83），但无一在 gold 内。
- q13 的 10 个 gold 答案实际排在 16–203 名（sim 0.71–0.78），并不差，只是被更相关的未判论文挤出前 10。

→ **当前 0.425 是被系统性低估的下界**；真实水平更高。

## 建议的下一步

1. **修 pooling**：候选池改为 TF-IDF ∪ bge-small ∪ (其他模型) 的 top-N 并集，重判并集，得到无偏 gold。
2. 修完后重测，作为真正可信的基线原点。
3. 之后再评估加权（behavioral/theory boost）、微调等改动是否真的有增益。

## 相关文件

- gold.csv / gold_with_source.csv — 定稿金标准（带来源）
- judgment_v1.tsv / v2 / v3 / v4.tsv — 四份原始判断存档
- judgment_comparison.csv — 四方对照
- worth_attacking.csv — 100 条分歧攻坚清单
- emb_BAAI_bge-small-en-v1.5.npy — 10,031 篇 bge-small 向量缓存

## ④ 大模型重新池化（2026-12-03）——生产模型换为 bge-large

延续「建议的下一步」：把两个 ~335M 大模型的 top-10 并进候选池、补判新候选，去掉之前只用小模型池化的偏差。

- 工具：`scripts/repool_benchmark.py`（rank / pool / judge / merge / score 五步）。
- 池化：`thenlper/gte-large` ∪ `BAAI/bge-large-en-v1.5` 的 top-10，得 **133 个金标外新候选**。
- 判定：deepseek+qwen 共识定 109 个（91 相关 / 18 不相关），分歧的 24 个由更强的 kimi 裁决（13 相关 / 11 不相关）→ 共 **104 个相关补入 gold**，458 → **562 对**（备份 gold.csv.*.bak）。
- 判定模型只看查询+标题+摘要，不知道是哪个模型找到的 → 对比公平。

**公平金标（562 对）重排名：**

| 模型 | nDCG@10 | recall@10 | MRR@10 |
|------|---------|-----------|--------|
| **BAAI/bge-large-en-v1.5** | **0.948** | 0.545 | 1.000 |
| thenlper/gte-large | 0.938 | 0.541 | 0.967 |
| thenlper/gte-small（旧生产） | 0.899 | 0.505 | 0.967 |

- 在**有偏**旧金标上大模型被低估（0.75/0.78），差距全是 pooling bias 的假象。
- **结论：去偏后两个大模型均胜过 gte-small，`bge-large-en-v1.5` 最佳 → 选为生产模型。** 推翻了 ③ 的「gte-small≈最佳」（彼时未池化大模型）。
- 已切换：`config.SEARCH_MODEL=BAAI/bge-large-en-v1.5` + 查询前缀；`papers_embeddings.npy` 换为 bge-large 向量；`check_search_quality.py` 基线更新为 0.948/0.545/1.000（生产路径复现通过）。
- 判定存档：pool_large_to_judge.csv、judgment_large_pool.tsv、judgment_large_flagged.csv。
- ⚠️ 补判是 LLM 判的，排名可靠但绝对分数受判定宽松度影响；人工抽查可进一步加固。

---

## ⑤ 微调 bge-large（IS 域适应）+ 再次重新池化（2026-12-05）

延续④，尝试在 `BAAI/bge-large-en-v1.5` 基座上做 IS 域微调，看能否再超越现成模型。

- **训练数据**：`scripts/build_finetune_data.py`。合成查询（百炼 deepseek 生成，3 条/篇）+ 旧 synthetic_queries.csv，共 **14,595 条(query→正例)对、4,860 篇**；每条用当前 bge-large 挖 4 个难负例（过滤近重复 sim>0.92、同理论）。**562 对金标的论文全部排除**（防泄漏）。
- **微调**：Colab T4，`colab/fine-tuning/06_finetune_bge.ipynb`。MNRL（in-batch + 4 难负例），BATCH=4、max_len=256、2 epoch、lr=2e-5、梯度检查点。查询加 bge 前缀、文档不加（与生产一致）。产物 `whoiskiwi/bge-large-is-finetuned`（1024 维，结构同基座）。self-check：val recall@10（val 池内）=0.870。
- **公平再池化**：微调版 top-10 得 **27 个金标外新候选**，deepseek+qwen 判定 22 个、5 个分歧人工裁决 → **11 个相关补入**,562 → **573 对**（备份 gold.csv.*.bak）。两模型 top-10 均已入池判定 → 对称公平。

**公平金标（573 对）重排名：**

| 模型 | nDCG@10 | recall@10 | MRR@10 |
|------|---------|-----------|--------|
| **whoiskiwi/bge-large-is-finetuned** | **0.957** | **0.541** | 1.000 |
| BAAI/bge-large-en-v1.5（④ 的生产模型） | 0.954 | 0.537 | 1.000 |

- 在旧 562 金标上微调版被低估为 0.933（自池化偏差）；去偏后 **0.957，小幅胜出且无一项更差**。
- **结论：微调有效但处于平台期**——基座已近天花板（MRR=1.000、nDCG≈0.95），合成查询与评测查询同源、难负例由基座自挖、评测仅 30 查询,真实增益被噪声淹没。差距在噪声范围内,实为"略优"。
- 仍选为生产：既然公平评测不输反略赢且域适应,上线微调版。`config.SEARCH_MODEL=whoiskiwi/bge-large-is-finetuned`；`papers_embeddings.npy` 换为微调向量（旧 bge-large 向量备份 .bge-large.bak）；`check_search_quality.py` 基线 0.957/0.541/1.000。
- 判定存档：pool_ft_to_judge.csv、judgment_ft_pool.tsv、judgment_ft_flagged.csv。
- 想要更大提升需：真实用户查询(非合成)、评测扩到 100+ 查询、更难的负例,或更弱但更有空间的基座。

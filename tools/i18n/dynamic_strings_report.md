# 动态字符串核查清单（dynamic strings audit）

- 全库 `[+ var +]`（不含 `: qdisplay`）纯标识符变量：**167** 个；其中被赋值为英文字符串字面量的变量：**24** 个。
- 去重后需要本地化映射的英文取值：**69** 个（`dynamic_strings.json`）。
- 含复杂表达式的 `[+ expr +]`（非单一变量名，需人工确认）出现于 1 个文件。

## 映射方案

`[+ var +]` 的值在引擎中作为独立字符串项交给 `window.displayText()`。zh-CN 运行时（`out/html/i18n_zh.js`）仅在**整项文本与下表英文取值完全相等**时替换为译文；逻辑变量值、`view-if`、`[? if … ?]` 判断全部保持英文原值，因此存档与逻辑零影响。

| 英文取值 | 变量 | 参与逻辑判断 | 建议 | 译文(target) |
|---|---|:--:|---|---|
| `Adenauer` | spd_candidate | 是 |  | 阿登纳 |
| `Adolf Hitler of the NSDAP` | winner_desc | 否 |  |  |
| `Albert Einstein, scientist` | winner_desc | 否 |  |  |
| `Braun` | chancellor,president,spd_candidate | 是 |  | 布劳恩 |
| `Breitscheid` | chancellor | 是 |  | 布赖特沙伊德 |
| `Brüning` | chancellor | 是 |  | 布吕宁 |
| `Bumke (acting)` | president | 是 |  | 布姆克（代理） |
| `Carl von Ossietzky, journalist` | winner_desc | 否 |  |  |
| `Conciliators` | kpd_candidate,kpd_ultimatum_timer | 是 |  | 调和派 |
| `DDP` | ddp_name | 是 | keep | 民主党 |
| `DNVP` | agriculture_minister_party,interior_minister_party,justice_minister_party | 是 | keep | 民族人民党 |
| `DStP` | ddp_name | 是 |  | 国家党 |
| `DVP` | economic_minister_party,finance_minister_party,foreign_minister_party | 是 | keep | 人民党 |
| `Eckener` | spd_candidate | 是 |  | 埃肯纳 |
| `Einstein` | spd_candidate | 是 |  | 爱因斯坦 |
| `Empty` | chancellor | 是 |  | 空缺 |
| `Ernst Thälmann of the KPD` | winner_desc | 否 |  |  |
| `Franz Seldte of the Stahlhelm/DNVP` | winner_desc | 否 |  |  |
| `Gessler` | spd_candidate | 是 |  | 格斯勒 |
| `Goebbels` | nsdap_leader | 否 |  | 戈培尔 |
| `Goring` | president | 是 |  | 戈林 |
| `Großmann (acting)` | president | 是 |  | 格罗斯曼（代理） |
| `Göring` | nsdap_candidate,president | 是 |  | 戈林 |
| `Heinrich Mann, writer` | winner_desc | 否 |  |  |
| `Hermann Göring of the NSDAP` | winner_desc | 否 |  |  |
| `Hindenburg` | president | 是 |  | 兴登堡 |
| `Hitler` | chancellor,nsdap_candidate,nsdap_leader | 是 |  | 希特勒 |
| `I` | agriculture_minister_party,chancellor_party,economic_minister_party,finance_minister_party,foreign_minister_party,interior_minister_party,justice_minister_party,labor_minister_party,reichswehr_minister_party | 是 |  | 无党派 |
| `Juchacz` | spd_candidate | 是 |  | 尤哈茨 |
| `KPD` | chancellor_party,enemies | 是 | keep | 德共 |
| `Konrad Adenauer of the Center Party` | winner_desc | 否 |  |  |
| `Kurt Schumacher of the SPD` | winner_desc | 否 |  |  |
| `Mann` | spd_candidate | 是 |  | 海因里希·曼 |
| `Marie Juchacz of the SPD` | winner_desc | 否 |  |  |
| `Marx` | chancellor | 是 |  | 威廉·马克思 |
| `Munzenberg` | president | 是 |  | 明岑贝格 |
| `Müller` | chancellor | 是 |  | 米勒 |
| `Münzenberg` | kpd_candidate,president,spd_candidate | 是 |  | 明岑贝格 |
| `NSDAP` | chancellor_party,enemies | 是 | keep | 纳粹党 |
| `Ossietzky` | spd_candidate | 是 |  | 奥西茨基 |
| `Otto Braun of the SPD` | winner_desc | 否 |  |  |
| `Otto Gessler, independent formerly of the DDP` | winner_desc | 否 |  |  |
| `Papen` | chancellor | 是 |  | 帕彭 |
| `SPD` | agriculture_minister_party,chancellor_party,economic_minister_party,finance_minister_party,foreign_minister_party,interior_minister_party,justice_minister_party,labor_minister_party,reichswehr_minister_party | 是 | keep | 社民党 |
| `Schleicher` | chancellor | 是 |  | 施莱歇尔 |
| `Schumacher` | spd_candidate | 是 |  | 舒马赫 |
| `Seldte` | nsdap_candidate | 是 |  | 泽尔特 |
| `Severing` | interior_minister | 否 |  | 泽韦林 |
| `Thalmann` | president | 是 |  | 台尔曼 |
| `Thälmann` | chancellor,kpd_candidate,president,spd_candidate | 是 |  | 台尔曼 |
| `Wels` | chancellor | 是 |  | 韦尔斯 |
| `Willi Münzenberg of the KPD` | winner_desc | 否 |  |  |
| `Wirth` | chancellor,interior_minister | 是 |  | 维尔特 |
| `Z` | agriculture_minister_party,chancellor_party,economic_minister_party,finance_minister_party,foreign_minister_party,interior_minister_party,justice_minister_party,labor_minister_party | 是 |  | 中央党 |
| `Z ` | chancellor_party | 是 |  | 中央党 |
| `anti-democratic parties` | enemies | 是 |  | 反民主政党 |
| `bourgeois parties` | enemies | 是 |  | 资产阶级政党 |
| `centrist` | ideology | 是 |  | 中派 |
| `democratic` | major_curriculum,minor_curriculum | 是 |  | 民主教育 |
| `far right` | enemies | 是 |  | 极右翼 |
| `humanist` | major_curriculum,minor_curriculum | 是 |  | 人文教育 |
| `labor` | ideology | 是 |  | 劳工派 |
| `left` | ideology | 是 |  | 左派 |
| `reformist` | ideology | 是 |  | 改良派 |
| `scientific` | major_curriculum,minor_curriculum | 是 |  | 科学教育 |
| `the independent republican candidate Hugo Eckener` | winner_desc | 否 |  |  |
| `traditional` | major_curriculum,minor_curriculum | 是 |  | 传统教育 |
| `vocational` | major_curriculum,minor_curriculum | 是 |  | 职业教育 |
| `von Keudell` | interior_minister | 否 |  | 冯·科伊德尔 |

## 别名赋值（值来自另一个变量，需确认被引用变量的取值已覆盖）

- `agriculture_minister_party` ← `ddp_name`
- `chancellor` ← `nsdap_leader`
- `economic_minister_party` ← `ddp_name`
- `justice_minister_party` ← `ddp_name`
- `kpd_candidate` ← `spd_candidate`
- `next_election_year` ← `year`
- `old_chancellor` ← `chancellor`
- `president` ← `nsdap_candidate`, `winner`

## 代码块中直接写入 DOM / 弹窗的运行时英文（需前端层处理）

- `source/scenes/custom_difficulty.scene.dry:68` `alert("Annual income must be greater than 0 in historical mode - setting to 1.");`
- `source/scenes/library.scene.dry:440` `//document.getElementById('election_history').innerHTML = svg.outerHTML;`

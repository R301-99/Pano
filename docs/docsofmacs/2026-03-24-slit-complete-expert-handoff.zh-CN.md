# slit 项目完整专家交接总档案

日期：`2026-03-24`

仓库：`slit`

文档定位：

- 这是面向专家、后续主责维护者、架构评审者的总档案
- 目标不是替代所有历史文档，而是把整个项目从起点到当前的事实、判断、演化、边界和现状收口成一份可独立阅读的主文档
- 本文既覆盖 `async_comm` 时代的 1.0 / 2.0 背景，也覆盖 `slit` 作为新仓库独立后的全部关键细节

适用读者：

- 第一次接手 `slit` 的工程师
- 需要理解该项目全貌的专家
- 准备继续定义 `FACT` 或重建流水线的人
- 需要审计“当前到底留下了什么、丢掉了什么、线上跑着什么”的协作者

本文与其他文档的关系：

- 本文是“总档案”
- `docs/history/project-full-journey.md` 偏项目过程
- `docs/history/workspace-change-ledger.md` 偏工作区变化
- `docs/history/project-background-progress-roadmap.md` 偏阶段判断与规划
- `docs/history/source-truth-handoff.md` 偏旧 Source Truth 工程交接
- `docs/history/2026-03-24-fact-conversation.zh-CN.md` 偏当天 FACT 深层讨论

---

## 0. 一句话先把整个项目说清楚

这个项目的起点是：团队想围绕 `async_comm` 梳理一套可信的 API / 依赖 / 架构文档。  
它的第一次落地是：人工维护的 handbook。  
它的第二次尝试是：把依赖梳理、拓扑、模块说明、构建与镜像关系改造成从源码与构建链自动派生的 Source Truth 工程。  
它的第三次转折是：意识到旧 2.0 的价值不在前端壳子，而在更深的 `FACT` 主旨，于是把可继承部分独立迁出，形成了新的仓库 `slit`。

如果再浓缩成一句话：

**`slit` 是从 `async_comm` 的 Source Truth 实验中抽离出来的结构工程仓库，它保留手工基线、继承自动事实链、丢弃旧重前端，并逐步把项目重心收敛到 `FACT` 这类可查询、可验证、可递归细化的仓库真相层。**

---

## 1. 版本脉络：1.0、2.0、2.1 到底分别是什么

### 1.1 1.0：人工整理的 handbook 基线

1.0 不是失败物，而是当前必须被保护的历史基线。

它的特点：

- 主要是人工整理
- 表达能力有限
- 不够自动化
- 但可读、可用、稳定
- 在没有事实层之前，它承担了真实的信息承载作用

当前对 1.0 的共识是：

- 它是基线，不是包袱
- 必须存档，不能丢
- 不能因为追求工程化就把它破坏掉

`slit` 当前已经把它按运行态快照形式归档在：

- `archives/legacy-handbook/2026-03-24/`

其中保留了：

- 远端站点根目录快照
- 旧服务脚本
- 文件清单与校验记录

当前快照说明见：

- `archives/legacy-handbook/2026-03-24/README.md`

### 1.2 2.0：Source Truth / Repository Intelligence 实验

2.0 的方向是对的，但包装过冲。

它真正做成的事情包括：

- 从 Makefile dry-run 派生 `compile_commands.json`
- 从源码、Makefile、Dockerfile、flags、routes、topics 中提取结构事实
- 生成 `graph.v1.json`、`coverage.v1.json`、`validation.v1.json`
- 从统一事实层派生依赖清单、模块 fact sheet、拓扑 JSON
- 做前端工作区、图谱页、部署产物、归档链

2.0 的根本价值：

- 把“人工看代码整理依赖”推进到“源码自动吐结构事实”
- 让结论变得更客观、可量化、可校验、可回溯

2.0 的根本问题：

- 过早把自己包装成了较重的前端产品
- 前端壳子抢走了对底层事实链的关注
- 消费层和真相层纠缠过深
- 项目更容易被误解成“文档站 / 图谱站”，而不是“仓库事实基础设施”

后来我们对 2.0 的最终判断非常明确：

- 值得继承的是后端事实链、数据生成链、证据链思路
- 应该丢掉的是旧重前端壳子及其主导身份

### 1.3 2.1：不是平台扩张，而是把主旨想明白

`slit` 当前被理解为 `2.1`，而不是一个轻率命名的 `3.0`。

2.1 的主要目标不是：

- 马上支持所有仓库
- 马上定死最终产品名和最终主线
- 再次做一个过重的产品壳

2.1 的目标是：

- 把 2.0 到底做出了什么说清楚
- 把应该保留的思想和偶然写法剥离开
- 让 `FACT` 逐渐浮现为项目本体
- 让 viewer、报告、Agent 上下文都退回消费者身份

---

## 2. 项目最初的起点：为什么一份“依赖文档”会演化成整个工程

项目最初并不复杂。

起因是要梳理 `async_comm` 某些在线服务，尤其是 email / calendar / scheduler 一类服务的核心 API 依赖关系，并建立一套可信的说明材料。

真正进入代码库后，很快碰到了三个现实问题：

1. `async_comm` 不是一个普通仓库，而是一个大型 C++17 + Makefile 单体异步系统，内部耦合复杂、服务链路复杂、消息链复杂。
2. 现有文档并不是空白，而是已经有一套手工文档、旧站点、旧拓扑页和大量历史材料。
3. 如果继续靠人工逐项核对，文档可信度、维护成本、更新速度都会立刻触顶。

于是，问题从“补一份文档”升级成了：

- 如何确定什么是可信真相
- 如何从代码和构建系统自动获得真相
- 如何让文档、报告、图都共享同一真相源

这是整个项目第一次本质性扩张。

---

## 3. 第一轮关键发现：旧资产不是没价值，而是不够可信

项目在编码之前经历了一轮非常彻底的审阅期。

这轮审阅的对象包括：

- `async_comm` 现有文档库
- 旧 handbook 前端
- 旧拓扑页面
- 代码库的真实模块结构
- 构建脚本与 Dockerfile
- 现有说明和代码事实之间的偏差

审阅期的重要发现包括：

- 旧文档库有价值，不能一把火推倒
- 旧前端和拓扑有展示价值，但它们并不建立在统一的源码事实之上
- 文档内部存在事实冲突、锚点失效、计数口径不统一、链接失效等问题
- 如果继续靠人工维护，很快会再次漂移

这轮发现直接逼出了新的设计前提：

**说明性内容可以保留为 overlay，但真相层不能继续由手工文档承担。**

---

## 4. 第二轮关键转变：从“继续整理”到“自动生成结构事实”

项目最重要的转折点，是有人提出：

**与其继续人肉核对，不如让代码和构建链自己吐出结构。**

这个判断非常重要，因为它把项目从文档生产转向了事实生产。

这里形成了几条后来长期有效的原则：

- 客观事实自动抽取
- 解释性文字保留为 overlay
- 图、文档、报告都从同一事实层派生
- 每条高价值结论都尽量带证据回链

这时项目还没完全叫 `FACT`，但 `FACT` 的胚胎已经出现了。

---

## 5. 业界调研与工程判断：为什么 2.0 不是胡做的

在走向自动生成之前，项目并没有直接乱写，而是做过几轮有针对性的技术判断。

内部得出的关键工程结论包括：

- C/C++ 的高可信提取主干离不开真实构建上下文
- `compile_commands.json` 对于 `async_comm` 这种 Makefile 仓是非常关键的起点
- 单靠 Doxygen / `clang-doc` 这类工具不足以表达构建、镜像、topic、route、部署单元等架构层事实
- Tree-sitter 一类工具更适合补充提取、增量结构和视图辅助，而不适合作为最终真相源
- 拓扑图不能再手工维护节点和边，必须转向由事实层派生

后来在更深的 FACT 讨论里，又引入了更高层的外部参考：

- Google ADK 关于 richer stateful system 和 compiled view 的上下文架构判断
- Kythe 关于语言无关、可寻址、可互操作图的思想
- SCIP 关于索引协议化的方向
- CodeQL 关于“提取数据库 -> 查询 -> 解释”的模型

这批材料没有直接决定 2.0 的具体代码写法，但深刻影响了我们后来对 `FACT` 的重新理解。

---

## 6. 2.0 的具体工程骨架：它当时到底做出了什么

### 6.1 单一真相源：`graph.v1.json`

2.0 的核心设计是：

- `compile_commands.json`
- `graph.v1.json`
- `coverage.v1.json`
- `validation.v1.json`

其中 `graph.v1.json` 是中心。

它承载：

- `entities`
- `facts`
- `summaries`

所有报告、模块页、拓扑图、viewer 聚合数据都围绕它派生。

### 6.2 事实模型

每条事实至少包含：

- `subject`
- `relation`
- `object`
- `source_file`
- `source_symbol`
- `source_line`
- `extractor`
- `confidence`
- `source_class`

这意味着系统不是只保存“结论”，还保存：

- 结论来自哪
- 由什么提取器抽取
- 置信度是什么
- 属于源码、构建还是其他来源

### 6.3 抽取层

2.0 的抽取层大致包括：

- 根 Makefile target 与子目录映射
- Makefile dry-run 派生 `compile_commands`
- Dockerfile 提取 image / artifact / build target 关系
- 源码中 `#include`、flag usage、dispatcher route、topic usage 等结构模式

### 6.4 派生层

事实层之上派生出：

- 模块 fact sheet
- 依赖清单
- 全拓扑 JSON
- API 拓扑 JSON
- 站点聚合数据
- 阶段归档

### 6.5 校验层

为了让“自动生成”不沦为“自动堆垃圾”，2.0 还做了校验链：

- graph 字段完整性
- topology dangling edge 检查
- coverage compile gap 检查
- markdown 表格漂移检查

---

## 7. 为什么 2.0 必须拆：问题不在有没有价值，而在结构混乱

旧 2.0 不能继续直接领跑，并不是因为它没做出东西，而是因为它把几个本该分层的东西揉在了一起：

- 真相层
- 解释层
- 视图层
- 部署层
- 产品身份

这种揉合的后果是：

- 前端壳子遮蔽了事实层价值
- 部署和入口争议消耗了本该用于定义本体的问题空间
- 代码和产物长期嵌在 `async_comm` 里，仓库边界不干净
- 历史材料、生成产物和源仓代码缠绕在一起

所以后来的拆分，不是要否定旧工作，而是要“救出真正值钱的部分”。

---

## 8. `slit` 的诞生：隔离、继承、清理

`slit` 的诞生，是这一轮工程里最关键的结构动作。

它的原则非常简单：

- 保住 1.0 手工 handbook 基线
- 抽走 2.0 可复用的事实链和历史材料
- 丢掉 2.0 的旧前端主身份
- 不再把生成产物写回源仓

当前 `slit` 的配置和边界由：

- `workspace.toml`
- `docs/isolation-plan.md`
- `docs/architecture.md`

共同说明。

`workspace.toml` 当前定义了两类源输入：

- `async_comm`：代码源
- `async_comm_ops`：未来运维/运行态输入

并额外记录 legacy handbook 的远端位置：

- `dex@10.100.112.154:/home/dex/async_comm_site`
- `dex@10.100.112.154:/home/dex/async_comm_legacy_service/legacy_handbook_server.py`

这让 `slit` 从一开始就不是“寄生目录”，而是一个独立工程。

---

## 9. 当前 `slit` 仓库到底有什么

截至本文撰写时，`slit` 仓库主要由以下部分组成。

### 9.1 核心流水线

目录：

- `pipeline/async_comm/`

核心文件：

- `generate_all.py`
- `generate_compile_commands.py`
- `build_graph.py`
- `validate.py`
- `write_archive.py`
- `render_viewer.py`
- `catalog.py`
- `layout.py`
- `focus.py`

职责划分：

- `generate_compile_commands.py`
  从 Makefile dry-run 等输入构建 `compile_commands.json`
- `build_graph.py`
  生成 `graph.v1.json`、`coverage.v1.json`、模块报告、拓扑 JSON
- `validate.py`
  校验 graph / topology / coverage / markdown 结构
- `write_archive.py`
  写归档元数据
- `render_viewer.py`
  生成工程化 auto-view
- `focus.py`
  保存 Calendar 2.1 焦点模块与视角规则

### 9.2 主 viewer

目录：

- `viewer/`

文件：

- `index.html`
- `app.js`
- `graph.html`
- `graph.js`
- `README.md`

当前原则：

- 主 viewer 手写
- 直接读取构建产物
- 作为固定式阅览器存在
- 自动工程化 viewer 保留为副入口

### 9.3 工程化 auto-view

生成位置：

- `build/async_comm/viewer/`

它不是主前端，而是保留下来的副入口 / 树洞式入口，用于直接看工程化生成页面。

### 9.4 overlay 与历史

历史和旧文档不再散落在源仓，而是被聚拢到：

- `overlay/async_comm/`
- `docs/history/`

其中：

- overlay 负责保留说明层资产
- history 负责保留过程记录、旧交接、旧 roadmap、当日 FACT 讨论等

### 9.5 legacy baseline archive

保存在：

- `archives/legacy-handbook/2026-03-24/`

作用：

- 保存 1.0 手工基线
- 避免后续清理或重构误删旧手册
- 保留现实可用基线，作为审计和回退依据

---

## 10. 当前 `slit` 的运行方式与部署方式

### 10.1 本地运行

最小本地构建入口是：

```bash
cd /Users/DexGai/Code/slit
python3 pipeline/async_comm/generate_all.py
```

生成产物落在：

- `build/async_comm/`

当前关键统计为：

- `compile_commands_count = 2037`
- `modules = 33`
- `entities = 4206`
- `facts = 13912`
- `validation issues = 0`

### 10.2 当前远端部署

当前远端服务已经不是旧 handbook，而是 `slit` 自己的站点服务。

截至本文撰写时核验到的远端状态：

- 主机：`dex@10.100.112.154`
- 站点目录：`/home/dex/slit_site`
- 服务脚本：`/home/dex/slit_site_service/slit_site_server.py`
- 运行进程：`python3 /home/dex/slit_site_service/slit_site_server.py`
- 监听端口：`9090`
- 响应头：`Server: SlitSite/2.1 Python/3.10.12`

当前服务脚本在仓库中的对应实现是：

- `deploy/slit_site_server.py`

其特点：

- 根路由默认指向 `viewer/index.html`
- 文件服务限定在站点根目录内
- 支持静态文件与 JSON / JS 返回
- 默认 `Cache-Control: no-store`

### 10.3 当前可访问页面

截至本文撰写时可用页面包括：

- `/`
  手写主 viewer
- `/viewer/graph.html`
  手写 graph 视图
- `/build/async_comm/viewer/index.html`
  自动生成的工程化 viewer

---

## 11. 当前 git 历史与已知关键提交

当前 `slit` 可见的关键提交包括：

- `932395f`
  Initial commit
- `f6c947f`
  Bootstrap slit with isolated async_comm pipeline and archives
- `a0bd7d3`
  Add handwritten slit frontend with generated auto-view side entrance
- `b69b8c8`
  Enlarge slit typography and add engineering graph view
- `b9005fd`
  Clarify FACT core artifact and viewer boundary
- `88b0679`
  Refine FACT direction and non-manual boundary
- `4a110d7`
  Archive full FACT discussion record for 2026-03-24
- `9b6e3f7`
  Expand FACT discussion archive and add Chinese edition

这些提交基本对应了当前 `slit` 的几个明显阶段：

1. 独立建仓
2. 抽取链迁移
3. 主 viewer 建立
4. graph 视图与展示层微调
5. `FACT` 作为主产品的定位修正
6. 当日关键思想讨论入档

---

## 12. FACT 讨论为什么是今天最重要的思想资产

`2026-03-24` 这场 FACT 讨论，改变了项目对自身的理解方式。

在那之前，项目很容易被理解成：

- 一套自动生成文档链
- 一个图谱 viewer
- 一个重前端的知识工作区
- 一次文档站重构

而讨论之后，更深的共识开始浮现：

- `FACT` 不是报告
- `FACT` 不是 markdown
- `FACT` 不是前端页面
- `FACT` 也不只是当前 parser / rule 组合的输出
- `FACT` 应该被理解为仓库的结构化、确定性、可查询、可递归细化的真相层

更关键的一句判断是：

**Context 不应该被当成一坨拼接出来的 prompt，而应该被当成一个 richer stateful system 上按需编译出来的 compiled view。**

把这句话翻译成 `slit` 的语言就是：

- `FACT` 是 richer stateful system
- Agent 的上下文是从 `FACT` 中切出来的 compiled view
- viewer 是从 `FACT` 中切出来的 compiled view
- 报告也是从 `FACT` 中切出来的 compiled view

这使得项目的重心第一次真正从“文档 / 页面”上升到了“状态架构 / 真相层设计”。

这一整段思想讨论的完整记录已经存档在：

- `docs/history/2026-03-24-fact-conversation.md`
- `docs/history/2026-03-24-fact-conversation.zh-CN.md`

---

## 13. 当前对 FACT 的最佳理解

### 13.1 FACT 不是单文件，而是一种结构

当前对 FACT 的理解已经明显超出“生成一个 graph.json”的阶段。

更准确地说，FACT 是：

- 版本化快照
- 可查询状态
- 证据图
- 递归寻址空间
- 可派生多种视图的语义底座

### 13.2 FACT 的长期目标

长期上，FACT 应该具备：

- `versioned snapshot` 能力
- `queryable artifact` 能力
- `recursive graph of entities, relations, and evidence` 能力
- `compiled view` 能力
- `diff` 与时间比较能力
- 未来接入 `async_comm_ops` 后的跨层闭环能力

### 13.3 非人工边界

目前已经明确区分出几层：

1. source-backed facts
2. deterministic derived facts
3. extraction adapters
4. overlay

其中：

- 1 和 2 才应视为 FACT core
- 3 是允许存在的工程辅助层，但不是仓库真相本体
- 4 是说明层，不得重新定义核心真相

这也解释了为什么当前 2.1 仍是原型阶段：

- 它已经能吐出非人工产物
- 但当前流水线仍然混合了不少 adapter 级手写规则
- 因此现在还不能把当前代码实现等同于理想 FACT

### 13.4 递归化与信息论目标

在更深入的讨论中，FACT 的理想形态被进一步抬高：

- 它应该尽可能吸收仓库特有的信息量
- 其表示法应该能从 repo 一路递归到 module、file、type、function、甚至 symbol / statement / edge
- 如果未来仅凭理想 FACT 就要换语言重写整个仓库，那么 FACT 之外剩余所需信息应主要收敛到：
  - 目标语言 / 运行时语义
  - 外部契约
  - 非功能约束
  - 验收判据

这是很高的目标，但它给出了一个极重要的判断准绳：

**一个更好的 FACT，不只是“写得更漂亮”，而是能把更多 repo-specific entropy 从代码和人脑里吸收进结构化状态体。**

---

## 14. 当前什么最值得保留，什么应当明确丢掉

### 14.1 必须保留

- 1.0 manual handbook archive
- `slit` 独立仓库身份
- `workspace.toml` 的多输入源思路
- 当前事实生成链
- graph / coverage / validation / archive 产物模型
- hand-written main viewer
- generated engineering auto-view 作为副入口
- `docs/history/` 中的完整历史和讨论记录

### 14.2 不应复活

- 旧 2.0 前端壳子作为主产品身份
- 让前端重新主导项目判断
- 把生成产物再次混回 `async_comm`
- 把 `slit` 重新看作 `async_comm` 的一个子目录

### 14.3 当前不应过早锁死

- 最终产品命名
- 最终 FACT 协议的细节
- 最终主线到底是 Calendar-first 工具还是更广的 context substrate
- 是否要自建 orchestrator 以及做到多大

当前更正确的姿势是：

- 先把真正本体说清楚
- 再逐步定义抽象层和协议层
- 不要被旧实现细节绑架

---

## 15. 当前 Calendar 2.1 焦点及其意义

虽然 `slit` 已经能全仓生成，但当前产品焦点仍刻意收在 Calendar。

这一点记录在：

- `docs/calendar-2.1-scope.md`

当前规则是：

- 全仓生成，不主动裁掉数据
- 但 2.1 的第一决策面只围绕 Calendar
- Mail / Scheduler 可见，但显式 defer

它的意义不是“项目只剩 Calendar”，而是：

- 在没有完全定型前，先选一个足够复杂又足够真实的主战场
- 避免在“解释一切”中失焦
- 用真实案例压测 FACT / viewer / evidence bundle 是否有价值

---

## 16. 当前仍不成熟的地方

专家接手时最需要的不是乐观，而是诚实。

截至本文撰写时，以下部分仍明显不成熟：

### 16.1 当前流水线仍然只是原型

虽然它已经能稳定工作，但它仍然混杂：

- 手写 catalog
- 手写规则表
- 明显依赖 `async_comm` 当前仓库结构
- 还没有真正协议化

### 16.2 symbol / function 级事实远未完善

目前系统更强的是：

- module
- route
- flag
- topic
- binary / image
- dependency

而不是完整的：

- call graph
- precise function-level semantic graph
- rich symbol database

### 16.3 viewer 只是够用，还不是产品终态

当前 viewer 的定位已经比较健康，但它仍只是：

- 固定阅览器
- 简约消费层
- 供人直观看产物与图的界面

它不是最终产品定义，也不该抢过本体层的讨论空间。

### 16.4 `async_comm_ops` 还没真正接入

目前它已经作为未来输入源被注册，但还没有进入真正的 runtime/deploy truth lane。

这意味着：

- 当前 FACT 还主要是代码 / 构建层
- 离完整运行态闭环仍有距离

---

## 17. 对专家最重要的现实判断

如果专家只能记住 10 句话，我建议记住下面这些：

1. `slit` 不是文档站，而是从文档站实验中抽离出来的结构工程仓库。
2. 1.0 手工 handbook 是必须保护的基线，已经归档。
3. 2.0 旧工作真正值钱的是事实链和数据链，不是旧前端。
4. 当前 `slit` 的主线不应该被锁死为页面、图或某个 parser 实现。
5. `FACT` 正在从“自动生成产物代号”上升为“仓库真相层代号”。
6. context 不应被看成 prompt 拼接，而应被看成 richer stateful system 上的 compiled view。
7. 当前 pipeline 可用，但只能算原型。
8. 当前 `slit` 已独立建仓、已可部署、已具备现实产物统计和运行态。
9. 当前最应保护的是结构判断、边界判断和历史资产，而不是过度追逐实现细节。
10. 如果未来重建流水线，应该继承的是 FACT 的结构主旨，而不是当前脚本的所有具体写法。

---

## 18. 建议专家的阅读顺序

如果专家第一次接触本项目，建议按这个顺序阅读：

1. 本文  
2. `README.md`
3. `docs/architecture.md`
4. `docs/history/source-truth-handoff.md`
5. `docs/history/project-full-journey.md`
6. `docs/history/workspace-change-ledger.md`
7. `docs/history/project-background-progress-roadmap.md`
8. `docs/history/2026-03-24-fact-conversation.zh-CN.md`
9. `docs/calendar-2.1-scope.md`
10. `pipeline/async_comm/` 下核心脚本

如果专家更关心代码而不是故事，建议阅读：

1. `pipeline/async_comm/generate_all.py`
2. `pipeline/async_comm/generate_compile_commands.py`
3. `pipeline/async_comm/build_graph.py`
4. `pipeline/async_comm/validate.py`
5. `workspace.toml`
6. `viewer/index.html`
7. `viewer/graph.html`
8. `deploy/slit_site_server.py`

---

## 19. 当前事实核验摘要

截至本文撰写时，已核验到的当前状态包括：

- 仓库：`slit`
- 本地配置：
  - `async_comm` 作为代码源
  - `async_comm_ops` 作为未来 ops 源
- 当前 build 统计：
  - `compile_commands = 2037`
  - `modules = 33`
  - `entities = 4206`
  - `facts = 13912`
  - `validation issues = 0`
- 当前远端服务：
  - `/home/dex/slit_site_service/slit_site_server.py`
  - `0.0.0.0:9090`
  - `HTTP 200`
  - `Server: SlitSite/2.1 Python/3.10.12`

这些事实说明：

- `slit` 已不是纸面概念
- 它已经是一个能本地构建、能生成产物、能部署、能被实际访问的独立工程
- 同时，它的思想核心又远远超出当前这套原型实现

---

## 20. 本文的最终结论

`slit` 的真实价值，不在于它“已经完成了一个漂亮产品”，也不在于“它已经拥有终极架构”。

它的价值在于：

- 它已经把旧 2.0 的可继承核心救了出来
- 它已经为 FACT 提供了第一个现实承载体
- 它已经把 viewer、history、archive、pipeline、deploy 分层理顺到一个可继续思考的位置
- 它已经让项目第一次能够以“仓库真相层 / 状态架构”的语言被讨论

因此，今天的 `slit` 应被理解为：

**一个已经落地的 2.1 结构工程仓库，以及一个正在被认真命名和认真思考的 FACT 雏形。**

它既不是空想，也还不是终局。  
但正因为如此，它非常值得被专家认真看待。


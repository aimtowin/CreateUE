# createUE

为虚幻引擎性能优化视频整理的一套七步制作流程。它把课件、真实配音、字幕、镜头和成片放在同一条时间线上。默认交付 3440 × 1440、60 fps、带单行字幕和立体声配音的 MP4。

**当前版本 v3.0.1** 增加母带语速验收。同一音色和倍率也会产生局部快慢差异。新流程在选镜前检查每一次补录的前后速度、整轨内部变化和实际听感。

[下载技能包](https://github.com/aimtowin/CreateUE/releases/download/v3.0.1/createUE-v3.0.1.zip) · [七步工作流](createUE/SKILL.md) · [更新记录](CHANGELOG.md) · [历史版本](https://github.com/aimtowin/CreateUE/tags)

## 在本机使用

下载上方 ZIP 并解压，将整个 `createUE` 文件夹放入支持 SKILL.md 的客户端个人技能目录。确认入口是 `createUE/SKILL.md`，旁边保留 `references` 和 `scripts`。已安装同名技能时先备份，避免加载到旧版。也可通过 Git 获取固定版本。

```powershell
git clone --branch v3.0.1 --depth 1 https://github.com/aimtowin/CreateUE.git
Set-Location CreateUE
Get-ChildItem -LiteralPath .\createUE
```

使用 OpenViking 时可把 Release 中的 ZIP 安装到个人技能库，回读入口及两个子目录。已有同名本地版本可能优先加载。使用前检查版本号。

示例请求

> 按 createUE 流程准备本期。对照上期末段、项目资料和最新排期，列出能从抓帧验证的结论与还缺的材料。先做到第二步，给我可修改的图文参考稿。

> 第三步已经锁稿。请用冰糖配音并核查语速，交付逐句时间轴和单行 SRT，先别渲染。

## 每一步交什么

| 步骤 | 输入与动作 | 交付或停止条件 |
|---|---|---|
| 1 对齐范围 | 核对本地资产、上期结尾、项目基线与授权的记忆库 | 范围表、证据及缺口 |
| 2 参考稿 | 先讲怎样到达目标界面，再展示发现和反例 | 采用原有口吻的图文课件 |
| 3 锁稿 | 双语课件与自然口播逐段核对 | 确认两稿并留存摘要，后续不可自行改稿 |
| 4 配音 | 远端合成或使用获准母带，核对内容、响度、语速与停顿 | WAV、逐句 JSON、可读表、单行 SRT、语速验收记录 |
| 5 选镜 | 图卡每镜三组候选、实机操作、创作者自制素材 | 确定所有镜头起止与素材，不开渲染 |
| 6 转场 | 为每对相邻镜头选择转场或自然承接 | 不改变总帧数的接缝表 |
| 7 成片 | 获准后目检静帧、渲染、拼接、复听与抽帧 | 完整视频、分镜、终检数据和可重建工程 |

## 先试运行检查脚本

检查脚本只需要 Python 3.9 或更高版本的标准库。从仓库根目录运行以下命令。测试使用临时合成数据，无需配音服务或项目文件。

```powershell
python -B -m unittest discover -s tests -v
python createUE/scripts/check_timeline.py --help
python createUE/scripts/check_pace.py --help
```

实际项目先做第四步时间轴检查，再做语速筛查。下面假设项目根目录为 EP。将逐句文件名换成自己的文件，按 [语速验收说明](createUE/references/pace.md) 准备来源表。

```powershell
python createUE/scripts/check_timeline.py EP --stage 4 --timeline EP/逐句.json
python createUE/scripts/check_pace.py EP --timeline EP/逐句.json --plan EP/qa/pace_plan.json --out EP/qa/pace_report.json
```

首次语速检查返回 2 表示等待复听。修正问题并复听最终母带后，再带 `--review EP/qa/pace_review.json` 运行。第五、六步预检会重新校验这份记录。录音或时间轴变化会使旧记录失效。脚本无法自动判断音色、语义或自然重音。

## 配套环境与边界

- [稿件和配音](createUE/references/voice.md) 说明锁稿、发音修复、波形对齐和 JSON 字段。示例音色为冰糖。可改为已授权服务或直接提供合格母带。
- [选镜与交付](createUE/references/production.md) 说明画框坐标、局部动效、字幕位置、时间轴和归档规则。默认奶白画框源于本系列，迁移其他系列前先明确风格。
- [中篇复盘](createUE/references/middle.md) 记录一次真实案例的取舍与失误。镜头比例、读数和时长只适用于这次制作。
- 使用完整流程还需自行配置文档工具、项目素材、授权的资料库与 TTS、镜头卡库和渲染环境。参考实现使用 Remotion、Node.js、FFmpeg 和 ffprobe。录屏需要可操作的目标窗口及相应授权。
- 仓库提供技能说明、检查脚本和测试。没有附带个人记忆库、服务凭据、第三方镜头卡源码、商用工程、抓帧文件、配音或视频。启动技能不会自动安装这些依赖，也不会自动发布作品。

## 项目目录

```text
CreateUE/
  createUE/
    SKILL.md
    references/
      voice.md
      pace.md
      production.md
      middle.md
    scripts/
      check_timeline.py
      check_pace.py
  tests/
    test_pace.py
  CHANGELOG.md
  README.md
```

历史快照按可核实资料顺序导入。公开副本已移除个人绝对路径和私有配置引用。提交日期为归档日期，制作日期和版本来源见更新记录。

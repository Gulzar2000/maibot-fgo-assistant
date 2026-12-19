# 第三方来源

今日运势使用 STAR影法師 的 [Fate 塔罗牌](https://fgogamemeister.com/archives/18019041.html)，皇帝和月亮取自[作者合图](https://pbs.twimg.com/media/D5e09zvU8AAHKV4?format=jpg&name=orig)。卡面随仓库内置于 `res/star_tarot/`，未确认再分发许可，不包含在代码 MIT 许可中。大阿尔卡纳静态释义内置于 `res/tarot_meanings.json`，摘自 [MaiBot-Tarots-Plugin](https://github.com/A0000Xz/MaiBot-Tarots-Plugin)（`AGPL-v3.0-or-later`，上游数据源自 FloatTech/zbpdata）的 `tarots.json`，并修正倒吊人逆位错字“无畏的牺牲”→“无谓的牺牲”。

- 原始抽卡项目：[kcn3388/fgogacha](https://github.com/kcn3388/fgogacha)。保留原作归属；整理时未在其 master 分支发现根目录 LICENSE 或 LICENSE.txt，不能将本仓库新增代码的 MIT 声明视为对原作的重新授权。
- 游戏协议辅助模块来自 [ayamedog/fgo-stat-exporter](https://github.com/ayamedog/fgo-stat-exporter)，其 MIT 许可证和来源提交分别保留于 [gacha/account_protocol/LICENSE](gacha/account_protocol/LICENSE)、[UPSTREAM.md](gacha/account_protocol/UPSTREAM.md)。
- 游戏图像与角色版权属于 TYPE-MOON / FGO PROJECT 等原权利人，不包含在代码 MIT 许可中。素材来源见 [出率图素材](res/rate_chart/SOURCES.md)、[召唤背景](res/summon_background.source.md)。
- 从者图鉴的宝具图标来自 Atlas Academy 游戏素材，与 Chaldea 从者网格使用同一文件。[素材来源](https://static.atlasacademy.io/JP/Terminal/Info/CommonUIAtlas/icon_nplv.png)
- 从者图鉴的冠位职阶徽章位于 `res/box_grand`，使用 Chaldea 引用的 Atlas Academy 游戏素材。[冠位 Saber 徽章示例](https://static.atlasacademy.io/JP/ClassIcons/class3_10001.png)
- 公共数据来自 Atlas Academy、Chaldea、Mooncell 及效率剧场。数据来源与哈希保留于 `res/gacha_metadata_cn.json`，羁绊计算来源见 [res/bond_sources.md](res/bond_sources.md)。
- 羁绊计算功能参考 [okita27/FGO-bond-quartz](https://okita27.github.io/FGO-bond-quartz/)，使用独立 Python 计算与 Pillow 绘图实现。

第三方依赖继续遵守各自许可证。公开仓库不包含真实账号授权、应用协议密钥、机器人实例绑定密钥或用户结果截图。

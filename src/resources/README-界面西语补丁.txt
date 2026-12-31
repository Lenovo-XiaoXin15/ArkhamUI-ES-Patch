ArkhamUI-New 全量西班牙语本地化补丁（界面／剧情／遭遇卡）
======================================================

一、覆盖范围
------------
本补丁替换游戏内全部面向玩家显示的中文文本（界面、战役剧情、遭遇卡与卡表），
不改动卡号、规则数值、图像资源或存档指纹。

1. 界面与操作显示（8 个 JSON，7,498 条）
   build-data/locale-zh-cn.json     1,521 条（按钮、菜单、弹窗、提示、设置等）
   data/locale-zh.json              3,973 条（操作按钮、菜单、成就、游戏日志等 UI 项）
   data/locale-zh-extra.json          294 条（选项标签、代价说明、战斗日志等）
   build-data/metadata-zh-cn.json     446 条（产品、循环、遭遇牌组显示名称）
   data/campaign-setup-zh.json        736 条（战役设置、章节选项、结局标签）
   data/campaigns-catalog.json        264 条（战役目录、章节、支线、剧本名称）
   data/keyword-tips.json             120 条（40 条关键词提示）
   data/changelog-zh.json             144 条（更新说明）

2. 宿主程序硬编码字符串（ArkhamApp.dll，3,841 条）
   主菜单、设置、牌组工坊、联机房间、存档、检定、教程、弹窗与提示等；
   位于 .NET #US 用户字符串堆，改写 5,494 处 ldstr 引用。
   仅 35 条未改，均为内部正则、中文拼音索引与 Android 路径常量，不向玩家显示。

3. 战役剧情、遭遇卡与卡表（188 个 JSON 文件，88,826 条）
   覆盖 build-data/cards-zh-cn.json、data/locale-zh.json 与 locale-zh-extra.json 的
   全部剧情／日志／设置文本、data/fan-zh-cards.json 与 locale-zh-unofficial.json
   同人剧情、18 个系列卡表、data/cob-cards.json、scenarios/*.json 及主菜单背景数据。
   官方玩家卡采用 es.arkhamdb.com 官方西语术语；其余遭遇卡、剧情卡与叙事文本
   逐条翻译并统一术语（线索=pista、地点=Lugar、毁灭=perdición、恐惧=horror、
   伤害=daño、敌人=Enemigo、遭遇牌库=mazo de Encuentros、密谋=complot 等）。
   仅 14 条中文保留，均为内部开发注释与 1 条正则匹配式，不向玩家显示。

合计：约 12.5 万条界面／剧情／卡牌显示文本全面西语化
（界面 JSON 7,498 条 + DLL 3,856 条 + 剧情／遭遇／卡表 120,380 条，跨层有少量重叠；
磁盘 339,688 条 JSON 字符串中文残留为 0，含开发注释与关键词正则 Sueño(?=\s?[\dX])）。
DLL 中另有 72 条程序内部功能常量保留中文原文：卡文解析正则、中英双语同义词表、
中文拼音搜索索引表与 Android 文件目录常量，均不向玩家显示且不可翻译。

二、安装步骤
------------
重要：请先完全退出游戏再运行补丁（游戏运行时会占用 PCK 与 DLL 文件）。

方式 A（一键安装）：
  双击 install_ui_es.bat，脚本会先预演校验，再写入并自动备份。

方式 B（命令行）：
  python apply_ui_es.py "<客户端目录>" --dry-run    # 只校验，不修改
  python apply_ui_es.py "<客户端目录>"              # 正式安装
  python apply_ui_es.py "<客户端目录>" --restore    # 还原原始文件

默认客户端路径：D:\UserDoc\Downloads\QuarkDownload\ArkhamUI-New-win64
若客户端移动过，请修改 install_ui_es.bat 顶部的 CLIENT 变量，或在命令行传入实际路径。

三、安全机制、PCK 与 DLL 同步
------------
* 游戏有三层优先于磁盘 JSON 的资源来源，本补丁一并处理：
  1) Godot 通过 res://assets/... 加载时优先读取 PCK 内嵌副本。补丁向 诡镇奇谈.pck
     追加西语数据并仅改对应目录条目的偏移/大小/MD5，不改动 PCK 头、目录位置及
     其他条目；全量 19,634 个条目 MD5 校验通过。
  2) 启动器校验 game/patches/0001.pck 的文件大小（72,600,500 字节），任何改写都会
     被判定为过期并移入 updates/stale-patches。补丁将其完整移至该目录并保留备份，
     以避免覆盖主 PCK 中的西语资源。
  3) 主菜单等硬编码文本位于 ArkhamApp.dll 的 .NET #US 用户字符串堆。补丁在元数据
     末尾追加西语字符串、改写对应 ldstr 令牌并扩展 .text 节；原程序集备份为
     ArkhamApp.dll.es-backup，可逐字节还原。
* 写入前自动将原文件复制为 <文件名>.es-backup（约需 2.0 GB 额外磁盘空间）；
  已存在备份时不会覆盖备份，重复运行不会重复追加。
* 每条译文均通过中文残留检查与占位符多重集校验（{{...}}、{0}、<tag>、[icon]、⏎）。
* 校验未通过时中止，不写入任何文件。
* --restore 从 .es-backup 完整还原全部 JSON 资源、PCK 与 DLL。
* 与内置官方卡西语补丁（official-es）互不冲突，可同时安装。

四、术语对照（节选）
------------
  调查员 Investigador        牌组 Mazo              遭遇牌库 Mazo de encuentros
  线索 Pista                 毁灭／厄运 Perdición     混乱袋 Bolsa de caos
  恐惧 Horror                伤害 Daño               行动 Acción
  横置 Agotar                重整 Preparar           支援 Apoyo
  技能检定 Prueba de habilidad  胜利区 Zona de victoria  隐匿 Minicarta oculta
  强制 <b>Forzado</b>        揭示 <b>Revelación</b>   情节卡 Carta de historia
  专家难度 Dificultad Experto  Ultimátum Ultimátum    银暮秘社 Logia del Crepúsculo Plateado

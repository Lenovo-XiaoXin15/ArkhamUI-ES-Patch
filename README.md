# ArkhamUI-New 全量西班牙语本地化补丁

针对 `ArkhamUI-New`（诡镇奇谈 · 新版）客户端的完整西班牙语本地化补丁与一键安装器。
覆盖**界面／操作、战役剧情、遭遇卡、玩家卡与卡表、同人模组与西语重绘卡图**，
磁盘 JSON 资源中文残留为 **0**；安装过程自动备份，支持一键还原。

> 本仓库仅包含本地化补丁脚本与译文资源，不含任何游戏本体、原版卡图或商业素材。
> 请自行准备合法获得的 `ArkhamUI-New` 客户端，在运行安装器前退出游戏。

## 功能概览

| 模块 | 内容 |
|---|---|
| 界面／操作 | 8 个 JSON 共 7,498 条 + `ArkhamApp.dll` 3,856 条硬编码文本（5,511 处 `ldstr` 引用） |
| 战役剧情／遭遇卡／卡表 | 188 个 JSON 共 120,380 条，覆盖序章、场景日志、遭遇卡、剧情卡、同人战役 |
| 官方玩家卡 | 1,983 张卡采用 es.arkhamdb.com 官方西语术语 |
| 同人模组 | `pod-es`、`slh-es`、`yc5-es`（含 70 张原位重绘西语卡图） |
| Godot PCK 同步 | 主包 `诡镇奇谈.pck` 追加 194 个内嵌条目（约 26.95 MB），不改动文件头与目录位置 |
| 一键还原 | 所有修改均生成 `.es-backup`，支持逐字节还原 |

## 使用方式

### 方式一：预编译 exe（推荐）

直接运行 `bin/` 目录下的预编译程序，无需安装 Python 或任何外部文件：

- `bin\ArkhamUI-ES-GUI.exe` —— 图形界面版：自动检测客户端路径，一键安装／预演校验／还原原始中文，带进度条与实时日志
- `bin\ArkhamUI-ES-Installer.exe` —— 命令行版

命令行版支持：

```bat
bin\ArkhamUI-ES-Installer.exe                          :: 直接安装
bin\ArkhamUI-ES-Installer.exe --dry-run                :: 只校验不写入
bin\ArkhamUI-ES-Installer.exe --restore                :: 还原原始中文
bin\ArkhamUI-ES-Installer.exe --client "<客户端目录>"   :: 指定客户端路径
```

### 方式二：源码运行

需要 Python 3.10+（仅标准库，无第三方依赖）：

```bat
python src/all_in_one_es_gui.py                     :: 图形界面
python src/all_in_one_es.py --dry-run               :: 命令行预演
python src/all_in_one_es.py                         :: 命令行安装
python src/all_in_one_es.py --restore               :: 还原
```

打包为单文件 exe：

```bat
pyinstaller --onefile --windowed --name ArkhamUI-ES-GUI ^
  --add-data "src/resources;resources" ^
  --hidden-import all_in_one_es --hidden-import apply_ui_es ^
  --hidden-import apply_story_es --hidden-import patch_pck_es ^
  --hidden-import apply_dll_es --hidden-import patch_dll_es ^
  --hidden-import parse_us_heap src/all_in_one_es_gui.py
```

## 目录结构

```
bin/
  ArkhamUI-ES-GUI.exe     预编译图形界面一键安装器
  ArkhamUI-ES-Installer.exe 预编译命令行一键安装器
src/
  all_in_one_es_gui.py     tkinter 图形界面入口
  all_in_one_es.py         统一安装／还原编排（CLI 入口）
  apply_ui_es.py           8 个界面 JSON 的 path/struct 双模式替换
  apply_story_es.py        全量剧情／卡表 JSON 替换与校验
  patch_pck_es.py          Godot PCK v3 目录解析与追加式更新
  apply_dll_es.py          .NET 用户字符串堆补丁入口
  patch_dll_es.py          PE/CLI 元数据重建与 ldstr 令牌改写
  parse_us_heap.py         #US 堆解析
  resources/               译文映射（43,968 条）与三个西语模组 zip
docs/
  README-界面西语补丁.txt   完整覆盖清单、术语对照与安全说明
```

## 技术要点

1. **PCK 优先级**：Godot 4.5.1 的 `FileAccess::open()` 对 `res://assets/*` 优先读取 PackedData（PCK）而非真实文件系统，因此必须同步内嵌条目。补丁采用「末尾追加新数据 + 仅修改目录条目的 offset/size/MD5」，不改动 PCK 头、目录位置及其他 19,440 个条目。
2. **增量包大小校验**：启动器校验 `game/patches/0001.pck` 的发布大小，改写会被判为过期并移入 `stale-patches`；安装器将其完整退役并保留 `.es-backup`，由主 PCK 统一提供西语资源。
3. **硬编码 UI**：主菜单等文本位于 `ArkhamApp.dll` 的 .NET `#US` 用户字符串堆，不在任何 JSON 或 PCK 中。补丁在元数据末尾追加西语字符串、改写 `ldstr` 令牌并扩展 `.text` 节，同时修正 PE 节布局与 CLI Header。
4. **完整性校验**：每条译文均检查中文残留与占位符／HTML 标签／图标标记／换行数的一致性；安装后全量校验 PCK 条目 MD5 与游戏 JSON 中文残留。

## 术语对照（节选）

| 中文 | 西班牙语 | 中文 | 西班牙语 |
|---|---|---|---|
| 调查员 | Investigador | 线索 | Pista |
| 毁灭／厄运 | Perdición | 恐惧 | Horror |
| 伤害 | Daño | 遭遇牌库 | Mazo de Encuentros |
| 密谋 | Complot | 情节卡 | Carta de historia |
| 技能检定 | Prueba de habilidad | 资产／支援 | Apoyo |
| 强制 | Forzado | 揭示 | Revelación |
| 隐匿 | Minicarta oculta | 混乱袋 | Bolsa de caos |

## 许可与声明

本项目的补丁脚本与译文资源按仓库所附 **GNU GPL v3** 许可证提供；`Arkham Horror: The Card Game` 及相关名称、规则与美术归 Fantasy Flight Games / Asmodee 所有。玩家卡西语术语参考 es.arkhamdb.com 社区翻译。本项目与游戏官方无隶属关系。

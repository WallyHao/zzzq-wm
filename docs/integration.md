# ZZZQ 套件接入与界面对照

## 原生主题

![Kitty 与 Zsh 提示符](current/kitty.png)
![Fcitx5 雾凇拼音候选框与长路径缩写](current/fcitx5.png)

参考 zzzUI 的 [tokens.css](https://github.com/maosensen/zzzUI/blob/7041c6cdd4348bac45a86a7d406926a96d844ee1/src/styles/zero/tokens.css)、[SettingsMenu](https://github.com/maosensen/zzzUI/blob/7041c6cdd4348bac45a86a7d406926a96d844ee1/src/components/blocks/settings-menu.tsx) 和 [Kbd](https://github.com/maosensen/zzzUI/blob/7041c6cdd4348bac45a86a7d406926a96d844ee1/src/components/zero/kbd.tsx)。上游使用多层炭灰、荧光色强调、黑色描边、Montserrat 粗斜体与直立 Outfit 正文。桌面与 Nix 应用模块共享 [Base16](../pkgs/zzzq/desktop/palette.json)，强调色为 #b8cc86。左栏及其面板统一使用斜体，搜索与日历共用居中定位和水平边框。

| 组件 | 原生实现与限制 |
| --- | --- |
| [GTK3](current/gtk3.png) 与 [GTK4](current/gtk4.png) | GTK3 使用 adw-gtk3，GTK4 使用原生控件与 Libadwaita 颜色变量。两者共享选中色、焦点和背景。应用自绘内容由应用控制。 |
| Kitty | Maple Mono NF CN 16 pt，斜切编号标签、粗斜体活动页、反色选择、深灰分隔和内边距。标签栏有多个标签时显示。字符网格限制圆角。 |
| Zsh / Powerlevel10k | [长路径](current/short-path.png)通过 truncate_to_unique 缩写上级目录，目标宽度为终端的 40%。相邻命令间留一空行，目录用暗橄榄色底，Git 分支用深灰底。提示符使用深色字，正常时为暖灰白底，出错时为柔红底。斜切分隔符跟随相邻色块。Nerd Font 提供图标，终端不绘制 Cairo 动画。 |
| Fcitx5 Classic UI | 19 pt Maple Mono NF CN 粗斜体，外框与选中块共用 −13° 斜切角，左右斜边分别完整缩放，保留预编辑下划线间距，选中块为柔绿底黑字。使用应用内自绘候选框时外观由应用决定。 |

按 [README](../README.md#在-nixos-上接入) 启用。Kitty 与 P10k 同时开启时 Kitty 默认运行 Zsh，不改变账户登录 shell。Home Manager 合并 initContent，已有 P10k 会重载。其他终端须使用支持图标的字体。可用 `programs.kitty.settings` 覆盖默认值，或在 Zsh 较晚的 initContent 中调整提示符再执行 `p10k reload`。显式 terminal 字符串始终优先。桌面核心不携带 Kitty、btop 或 Fcitx5。

完整套件的 Fcitx5 默认安装中文扩展，只在用户级服务首次接入且没有 profile 时生成美式键盘与拼音配置。不会覆盖已有 profile、用户词库或 Rime 文件。用户模块示例可改为下列配置。

```nix
{ pkgs, ... }: {
  programs.zzzq.fcitx5 = {
    addons = [ pkgs.fcitx5-rime ];
    engines = [ "keyboard-us" "rime" ];
    classic.Font = "Sans Bold 13";
  };
}
```

引擎列表最后一项作为初始 DefaultIM，空列表跳过初始化。已有系统服务时引擎和语言由系统配置负责。已有 Yggdrasil 主机可保留 Rime 和 yggdrasil-fcitx5，只需移除旧用户主题对 `fcitx5/conf/classicui.conf` 的定义即可采用 ZZZQ；已有显式定义优先。避免让两个模块同时接管整个 fcitx5 配置目录。若已有未托管的同名文件，先备份并迁移，模块不强制覆盖。

在临时 HOME、独立 D-Bus 和无头 Qtile 下验证。Qtile 0.37.1 缺少原生文本输入协议，Kitty 通过 XWayland 运行，设置 `GLFW_IM_MODULE=ibus`，使用 Fcitx5 自带的 IBus 兼容接口。Yggdrasil 的 Fcitx5 服务使用 `--disable=wayland,waylandim` 让 Classic UI 显示 X11 候选窗。GTK 和 Qt 使用工具包输入法模块。首次初始化雾凇拼音需等待索引生成。实测激活雾凇拼音后输入 nihao，按 1 提交[你好](current/commit.png)。测试使用独立词库，没有修改真实用户词库。

## Qtile 通知

ZZZQ 使用 Qtile 的通知接口和内部 Wayland 窗口。普通通知只在四角显示柔绿色，紧急通知改用柔红色。点击操作按钮调用应用动作，右击或点击 × 关闭。支持按 ID 更新和进度提示。通知宽度上限为 448 px，最小高度为 118 px。标题为 24 px，应用名、正文和操作文字为 20 px。按钮高 44 px。按正文行数、进度条和按钮调整卡片高度。最多同时展示四条，正文最多显示两行，操作按钮最多三个。关闭后清除内容。默认超时由 `programs.zzzq.notifications.timeout` 指定，单位为毫秒，应用指定的超时优先。

预览会话不注册通知服务。显式启用 Home Manager 的 Mako 时，内置通知默认关闭。若使用其他通知服务，可设置 `programs.zzzq.notifications.enable = false`。

![通知实拍](current/notifications.png)

## 菜单与选中态

![搜索框与选中态](current/filter.png)

| 原入口 | 调整后 | 原因 |
| --- | --- | --- |
| Search → Launcher、Windows、Workspaces、Clipboard、Shortcuts | 保留，Clipboard 和对应按键随历史功能开启 | 默认关闭敏感历史，隐藏不可用操作 |
| Controls → Devices → Input、Brightness、CPU、Memory | 搜索 brightness，输入状态显示在左栏 | CPU 和内存统一在 btop 查看，移除进程操作 |
| Devices → Volume → Audio devices，Controls → Audio | 搜索 volume | 同一页调节音量、静音、麦克风和默认输出 |
| Devices → CPU → Profile，Controls → Power | 移除性能模式入口 | 电池读数在 btop，会话操作在 Session |
| Controls → Capture | [Search → Screenshots & recording](current/capture.png) | Print 和 Super + Shift + S 也可直达 |
| Controls → Session | [Search → Session](current/session.png) | 锁定、挂起、注销、重启、关机仍可通过 Super + P 访问 |

列表左侧固定图标，中间名称超长省略，右侧展示按键、状态或进入箭头。灰色选中项为只读信息。搜索和日历以最大化窗口宽高的一半居中显示，搜索最多显示七行。筛选时复用绘图表面。首页匹配应用、窗口和分类，剪贴板内容只在进入历史页后加载。设备详情内容宽度不足 960 px 时隐藏右侧预览，调节条可在详情页顶部使用。日历固定显示六周，按本地时间计算日、月、年进度。

| 对照 | 改动前 | 改动后 |
| --- | --- | --- |
| 点阵与左栏 | [桌面](before/desktop.png) | [桌面](desktop.png) |
| 窗口外边距 | [平铺](before/tiling.png) | [平铺](tiling.png) |
| 左栏底部 | [旧 Devices](devices.png) | [搜索](current/search.png) · [截图结果](current/screenshot.png) |

[宽屏搜索](current/wide-search.png)。其他实拍包括[应用列表](current/apps.png)、[窗口列表](current/windows.png)、[快捷键](current/keys.png)、[936 px 滚动至末项](keys936.png)、[936 px 列表](current/small-keys.png)、[紧凑日历](current/small-date.png)、[宽屏 btop](wide-data.png)和[紧凑监视器](small-data.png)。

## btop 面板

[终端配色](../modules/home-manager/terminal.nix)供 Kitty、P10k 和 btop 共用。背景为 #191b1d，正文为 #c9ccc5，选区为 #424e42。btop 使用统一的灰色分隔线，普通温度与正文接近，高温逐渐转红。关闭进程列表逐行变暗的效果。[面板实拍](current/btop.png)为方便展示仅过滤 Kitty 相关进程，日常配置未启用该过滤。

点击状态区或按 Super + E 启动专用 Kitty，Qtile 在分配工作区前将其转换为 Static。监视面板与平铺窗口共享四角描边和圆角，使用原生 Wayland，普通 Kitty 使用 XWayland。面板按可用宽高选择字号以容纳 80 列和 24 行。首次打开确定字号，收起和调整输出尺寸时保留进程与曲线。输出大幅缩小时可用 Kitty 的缩小字号快捷键。独立启动的普通 btop 不受此规则影响。

### 控制与启动器验证

在 x86_64-linux 上执行 `nix flake check --no-update-lock-file path:.`，模块、几何与模拟设备测试通过。执行 `nix run --no-update-lock-file path:.#metrics`，无头 Qtile 验证了直接输入 hjkl、方向键选择、单次回车、重复拖动、松手停止、四种尺寸和 60 次开关。拖动测试屏蔽硬件写入。设备截图使用模拟读数和设备名。

独立 D-Bus 和临时 HOME 中创建 IBus 输入上下文，验证键盘、Rime 中文、Rime ASCII 依次显示 EN、中、EN。宿主只读获取 NetworkManager 和 BlueZ 列表。真实无线认证、配对、音量与背光写入仍待实机验证。

### 动画与分屏回归

面板打开用时 95 ms，关闭 85 ms。列表切页保留当前透明度。平铺窗口改变尺寸时只提交最终宽高，保持尺寸的位移和新窗口淡入使用 105 ms 过渡。总览滚动使用 160 ms 过渡，缩略图重排和落位用 125 ms，抓取缩放用 105 ms。鼠标位置直接控制拖动，反向滚动从当前帧继续。壁纸缓存两个静态图层，按需混合，光点只在指针附近计算。

无头 Wayland 测试覆盖切换器确认、取消、跨工作区选择，再次按 Super + Tab 退出、条纹背景、浮动窗口恢复、拖动重叠时的边框像素、跨工作区插入预览和取消，以及第三、第四个窗口加入后的双列滚动。通知测试在独立 D-Bus 上检查替换、按钮、主动关闭和超时清理。真实 Kitty 与 btop 在临时 HOME 下另行验证，第二次打开时窗口 ID 不变，采样进程只启动一次。

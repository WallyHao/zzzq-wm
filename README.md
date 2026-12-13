# ZZZQ

独立的 Qtile Wayland 桌面。左侧单栏由 Qtile 自带的 Cairo / Pango 接口绘制，面板展开时隐藏当前屏幕上的应用窗口，在左栏右侧展开并保留圆角和外边距。收起后恢复窗口布局。默认不启动额外的 Shell 或壁纸守护进程。

![Qtile 无头 Wayland 会话实拍](docs/desktop.png)
![平铺与焦点边框](docs/tiling.png)
![应用启动](docs/launcher.png)
![左侧控制中心](docs/panel.png)
![数据面板](docs/data.png)
![只读日历](docs/calendar.png)

左栏从上到下是时间、工作区、数据、操作。时间和数据只读，点击原入口或按 Esc 收起。数据每三秒更新。CPU 折线显示最近 40 次采样和峰值，内存刻度盘显示当前占用率，旁边列出可用容量。键盘代表直接输入，地球代表已切换输入法。扬声器和太阳外圈分别表示音量和亮度，静音时扬声器上有黑底白色斜线。芯片的黄绿外圈表示 CPU，浅灰内圈表示内存。不可用的读数留空，完整名称和数值在数据面板中查看。

| 入口 | 内容 |
| --- | --- |
| [Calendar](docs/calendar.png) | 日期、时间、月份、周数、当日与全年进度和可选天气 |
| [System monitor](docs/data.png) | 处理器历史与内存占用、输入法、音量、背光、电池 |
| [Search](docs/search.png) | 应用、窗口、工作区、剪贴板、快捷键 |
| [Controls](docs/panel.png) | 设备、网络、蓝牙、音频、电源、Mihomo、截图录屏、会话 |
| [Controls → Devices](docs/devices.png) | 输入法、音量、亮度、性能模式、CPU 和内存进程列表 |

正文为 16 px。时钟和选中工作区优先使用 32 px 粗斜体，空间不足时缩小。内置文字使用英文，用户内容保留原文。

平铺和[最大化](docs/max.png)均无标题栏。黑色圆角外框只在四角用荧光黄绿标示焦点，失焦时转为深灰。边框使用 Qtile 0.37.1 的 Wayland 内部缓冲区接口，升级 Qtile 后建议重跑渲染测试。缺少该接口或窗口可用边长不足 96 px 时回退为细直边。圆角只作用于外框，客户端内容不裁切。

面板在固定位置淡入 150 ms、淡出 120 ms，子页切换约 100 ms，列表高亮即时跟随选择。鼠标经过行间缝隙或移出列表时保留最后一项，回车与左侧详情使用相同的选中项。工作区选中块移动约 150 ms，平铺窗口入场和重排约 170 ms。用 Super + Q 关闭时先淡出 120 ms。应用自行销毁窗口时，默认壁纸层只绘制短暂收缩的轮廓，不保存窗口截图。预览中以 Alt 代替 Super。

## 在现有 Wayland 会话中体验

在项目目录执行 `nix run path:.#preview`，点击 `wlroots - WL-1` 窗口。预览用 Alt 代替 Super，Alt + Return 启动终端，Alt + D 打开应用启动器，Alt + T 打开数据面板，Alt + C 打开控制中心，Alt + Shift + E 退出。先保存窗口中的工作。

体验模式使用独立 D-Bus 会话，不更新宿主会话环境，不启动剪贴板监听，不提供锁屏与电源操作，设备调节为只读。启动的应用、截图和录屏仍使用本人的文件和权限。

## 在 NixOS 上接入

在现有 flake 中添加本地输入。项目移动后需要更新路径。

```nix
inputs.zzzq = {
  url = "path:/home/wallyhao/Workspace/zzzq-wm";
  inputs.nixpkgs.follows = "nixpkgs";
};
```

将下面的模块加入主机的 modules 列表。这里假设 outputs 已绑定 inputs，主机已使用 Home Manager 的 NixOS 模块。只想采用默认值时可以省略 home-manager.users 部分。

```nix
{
  imports = [ inputs.zzzq.nixosModules.default ];
  programs.zzzq.enable = true;

  home-manager.users.wallyhao = {
    imports = [ inputs.zzzq.homeManagerModules.default ];
    programs.zzzq = {
      enable = true;
      terminal = "foot";
      contextWidth = 380;
      lattice = true;
      clipboard = false;
      weatherCity = null;
      wallpaper = null;
    };
  };
}
```

旧的 panelWidth 自动迁移至 contextWidth，只限制操作页的上下文列宽，窄屏自动隐藏该列。lattice 设为 false 时关闭指针附近的提亮效果。使用自定义 wallpaper 时由 Qtile 直接加载图片。

系统模块注册 ZZZQ 登录会话并安装 zzzq 命令。不会更改默认会话或覆盖 ~/.config/qtile。使用显示管理器时选择 ZZZQ；用 greetd 的 `initial_session` 直接启动时，zzzq 会把 `WAYLAND_DISPLAY` 等导入 systemd 用户管理器并启动 `graphical-session.target`，Mako、Fcitx5 和 Polkit 等用户服务因此会随会话启动。Home Manager 模块只写入 ~/.config/zzzq/settings.json。

## 工作流

| 按键 | 功能 |
| --- | --- |
| Super + Return / Q / F | 终端、关闭当前窗口、在智能与单窗布局间切换 |
| Super + 方向键 | 循环切换焦点 |
| Super + 数字 / Super + Shift + 数字 | 切换工作区、移动窗口，0 对应第十区 |
| Super + D / W / V / Shift + / | 应用、窗口、剪贴板、快捷键 |
| Super + Space / Shift + T | 搜索主页、日历 |
| Super + Tab | 工作区列表 |
| Super + T / C / P / L | 数据面板、控制中心、会话操作、swaylock |
| Print 或 Super + S | 截图与录屏，保存至 ~/Pictures/Screenshots 和 ~/Videos |
| Esc / Super + Esc | Esc 返回上一级，在顶层或快捷键直达页收起。Super + Esc 直接收起 |

操作页参考 [Yazi 导航](https://yazi-rs.github.io/docs/quick-start/)。上下键或 k / j 移动，右键或 l 进入或执行，左键或 h 返回并保留父级选中项和过滤词。按 / 进入[搜索状态](docs/filter.png)，[控制中心的搜索框](docs/controls-filter.png)会显示匹配数量，此时 hjkl 作为普通字符输入。按 Enter 确认过滤，再按 Enter 或 l 执行。Esc 先退出搜索或清空过滤。支持 ASCII 查询、滚轮和点击。预览中将 Super 换成 Alt。

单窗铺满，双窗沿长边均分，横屏三窗主从，更多窗口按网格分配。Qtile 不添加标题栏，应用自行绘制的装饰由应用决定。

## 资源测试

在项目根目录执行以下命令。测试不会切换登录会话。

```sh
nix build path:. --no-link
nix flake check path:.
nix run path:.#metrics
```

- [模块和布局检查](tests/default.nix) 验证 NixOS 会话注册、Home Manager 参数、桌面文件和 128 组几何用例。flake check 同时构建测试程序，实际测量通过第三条命令运行，避免缓存历史内存值。
- [渲染检查](tests/appearance.py) 在同一无头会话中显示和隐藏左栏，逐像素比对分组留白处的壁纸，检查选中块的圆角与倾斜。还会取样平铺与最大化窗口的四角与边线中点颜色，检查搜索入口只有一个。随后用[独立会话的输出管理测试客户端](tests/headless.py)依次切换至 1600×960、936×1024、1920×1044 和 1280×720，逐次检查组件注册数、绘图表面数量、工作区点击与底部入口。随 metrics 自动运行。
- [资源测试](tests/metrics.py) 在独立 D-Bus 和临时 HOME 下启动 headless Qtile、三个 Foot 窗口，检查无重叠、左侧预留空间、面板展开时隐藏平铺和浮动窗口、只读信息页、连续按键导航、鼠标跨行与分隔线焦点、点阵亮度和间隙像素、面板边距、面板淡入淡出与壁纸双向过渡的中间帧、收起恢复和 60 次开关。每阶段读取 /proc/PID/smaps_rollup 七次取中位数。RSS 含共享页，PSS 按比例分摊共享页，仅计 Qtile 进程。查看[本次报告](docs/metrics.json)。
- 行数统计 flake、模块和运行代码的物理行，包含注释和空行，排除文档、测试、锁文件和网页。包文件、独立壁纸按文件长度计。闭包使用未压缩 NAR 字节数，包含运行依赖。outside_system_nar 排除 /run/current-system 已引用的路径，其他用户配置、历史世代、构建依赖及文件系统压缩均可能影响实际磁盘增量。
- 测试环境为 x86_64-linux、单屏 1280×720、Pixman。未覆盖真实 GPU、热插拔、硬件切换和 PAM 解锁。

## 首版边界

- 网络使用 NetworkManager 已保存连接，蓝牙管理已配对设备。音量和输出设备依赖 wpctl，性能模式依赖 powerprofilesctl。进程列表仅在打开对应页面时采样。Mihomo 通过已有 /etc/yggdrasil/proxy-panel 读取状态和开关，鉴权由主机提供。模块不会替换主机的网络、蓝牙或音频服务。
- 持久剪贴板可能记录敏感文字，默认关闭。开启后通过 wl-paste 和 cliphist 保存文本。天气默认关闭，设置城市后打开日历会通过 curl 请求 wttr.in。
- Qtile 0.37.1 下 Foot 报告缺少 Wayland 文本输入协议，中文输入需在实际应用中验证。锁屏调用 swaylock。窗口总览为文本列表。

## 视觉来源

- 默认壁纸来自用户提供的 24.jpg，AI 重绘去背景后存为 [portrait.webp](pkgs/zzzq/portrait.webp)。构建期用 ImageMagick 提取透明边界，叠加深浅两层描边和斜纹。运行期由 Qtile Wayland 壁纸层绘制固定点阵，靠近指针的点逐渐提亮。空工作区显示人物，当前工作区有应用时显示全屏深灰斜纹。两种壁纸在 180 ms 内交叉淡化，快速切换时从当前混合比例反向过渡。打开面板不改变壁纸类型。原图未修改，分发前请核对原素材授权。
- [zzzUI](https://github.com/maosensen/zzzUI/tree/7041c6cdd4348bac45a86a7d406926a96d844ee1/src/components) 的 settings-menu、switch、progress、loading-screen 和图标由 Cairo 移植。保留 [MIT 许可](pkgs/zzzq/LICENSE.zzzUI)，图标路径在 icons.py，共用组件在 zero.py。旧版[网页蓝图](blueprint/index.html)仅供对照。

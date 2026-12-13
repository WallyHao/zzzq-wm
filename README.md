# ZZZQ

独立的 Qtile Wayland 桌面。左侧单栏由 Qtile 自带的 Cairo / Pango 接口绘制，功能面板展开时占用工作区宽度，应用自动重排。默认不启动额外的 Shell 或壁纸守护进程。

![Qtile 无头 Wayland 会话实拍](docs/desktop.png)
![平铺与焦点边框](docs/tiling.png)
![应用启动](docs/launcher.png)
![左侧控制中心](docs/panel.png)
![日历面板与窗口对齐](docs/calendar.png)

点击左上方时钟打开日历。滚轮、方向键或月份两侧的箭头可翻月。TODAY、Home 或回车回到当月。顶部日期和底部进度始终对应今天。

左栏中间是工作区，底部依次为三个入口。它们共用一个默认宽度 500 px 的平铺面板，上限为屏幕宽度的 45%。切换子页时窗口位置保持不变。通过快捷键可以直接打开子页。

| 入口 | 子页 |
| --- | --- |
| [Search](docs/search.png) | 应用、窗口、工作区、剪贴板、快捷键 |
| [Controls](docs/panel.png) | 网络、蓝牙、音频、电源、Mihomo |
| [Tools](docs/tools.png) | 系统资源、截图录屏、会话 |

侧栏和面板正文统一为 16 px，时钟和选中工作区优先使用 32 px 粗斜体，空间不足时缩小，内置文字使用英文。应用优先显示英文名，窗口标题、剪贴板内容和设备名保留原文。

平铺和[最大化](docs/max.png)均无标题栏。黑色圆角外框内用斜纹和荧光黄绿标示焦点，失焦时转为深灰。边框使用 Qtile 0.37.1 的 Wayland 内部缓冲区接口，升级 Qtile 后建议重跑渲染测试。缺少该接口或窗口可用边长不足 96 px 时回退为细直边。圆角只作用于外框，客户端内容不裁切。

## 在现有 Wayland 会话中体验

在项目目录执行 `nix run path:.#preview`，点击 `wlroots - WL-1` 窗口。预览用 Alt 代替 Super，Alt + Return 启动终端，Alt + D 打开应用启动器，Alt + C 打开控制中心，Alt + Shift + E 退出。先保存窗口中的工作。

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
      panelWidth = 500;
      clipboard = false;
      weatherCity = null;
      wallpaper = null;
    };
  };
}
```

系统模块注册 ZZZQ 登录会话并安装 zzzq 命令。不会更改默认会话或覆盖 ~/.config/qtile。使用显示管理器时选择 ZZZQ，使用固定启动命令的 greetd 时需单独配置会话选择。Home Manager 模块只写入 ~/.config/zzzq/settings.json。

## 工作流

| 按键 | 功能 |
| --- | --- |
| Super + Return / Q / F | 终端、关闭当前窗口、在智能与单窗布局间切换 |
| Super + 方向键 | 循环切换焦点 |
| Super + 数字 / Super + Shift + 数字 | 切换工作区、移动窗口，0 对应第十区 |
| Super + D / W / V / Shift + / | 应用、窗口、剪贴板、快捷键 |
| Super + Tab | 工作区列表 |
| Super + C / P / L | 控制中心、会话操作、swaylock |
| Print 或 Super + S | 截图与录屏，保存至 ~/Pictures/Screenshots 和 ~/Videos |
| Esc / Super + Esc | Esc 返回上一级，在顶层或快捷键直达页收起。Super + Esc 直接收起 |

面板内用上下键或滚轮选择、回车执行。支持 ASCII 搜索和鼠标点击。单窗铺满，双窗沿长边均分，横屏三窗主从，更多窗口按网格分配。Qtile 不添加标题栏，应用自行绘制的装饰由应用决定。

## 资源测试

在项目根目录执行以下命令。测试不会切换登录会话。

```sh
nix build path:. --no-link
nix flake check path:.
nix run path:.#metrics
```

- [模块和布局检查](tests/default.nix) 验证 NixOS 会话注册、Home Manager 参数、桌面文件和 128 组几何用例。flake check 同时构建测试程序，实际测量通过第三条命令运行，避免缓存历史内存值。
- [渲染检查](tests/appearance.py) 在同一无头会话中显示和隐藏左栏，逐像素比对分组留白处的壁纸，检查选中块的圆角与倾斜。还会取样平铺与最大化窗口的边框颜色和斜纹，检查搜索入口只有一个。随后用 wlr-randr 在独立会话中依次切换至 1600×960、936×1024、1920×1044 和 1280×720，逐次检查组件注册数、绘图表面数量、工作区点击与底部入口。随 metrics 自动运行。
- [资源测试](tests/metrics.py) 在独立 D-Bus 和临时 HOME 下启动 headless Qtile、三个 Foot 窗口，检查无重叠、左侧预留空间、三组菜单的子页导航、收起恢复和 60 次开关。每阶段读取 /proc/PID/smaps_rollup 七次取中位数。RSS 含共享页，PSS 按比例分摊共享页，仅计 Qtile 进程。查看[本次报告](docs/metrics.json)。
- 行数统计 flake、模块和运行代码的物理行，包含注释和空行，排除文档、测试、锁文件和网页。包文件、独立壁纸按文件长度计。闭包使用未压缩 NAR 字节数，包含运行依赖。outside_system_nar 排除 /run/current-system 已引用的路径，其他用户配置、历史世代、构建依赖及文件系统压缩均可能影响实际磁盘增量。
- 测试环境为 x86_64-linux、单屏 1280×720、Pixman。未覆盖真实 GPU、热插拔、硬件切换和 PAM 解锁。

## 首版边界

- 网络使用 NetworkManager 已保存连接，蓝牙管理已配对设备。音量和输出设备依赖 wpctl，性能模式依赖 powerprofilesctl。资源监控按打开时采样，GPU 数据视驱动接口而定。Mihomo 通过已有 /etc/yggdrasil/proxy-panel 读取状态和开关，鉴权由主机提供。模块不会替换主机的网络、蓝牙或音频服务。
- 持久剪贴板可能记录敏感文字，默认关闭。开启后通过 wl-paste 和 cliphist 保存文本。天气默认关闭，设置城市后打开日历会通过 curl 请求 wttr.in。
- Qtile 0.37.1 下 Foot 报告缺少 Wayland 文本输入协议，中文输入需在实际应用中验证。锁屏调用 swaylock。窗口总览为文本列表，壁纸在构建时生成暗色映射、扫描线与静态粒子，不持续重绘。
- [网页蓝图](blueprint/index.html) 单独保留。爱芮壁纸来自[《绝区零》官方主题壁纸](https://www.hoyolab.com/article/44156840)，权利归原作者所有。发布项目前应核对素材再分发权限。

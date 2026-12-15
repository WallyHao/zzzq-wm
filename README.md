# ZZZQ

**基于 Qtile 和 Wayland 的滚动平铺桌面，提供 NixOS 会话与 Home Manager 模块。**

[快速预览](#快速预览) · [安装](#在-nixos-上接入) · [窗口管理](#窗口管理) · [快捷键](#快捷键) · [配置参考](#配置参考) · [开发与验证](#开发与验证)

![两个 Kitty 终端并排平铺，左侧查看项目目录，右侧阅读终端配色配置](docs/current/tiling.png)

ZZZQ 将同一工作区的窗口横向排列，工作区则上下排列。左右移动焦点可以滚动浏览窗口，上下切换工作区可以在不同任务之间跳转。[工作区总览](#窗口管理)支持跨工作区拖放，松手前就能看到窗口将落在哪里。

| [空工作区](docs/current/desktop.png) | [日历](docs/current/calendar.png) |
| --- | --- |
| ![空工作区显示内置壁纸和左侧状态栏](docs/current/desktop.png) | ![日历显示六周日期及日、月、年进度](docs/current/calendar.png) |
| **[全局搜索](docs/current/search.png)** | **[系统监视器](docs/current/btop.png)** |
| ![在两个终端上方打开搜索面板](docs/current/search.png) | ![btop 显示 CPU、内存、磁盘和网络活动](docs/current/btop.png) |

这些画面取自 1600 × 900 的独立 Wayland 会话。首图中的两个 Kitty 窗口运行 Zsh，使用 Powerlevel10k 提示符，分别用 `eza` 和 `bat` 查看目录和[终端配色](modules/home-manager/terminal.nix)。btop 的进程列表按 `kitty` 过滤。左栏、搜索、日历和通知由 Qtile 使用 Cairo 与 Pango 绘制。

## 快速预览

在已启用 Flakes 的 Linux 主机上，从现有 Wayland 会话运行以下命令。预览会打开嵌套的 Qtile 窗口，无需更换登录会话。

```sh
nix run github:WallyHao/zzzq-wm#preview
```

点击预览窗口取得焦点。预览使用 **Alt**，正式会话使用 **Super**。

1. 连按两次 `Alt + Enter` 打开并排终端。再打开一个终端，用 `Alt + ←` 和 `Alt + →` 体验横向滚动。
2. 按 `Alt + Tab` 进入总览，将一个终端拖到下方工作区。按 `Esc` 退出总览。
3. 按 `Alt + S` 打开搜索，或按 `Alt + Shift + E` 查看日历。
4. 保存预览中的工作后，按 `Alt + Shift + Q` 退出预览。

预览使用独立的 D-Bus 会话，禁用锁屏、电源操作和剪贴板监听。**预览中的应用仍以当前用户身份运行**，可以访问用户文件，截图和录屏也会写入磁盘。

## 在 NixOS 上接入

Flake 导出 `nixosModules.default`、`homeManagerModules.default` 和独立桌面包。支持的构建目标为 `x86_64-linux` 与 `aarch64-linux`。下例假设主机已通过 NixOS 模块启用 Home Manager，并已有用户 `alice`。

### 1. 添加 Flake 输入

在宿主的 `flake.nix` 中添加输入，并将 `inputs.zzzq.nixosModules.default` 加入对应主机的 `nixosSystem.modules` 列表。

```nix
inputs.zzzq.url = "github:WallyHao/zzzq-wm";
```

### 2. 注册会话并选择用户

将以下配置加入主机模块，把两处 `alice` 替换为实际用户名。注册的用户会自动导入 ZZZQ 的 Home Manager 模块。

```nix
{
  programs.zzzq = {
    enable = true;
    users = [ "alice" ];
  };

  home-manager.users.alice.programs.zzzq.suite.enable = true;
}
```

按主机原有流程构建并启用配置，然后在登录管理器中选择 **ZZZQ**。使用独立 Home Manager 时，省略 `users`，在用户配置中导入 `inputs.zzzq.homeManagerModules.default` 并设置 `programs.zzzq.enable = true`。

### 3. 选择应用管理方式

| 模式 | 配置 | 适用场景 |
| --- | --- | --- |
| 完整套件 | `suite.enable = true` | 新环境。默认启用 Kitty、Zsh、Powerlevel10k、btop、GTK 和 Maple Mono，按需配置 Fcitx5。 |
| 按需集成 | `suite.enable = false`（默认） | 已有桌面配置。由宿主声明应用，ZZZQ 为已启用的组件提供样式。 |

已有应用的用户可将以下示例加入 **Home Manager** 配置，替换上一步的套件设置。示例保留宿主的 GTK 主题，并启用终端、提示符和系统监视器集成。

```nix
{ pkgs, ... }:
{
  programs.zzzq = {
    suite.enable = false;
    targets.gtk.enable = false;
    p10k.package = pkgs.zsh-powerlevel10k;
  };

  programs.kitty.enable = true;
  programs.zsh.enable = true;
  programs.btop.enable = true;
  home.packages = [ pkgs.maple-mono.NF-CN ];
}
```

## 窗口管理

**滚动平铺。** 单个窗口占满可用区域，第二个窗口与其并排。继续打开窗口时，当前工作区保留两列视口。焦点越过视口边缘后，窗口沿水平方向滚动。每个工作区分别记录视口位置。

**工作区总览。** 按 `Super + Tab` 查看两个工作区。左右方向键选择窗口，上下方向键切换工作区，按 `Enter` 确认。按 `Esc` 或再次按 `Super + Tab` 退出。浏览总览会保留原有平铺布局和窗口尺寸。

![工作区总览中，上方工作区有三个 Kitty 终端，下方有两个](docs/current/overview.png)

**调整位置。** 在总览中按 `Shift + 方向键` 移动窗口，或将缩略图拖到目标位置。下图将上排最左侧的终端拖到下排两个窗口之间。虚线框标出落点，两侧窗口会自动让出空间。

| [拖动窗口](docs/current/overview-drag.png) | [预览插入位置](docs/current/overview-insert.png) |
| --- | --- |
| ![拖动中的窗口保留焦点边框](docs/current/overview-drag.png) | ![目标工作区为拖入窗口预留空间](docs/current/overview-insert.png) |

### 触控板

| 三指手势 | 动作 | 键盘 |
| --- | --- | --- |
| 左滑 / 右滑 | 选择右侧 / 左侧窗口 | `Super + L` / `Super + H` |
| 上滑 / 下滑 | 进入下方 / 上方工作区 | `Super + J` / `Super + K` |

## 快捷键

正式会话使用 **Super**。方向键与对应的 H、J、K、L 等效。启动器支持直接输入，按使用频率排列应用，使用方向键选择并按回车启动。

| 快捷键 | 动作 |
| --- | --- |
| `Super + Enter` | 打开终端 |
| `Super + S` / `Super + D` | 打开全局搜索 / 应用启动器 |
| `Super + Tab` | 进入或退出工作区总览 |
| `Super + W` / `Super + O` | 查看窗口列表 / 工作区列表 |
| `Super + 数字` | 切换到指定工作区 |
| `Super + Shift + 数字` | 将当前窗口移至指定工作区 |
| `Super + F` / `Super + Q` | 切换平铺与最大化 / 关闭当前窗口 |
| `Super + E` / `Super + Shift + E` | 打开系统监视器 / 日历 |
| `Super + Shift + S` 或 `Print` | 打开截图与录屏菜单 |
| `Super + V` | 查看剪贴板历史，需显式启用 |
| `Super + P` / `Super + Shift + L` | 打开会话菜单 / 锁屏 |
| `Super + Shift + /` | 查看快捷键列表 |

## 配置参考

[NixOS 模块](modules/nixos/default.nix)负责会话注册、XWayland、锁屏 PAM 和桌面门户。[Home Manager 模块](modules/home-manager/default.nix)生成 `~/.config/zzzq/settings.json` 并管理用户级集成。下列选项均位于 Home Manager 的 `programs.zzzq` 下。

| 选项 | 默认行为 |
| --- | --- |
| `targets.<name>.enable` | 各目标默认开启。可分别关闭 `kitty`、`zsh`、`btop`、`fcitx5`、`gtk` 和 `mako` 集成。 |
| `terminal` | 优先使用已启用的 Kitty，其次为 Foot。可指定终端命令。 |
| `monitor.enable` | 同时启用 Kitty 和 btop 时提供监视面板。收起面板后继续采样，重新打开时保留历史曲线。 |
| `notifications.enable` | Home Manager 未启用 Mako 时使用 Qtile 内置通知。默认显示 5 秒。 |
| `gtk.palette` / `gtk.polarity` | 默认使用内置 Base16 色板与深色模式，可接入宿主色板及明暗偏好。 |
| `fcitx5.manageService` | 完整套件在没有系统输入法或外部服务时接管用户级 Fcitx5。 |
| `clipboard` | 默认关闭。开启后持久保存文本历史，可能包含敏感信息。 |
| `weatherCity` | 默认关闭。指定城市后，打开日历时会向 wttr.in 请求天气。 |
| `wallpaper` | 默认使用内置壁纸，可指定图片路径。 |

GTK 集成为 [GTK3](docs/current/gtk3.png) 和 [GTK4](docs/current/gtk4.png) 分别生成样式，应用保留原有工具包。若由 ZZZQ 管理 GTK，请关闭其他模块中重复写入 GTK 主题的配置。已有系统级 Fcitx5 时，由宿主管理引擎和词库。

更多示例见[应用集成与迁移指南](docs/integration.md)，包括终端配色、Rime、通知及不同屏幕尺寸下的实拍。

## 开发与验证

```sh
git clone https://github.com/WallyHao/zzzq-wm.git
cd zzzq-wm
nix build --no-update-lock-file path:. --no-link
nix flake check --no-update-lock-file path:.
nix run --no-update-lock-file path:.#metrics
```

- `flake check` 检查模块、布局几何和模拟设备，并构建测试程序。
- `#metrics` 在临时 HOME 和独立 D-Bus 会话中启动无头 Qtile，验证键鼠交互、窗口布局、渲染和连续开关面板，输出资源测量结果。
- 窗口边框、总览和动画依赖 Qtile 与 wlroots 的内部接口。升级依赖时应复测渲染和交互。真实 GPU、触控板、无线设备和 PAM 解锁需在实机上另行验证。

[会话入口](pkgs/zzzq/desktop/config.py) · [窗口导航](pkgs/zzzq/desktop/navigation.py) · [总览](pkgs/zzzq/desktop/grid.py) · [面板](pkgs/zzzq/desktop/panel.py) · [测试](tests/default.nix)

## 素材与许可

部分控件和图标移植自 [zzzUI](https://github.com/maosensen/zzzUI/tree/7041c6cdd4348bac45a86a7d406926a96d844ee1/src/components)，保留其 [MIT 许可声明](pkgs/zzzq/LICENSE.zzzUI)。[默认壁纸人物](pkgs/zzzq/portrait.webp)由项目提供的 `24.jpg` 经 AI 重绘及背景移除得到。再次分发素材前请核对原始授权。

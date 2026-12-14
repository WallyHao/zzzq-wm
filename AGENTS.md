# ZZZQ 接手指南

## 从这里开始

先读用户最新消息、工作区里的 `TASK.md`（可能未被 Git 跟踪）和 `git status --short`。评分和任务会更新。保留用户在本轮追加的修订，尤其是覆盖旧稿的视觉要求。用 `README.md` 和 `docs/*.png` 核对当前交互。早期网页原型在 `blueprint/`，它仍有旧布局。

这是独立的 NixOS / Home Manager 项目。日常开发使用嵌套 Wayland 预览和无头测试即可，无需切换登录桌面。宿主可能正在运行 Niri，旧的预览中也可能有用户正在使用的终端。

## 构建与验证

在仓库根目录执行。依赖已经缓存时可在子命令后加 `--offline`。

```sh
nix build path:. --no-link --print-out-paths
nix flake check path:.
nix run path:.#metrics
nix run path:.#preview
```

- `path:.` 直接读取工作树。用 Git flake 引用时，未跟踪的 Python 文件可能缺失。新文件要随版本提交，交付前用 `git status --short` 和 `git diff --check` 检查。构建结果可在输出目录的 `lib/zzzq/` 核对。
- `flake check` 验证模块、布局几何和测试程序构建。实际资源与交互测试由 `#metrics` 启动，通常需要一到两分钟。先写临时文件，成功后再覆盖报告，避免中断时清空历史结果。

```sh
report=$(mktemp)
nix run path:.#metrics > "$report" && cp "$report" docs/metrics.json
```

- `tests/metrics.py` 在临时 HOME、独立 D-Bus 和 headless Pixman 下运行 Qtile 与 Foot。检查键鼠、面板、布局、过渡、连续 60 次开关，读取进程的 smaps_rollup。比较相同分辨率下的 RSS、PSS 和开关第 20 至 60 次的变化。NAR 闭包大小包含依赖，磁盘实际增量还受系统共享路径和压缩影响。
- `tests/appearance.py` 通过 grim 采样真实像素，用 `tests/headless.py` 调整私有输出。保留 HEADLESS 端口检查。透明处先隐藏左栏取得壁纸基线。检测黄绿选中块用精确颜色，宽泛阈值会把背景点阵算进去。动画中间帧用 Qtile 的 `call_later` 采样，逐条启动 IPC 客户端会错过短动画。
- 外观改动应看实拍，更新对应的 `docs/` 截图及 README。覆盖横屏、窄屏和连续缩放。无头测试无法验证实际硬件控制、PAM、输入法协议或真实 GPU 表现。

## 预览与调试

在现有 Wayland 桌面运行预览，窗口名为 `wlroots - WL-1`。Alt + Return 打开终端，Alt + S 打开搜索，Alt + E 打开数据面板，Alt + Shift + E 打开日历，Alt + Shift + Q 退出。预览禁用部分系统操作，仍会以当前用户权限启动应用和写文件。

需要 IPC 时给本次预览分配独立的 socket 和日志。以下命令在同一个 shell 中执行，使用项目构建的 Qtile 版本。

```sh
work=$(mktemp -d)
qtile_bin=$(nix build --no-link --print-out-paths --impure --expr \
  'let f = builtins.getFlake ("path:" + toString ./.); in f.packages.${builtins.currentSystem}.default.qtile')
nix run path:.#preview -- -s "$work/socket" -p "$work/qtile.log" &
# 预览出现后执行
"$qtile_bin/bin/qtile" cmd-obj -s "$work/socket" -o root -f eval \
  -a '[(s.width, s.height, s.left.widgets[0].mode) for s in self.screens]'
```

仅操作本次创建的 socket。遇到多个同名窗口，按 PID 和窗口 ID 区分。发现旧预览有客户端时保留会话。不要通过全局进程名终止 Qtile 或 Foot。

## 代码入口

- `flake.nix` 导出包、两个模块、预览和测试。`modules/nixos/default.nix` 负责会话、PAM 和 portal。`modules/home-manager/default.nix` 生成 XDG 下的 `zzzq/settings.json`。`modules/home-manager/suite.nix` 管理 Kitty、Zsh/P10k 与 Fcitx5，读取同一份 `desktop/palette.json`。新增选项时同步检查 `settings.py` 的默认值及 `tests/default.nix`。
- `pkgs/zzzq/default.nix` 在构建期合成壁纸，打包 `desktop/*.py` 并包装 Qtile。新增外部命令要检查运行时 PATH 和闭包增量。下文文件均在 `pkgs/zzzq/desktop/`。
- `config.py` 连接 Qtile、布局和快捷键，`geometry.py` 计算平铺区域、边距与七行视口。`frames.py` 计算留白和四角边框，`motion.py` 管理可中断的窗口动画。
- `panel.py` 管理左栏、面板、导航和输入。`menus.py` 管理菜单树、数据源和外部操作。`paint.py`、`icons.py`、`zero.py` 提供绘制组件。`month.py` 绘制日历。btop 使用专属 Kitty 和 Qtile Static，在 client_new 截获，不进入平铺。

## 已踩过的坑

1. 每个输出复用同一个 Screen 和左栏。Qtile 0.37.1 原地调整 Internal 尺寸可能留下旧缓冲区。尺寸变化时释放键盘抓取、旧绘图对象和对应表面，保留组件、导航状态及其定时器。在 `screens_reconfigured` 重新抓取键盘，检查 `core.focused_internal`。有客户端时 layout_all 会在栏重建后夺走焦点，单看 has_keyboard() 会误判。出现残影或重复入口时同时查 `widgets_map`、Internal 数量和 `hits`。
2. 面板覆盖左栏以外的工作区，透明边距露出壁纸。布局临时隐藏平铺和浮动窗口，关闭后还原。重绘先清透明并重建命中区域。面板本地坐标和左栏坐标相差 `self.base`，点击只换算一次。
3. 列表只用 `selected` 表示选择，`offset` 单独记录首行，返回时一并恢复。输出变化后约一秒内旧表面仍能收到指针事件，先比对实际输出尺寸。鼠标进入有效行立即更新，经过分隔线或离开列表保持原值。详情、回车、父级恢复和高亮读同一索引。可合并重绘，不能让选中块追着鼠标补间。测试快速跨行、缝隙、回车和过滤后返回。
4. 外部读数和菜单加载放在线程池，回调检查 `generation` 与 `finalized`。避免旧页面回调覆盖新页面。窗口动画还要确认 `windows_map` 中的对象身份，已销毁的 Wayland 指针不能再访问。升级 Qtile 后优先检查 `frames.py` 和 `wallpaper.py` 的私有 FFI。
5. 内置壁纸按当前屏幕工作区是否有客户端交叉淡化。面板不计入。空桌面保留描边人物和固定点阵，右侧不加额外纹理。指针只改变附近点的颜色。自定义壁纸交给 Qtile 加载。
6. 延续单左栏、分层入口、英文界面、16 px 正文和粗斜体强调字。功能优先接入现有菜单，避免新增常驻进程。面板原位淡入淡出，窗口无额外标题栏，焦点色只出现在四角。保持 `LICENSE.zzzUI` 和素材来源说明。


## 套件联调

- 快速验证用 `nix build --no-link path:.#checks.x86_64-linux.modules path:.#checks.x86_64-linux.geometry`。包含日历测试。真实菜单检查在 `tests/interaction.py`，由 metrics 调用。用户要求缩减测试时，按改动选取。
- 主题、配置迁移、实拍条件见 [集成说明](docs/integration.md)。已有系统服务时不要再启动用户级 Fcitx5。检验输入用临时 HOME 和独立 D-Bus，启动真实 GTK Wayland 客户端，检查提交文本。不要覆盖现有 profile 或词库。
- `details.py` 只负责展示。

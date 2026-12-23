# screen-shot-skills

截图类技能归档：**全屏截图** 与 **窗口级像素校验** 两把刀，互不覆盖。

不抢焦点、不装外部工具。`ps-screen-shot` 零依赖（纯 Windows 系统 API）；`gui-shotcheck` 只依赖 Pillow。

## 安装

```bash
git clone https://github.com/hublj/screen-shot-skills.git
pip install Pillow          # 只有 gui-shotcheck 需要
```

下文所有 `<REPO>` 都指 clone 下来的仓库根目录。例如 Windows 下：

```text
<REPO> = C:\Users\你\screen-shot-skills
```

想当 skill 用：把 `ps-screen-shot/` 和 `gui-shotcheck/` 两个目录整个拷进你的 skills 目录即可，两个都是自包含的。

## 两个技能怎么选

| | ps-screen-shot | gui-shotcheck |
|---|---|---|
| 截什么 | 整个虚拟屏（多显示器全包） | 单个窗口（按标题 / hwnd） |
| 窗口被挡住时 | 截到的是遮挡物 | PrintWindow，能截到窗口自身 |
| 额外能力 | 体积自缩 + 抽样自检判读 | 像素断言 / 差异图 / 等待窗口上屏 |
| 依赖 | 无（Windows 自带） | Pillow |
| 用途 | "我屏幕上现在是什么" | 改前改后自动比对、抓 GUI bug |

要**看自己屏幕** → `ps-screen-shot`。要**验证某个程序的界面** → `gui-shotcheck`。

## ps-screen-shot

一条命令：

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File "<REPO>/ps-screen-shot/capture.ps1" \
  -Out "$PI_SCRATCH_DIR/shot.png"
```

输出示例：

```text
saved=C:\\...\\shot.png bytes=153542 size=1360x768
verdict=REAL distinct=716 avgLum=237.4 samples=16320
```

三件别人容易漏的事，这个脚本做了：

1. **先 `SetProcessDPIAware()` 再取尺寸** —— 125% / 150% 缩放下不裁右下角
2. **用 `VirtualScreen` 而非 `PrimaryScreen`** —— 多显示器负坐标屏也包进来
3. **超 300 KB 自动缩一半另存 `_half.png`** —— 大图会撑爆请求，缩图给模型读，原图给人看

`verdict=REAL / BLANK_OR_BLACK` 是抽样统计（1/64 密度），拦"截到锁屏 / DRM 遮挡 / 窗口还没画完"。

## gui-shotcheck

把仓库路径加进 `sys.path` 再 import：

```python
import sys
sys.path.insert(0, r"<REPO>/gui-shotcheck")
import shotcheck as sc

img = sc.shoot("窗口标题")                    # 遮挡也能截，不抢焦点
sc.save(img, "before.png")

# 改代码、重启程序之后
img2 = sc.shoot("窗口标题")
sc.assert_matches(img2, "before.png", tol_px=50)   # 不一致抛 AssertionError
sc.diff_report(img2, "before.png", "diff.png")     # 差异图
```

命令行：

```bash
python <REPO>/gui-shotcheck/shotcheck.py baseline "窗口标题"
python <REPO>/gui-shotcheck/shotcheck.py check    "窗口标题"
python <REPO>/gui-shotcheck/shotcheck.py shot     "窗口标题"
```

核心接口：`shoot` / `shoot_hwnd` / `shoot_screen` / `wait_window` / `find_windows` / `assert_matches` / `diff_report` / `content_ratio` / `stats`。

## 截完怎么"看"

图必须先**落盘成文件**，再读它进上下文。嵌进回复的 markdown 图片只给人看，模型读不到。

体积是硬约束：一次塞进来过大的图会 400（`image tool outputs require a Responses backend`）。300 KB 左右稳。

## 三个共同的坑

1. **颜色数不能证明截对了窗口。** 截错窗口照样几万色。要确认，靠标题 / 进程名核对，或人眼看差异图。
2. **窗口本来就空的时候截图是黑的，那是正常的。** cmd 没输出就是一片黑。用 `content_ratio()` 看数值。
3. **缩小会丢小字。** 缩图能看清布局和大字，小号正文要靠原图。

## 许可

MIT

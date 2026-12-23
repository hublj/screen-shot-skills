---
name: gui-shotcheck
description: 给有窗口的程序截图并做像素级断言，用于开发时自动抓 GUI bug。支持 Electron、Win32、UWP、DirectX、控制台等任意技术栈，窗口被遮挡也能截、不抢焦点。Use when 用户要截图验证程序界面、要自动化 GUI 测试、要对比改代码前后画面、要抓界面 bug 但不想手动调试，或提到 截图 / 截屏 / 界面验证 / GUI 测试 / 画面比对 / shotcheck。
---

# GUI 截图校验

自动截窗口 + 像素断言，把"改完代码看一眼对不对"变成可自动化的检查。
**不依赖 Computer Use，不动鼠标键盘。**

## 一条命令开始

```python
import sys; sys.path.insert(0, r"<REPO>/gui-shotcheck")
import shotcheck as sc

img = sc.shoot("窗口标题")                     # 截（遮挡也能截，不抢焦点）
sc.save(img, "before.png")                     # 存基准

# 改代码、重启程序之后
img2 = sc.shoot("窗口标题")
sc.assert_matches(img2, "before.png")          # 不一致就抛 AssertionError
```

`assert_matches` 失败时抛异常，pytest 能直接接住。想定位差异：

```python
sc.diff_report(img2, "before.png", "diff.png")   # 输出差异图，一眼看哪变了
```

## 命令行

```bash
python <REPO>/gui-shotcheck/shotcheck.py baseline "窗口标题"    # 存基准图
python <REPO>/gui-shotcheck/shotcheck.py check    "窗口标题"    # 比对，不一致 exit=1
python <REPO>/gui-shotcheck/shotcheck.py shot     "窗口标题"    # 只截图
```

## 核心接口

| 函数 | 用途 |
|---|---|
| `shoot(title, timeout=5)` | 按标题截窗口，最常用 |
| `shoot_hwnd(hwnd)` | 按句柄截，已知 hwnd 时用 |
| `shoot_screen(bbox=None)` | 截整屏或区域 |
| `wait_window(title, timeout)` | 等窗口真上屏，替代 sleep，超时抛错 |
| `find_windows(title=None)` | 列出窗口 `[(hwnd, title)]` |
| `assert_matches(img, base, tol_px=0)` | 像素断言 |
| `diff_report(img, base, out)` | 差异统计 + 差异图 |
| `content_ratio(img)` | 0~1，画面内容量。低于 0.05 说明截空了 |
| `stats(img)` | 尺寸/模式/是否纯色/颜色数 |

## 截完自己看（模型必须知道这条）

截图落盘后，直接用 `Read` 读那个 PNG，就能看到画面内容 —— 这是唯一正路。

```python
img = sc.shoot("窗口标题")
sc.save(img, "shot.png")        # 必须先落盘，Read 才能读到
# 然后 Read "shot.png"：图直接进上下文，能描述出画面
```

- **图超过 ~300 KB 先缩小再存**。1.45 MB 的 PNG 会让下一次请求 400（`image tool outputs require a Responses backend`），300 KB 左右稳。
  ```python
  w, h = img.size
  img.resize((w // 2, h // 2), Image.LANCZOS).save("shot.png")
  ```
- **不要用 OCR / ASCII 字符画 / BrowserPreview 打开图片 绕路**。要么看不出内容，要么白跑一圈。`Read` 读 PNG 就够。
- 两件事分开：**断言**看数值（`content_ratio`、`diff_report` 的 `diff_px`），**看画面**用 `Read`。

## 三个坑（踩过的，别重犯）

1. **颜色数不能判断截图好坏。** 截到错误窗口照样几千色。要验"是不是这个窗口"，靠 `find_windows` 确认标题 + 人眼看一眼差异图。
2. **窗口本来就是空的时候截图是黑的，那是正常的。** cmd 没输出就是一片黑，不是截坏了。用 `content_ratio()` 看数值，别只看有没有颜色。
3. **有些窗口 PrintWindow 拿不到内容**（UWP、部分 DirectX）。`shoot_hwnd` 会自动回退到"临时提到前台截完还原"，会抢约 0.3 秒焦点。窗口被隐藏（`IsWindowVisible=False`）时直接抛错，不硬截。

## 两种截图模式

- **PrintWindow（默认）** — 不抢焦点，遮挡也能截。Electron、Win32 走这条。
- **回退前台** — 上一招出纯色时自动启用。UWP、DirectX、部分控制台走这条。

实测覆盖：Electron ✓、Win32 Explorer ✓、UWP 设置 ✓、第三方桌面软件 ✓、Win32 控制台 ✓。

## 做 GUI 测试的完整套路

```python
# 1. 起程序
proc = subprocess.Popen([sys.executable, "main.py"])

# 2. 等窗口真上屏（不要 sleep）
hwnd = sc.wait_window("MyApp", timeout=10)

# 3. 截基准
base = sc.shoot_hwnd(hwnd)
sc.save(base, "baseline.png")

# 4. 改代码 → 重启 → 再截 → 比对
sc.assert_matches(sc.shoot_hwnd(hwnd), "baseline.png", tol_px=50)

# 5. 收尾
proc.terminate()
```

`tol_px` 用于容忍字体渲染抖动，一般 0~50 足够。界面改动大就重存基准图。

## 不适用

- 需要**操作**界面（点击、填表、打字）→ 用 Computer Use，这个 skill 只负责看。
- 纯逻辑测试（不开窗口）→ 直接写单元测试，比截图快 100 倍。

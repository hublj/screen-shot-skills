---
name: ps-screen-shot
description: 纯 PowerShell + .NET 截全屏（多显示器全包、不裁剪），落盘后按体积自动缩小，再用 Read 直接看画面。不依赖任何第三方工具、不装包、不抢焦点。用户要"截当前屏幕/自己截图看一眼/全屏能不能看全"时使用。
metadata:
  short-description: 纯 PowerShell 全屏截图 + 自动缩小可读
---

# ps-screen-shot

一条路：Windows 自带 `System.Drawing` 从屏幕设备上下文拷像素 → PNG → 体积超预算先缩 → `Read` 看图。

零依赖：不装包、不用 PIL、不调外部 exe、不抢焦点。

## 一条命令

`<REPO>` 指本仓库根目录。

```bash
powershell.exe -NoProfile -ExecutionPolicy Bypass \
  -File "<REPO>/ps-screen-shot/capture.ps1" \
  -Out "$PI_SCRATCH_DIR/shot.png"
```

输出：

```text
saved=C:\...\shot.png bytes=417586 size=1360x768
verdict=REAL distinct=1529 avgLum=224.1
```

超预算自动缩，多打一行 `shrunk=... bytes=139665 size=680x384`。

## 为什么"能看全"

1. **`VirtualScreen` 不是 `PrimaryScreen`** — 多显示器时前者把负坐标屏和副屏一起包进来，后者只截主屏。用前者。
2. **先 `SetProcessDPIAware()` 再取尺寸** — 否则 125%/150% 缩放下 `Width/Height` 是逻辑像素，存出来的图被裁掉右下角。
3. **`CopyFromScreen($b.Left, $b.Top, 0, 0, $bmp.Size)`** — 起点用虚拟屏原点，不是 0,0，否则副屏内容错位。
4. **保存完立刻 `Dispose()`** — 不释放则文件被占用，下一张图覆盖失败。

## 为什么"我能看"

图必须先是**磁盘上的文件**，再 `Read` 它，图才进模型上下文。嵌进回复的 markdown 图片只给人看，模型读不到。

体积是硬约束：一次工具输出塞进来过大的图会 400（`image tool outputs require a Responses backend`）。所以脚本默认 `-MaxKB 300`，超了就缩一半再落盘，然后再 Read。

- 原图：`shot.png`（给人看，全分辨率）
- 缩图：`shot_half.png`（给模型 Read）

**Read 缩图，不要 Read 原图。** 原图留着给人对细节。

## 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `-Out` | `$env:TEMP\shot.png` | 落盘路径 |
| `-MaxKB` | `300` | 超过则缩一半另存 `_half.png` |
| `-Scale` | `0.5` | 缩图比例 |
| `-NoVerify` | — | 跳过像素统计 |

## 判读

- `distinct >= 50` 且 `5 < avgLum < 250` → `verdict=REAL`
- `avgLum` ≈ 0 → 锁屏、DRM 遮挡、采集被拒
- 单一纯色 → 窗口还没绘制完，等一下重截
- 颜色多**不等于**截对了窗口——颜色多只能证明不是空白

## 坑

- **颜色数不能证明内容正确。** 截错窗口照样几万色。要确认截的是谁，靠标题/进程名核对，或人眼看一眼。
- **`GetPixel` 抽样是 1/64 密度**（步长 8），够判断空白，不够判断文字有没有渲染错。
- **scratch 目录随会话删除**，要长期留就复制到别处。
- **缩小会丢小字**。680x384 能看清布局和大字，小号正文要靠原图。
- **读文件时锁句柄**：`Bitmap::FromFile` 后必须 `Dispose()`，否则删不掉。

## 与 gui-shotcheck 的分工

| | ps-screen-shot | gui-shotcheck |
|---|---|---|
| 截什么 | 整个虚拟屏 | 单个窗口（按标题/hwnd） |
| 遮挡时 | 截到的是遮挡物 | PrintWindow，能截到窗口自身 |
| 依赖 | 无（系统自带） | 需要 `Pillow` |
| 用途 | 看"我屏幕上现在是什么" | 改前改后像素断言 |

两个并存，互不覆盖。

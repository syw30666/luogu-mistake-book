# 洛谷错题本

本地优先的刷题错题管理工具：**截图 OCR 录入 → Markdown 笔记 → 间隔重复复习**，所有数据都存在自己的电脑里，不依赖任何账号或云服务。

![主界面](docs/screenshots/main.png)

## 为什么做这个

刷题时错题散在草稿纸、聊天记录和脑子的不同角落：同样的坑会踩第二次，复盘全靠随缘。
于是做了个能「截图就收进来、按计划提醒重做」的本地工具——数据是我的，流程是我的。

## 功能

- **截图 OCR 录入**：截题目区域直接识别成文字（RapidOCR + ONNX Runtime，离线运行，不需要 GPU、不联网）
- **Markdown 笔记**：错误点解析、收获知识点支持 Markdown 与代码块，Pygments 渲染高亮（C++ / Python 等）
- **时间线**：同一道题可以记录多次「重做 / 换思路 / 又挂了」，保留思考轨迹
- **间隔重复**：Anki 风格的 SM-2 变体，四档评级（again / hard / good / easy），自动计算下次复习日期
- **导出 Markdown**：一键把全部错题导出成单个 `.md`，方便备份或迁移
- **手机端只读**：导出手机版数据包交给 Android App，或开一个局域网只读服务用手机浏览器看
- **单文件免安装**：PyInstaller 打成单个 exe，双击即用

## 界面

| 错题列表 | 题目详情 | 复习计划 |
|---|---|---|
| ![列表](docs/screenshots/list.png) | ![详情](docs/screenshots/detail.png) | ![复习](docs/screenshots/review.png) |

## 技术栈与取舍

| 需求 | 选型 | 为什么 |
|---|---|---|
| 桌面外壳 | pywebview | Electron 光壳就上百 MB；pywebview 直接复用系统 WebView，安装包小一个数量级 |
| 数据存储 | SQLite | 单机单用户，零配置；备份就是复制一个文件，不需要起服务 |
| OCR | RapidOCR（ONNX Runtime） | 离线、CPU 可跑、中英文混排够用；云 OCR 要联网且要 key |
| 代码高亮 | Pygments | 与 Markdown 生态天然兼容，样式可覆盖 |
| 手机端 | 局域网只读 + WebView App | 不做账号与云端同步，避免一整套服务端复杂度；手机端只读，编辑回桌面端 |

## 架构

```
ui/index.html + ui/app.js         ← 前端（原生 JS，无框架）
        │  pywebview js_api
        ▼
app.py  (Api：题目/时间线/图片/复习/导出)
        ├── core/db.py        SQLite 数据层（题目、时间线、图片、复习状态）
        ├── core/ocr.py       RapidOCR 封装（图片预缩放 + 行序重排）
        ├── core/notes.py     Markdown 笔记整理
        ├── core/review.py    SM-2 复习调度
        └── core/mobile.py    局域网只读 HTTP 服务
android/                          另一个实现：WebView 壳 + 离线数据包导入
```

## 快速开始

```bash
git clone https://github.com/syw30666/luogu-mistake-book.git
cd luogu-mistake-book
pip install -r requirements.txt
python app.py
```

Windows 也可以直接双击 `启动.bat`（会检查虚拟环境）。

不想配环境的话，去 [Releases](https://github.com/syw30666/luogu-mistake-book/releases) 下载 `洛谷错题本.exe`，双击运行。

**数据位置**：默认在 `%USERPROFILE%\Documents\洛谷错题本数据`，整个目录复制走就是完整备份。

## 打包

```bash
pip install pyinstaller
pyinstaller 洛谷错题本.spec
```

产物在 `dist/洛谷错题本.exe`。详细步骤见 [BUILD.md](BUILD.md)。

## OCR 的几个坑（实现细节）

- **小图先放大**：截图宽度小于 900px 时先放大到 1200px，否则行高不足、识别率明显下降；
- **不要过度放大**：放得太大同样会让行高比例失真，所以只在小图时缩放；
- **行序重排**：OCR 返回的文本块不保证阅读顺序，按 `(行号, 列号)` 排序后再拼接，避免版面错乱。

## 已知限制

- OCR 对手写体和数学公式识别较差，需要手动改（设计上就允许编辑，OCR 只负责省打字）；
- 手机端是只读的，编辑要在桌面端完成；
- 单用户单机，没有多设备同步。

## Roadmap

- [ ] 公式识别（输出 LaTeX）
- [ ] 从洛谷页面直接抓题（省掉截图）
- [ ] 同一套数据层的网页版

## License

[MIT](LICENSE)

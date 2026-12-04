# 打包与发版

## 环境

- Windows 10/11
- Python 3.10+
- 打包工具：PyInstaller 6.x

## 本地打包

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
pip install pyinstaller

pyinstaller 洛谷错题本.spec
```

产物：`dist\洛谷错题本.exe`（单文件，约 110 MB）。

体积主要来自三部分：

1. `onnxruntime` 的推理库；
2. RapidOCR 自带的检测/识别模型；
3. Python 运行时。

> 首次启动会慢几秒，因为单文件模式要先把自己解压到临时目录；之后的启动会快很多。

## 发版步骤

1. 确认 `dist\洛谷错题本.exe` 能在干净环境跑起来（换一台没装 Python 的电脑试最稳）；
2. 提交代码并打标签：

   ```bat
   git add -A
   git commit -m "chore: release v1.0.0"
   git tag v1.0.0
   git push origin main --tags
   ```

3. 打开仓库的 **Releases → Draft a new release**，选 `v1.0.0`；
4. 标题写 `v1.0.0`，说明用下面的模板；
5. 把 `dist\洛谷错题本.exe` 拖进附件区。**建议上传前改成 ASCII 文件名**（如 `luogu-mistake-book-v1.1.0.exe`）：中文名经过某些命令行工具上传时会被改成 `default.exe`，README 里的下载名就对不上了；
6. 发布。

## Release 说明模板

```markdown
## 洛谷错题本 v1.0.0

本地优先的刷题错题管理工具：截图 OCR 录入、Markdown 笔记、间隔重复复习。

### 下载
- `洛谷错题本.exe`：Windows 单文件版，双击即用（首次启动约 5 秒）

### 功能
- 截图 OCR 录入（离线，RapidOCR + ONNX）
- Markdown 笔记与代码高亮
- SM-2 间隔重复复习
- 一键导出 Markdown / 手机只读包

### 注意
- 数据默认保存在 `文档\洛谷错题本数据`，升级前建议先备份该目录
- 若 Windows Defender 误报，请选择「仍要运行」（未做代码签名）
```

## 常见问题

**Q：exe 被杀毒软件拦了？**
A：未做代码签名，单文件打包容易被启发式误报。可以在 README 里提示用户「更多信息 → 仍要运行」，有条件的话后续做签名。

**Q：能不能不用单文件模式？**
A：把 spec 里的 `EXE(...)` 改成目录模式（去掉单文件结构）启动更快，但分发时要打包整个文件夹。

**Q：打出来的 exe 缺 OCR 模型？**
A：spec 里已经用 `collect_all('rapidocr_onnxruntime')` 把模型和 DLL 收进去了；如果换版本后报缺文件，检查这一行是否还在。

# Apache Tika 使用与上下文说明

本文档记录本项目中 Apache Tika 的使用方式，后续可作为 AI 协作上下文。

Tika 在本项目中的定位是：

```text
通用文档解析服务
```

Python 主流程负责 RAG 业务逻辑，Tika 只负责解析 doc/docx/pdf/html/txt/rtf 等常见文档，并通过 HTTP 返回文本和 metadata。

## 1. 当前使用版本

当前已拉取并测试通过的镜像：

```text
apache/tika:3.3.1.0
```

当前本地容器名称：

```text
rag-tika
```

当前服务地址：

```text
http://127.0.0.1:9998
```

当前项目配置位置：

```text
configs/v0.yaml
```

配置项：

```yaml
parsers:
  tika:
    enabled: true
    endpoint: http://127.0.0.1:9998
```

## 2. Tika 在项目中的调用边界

推荐架构：

```text
Python Pipeline
  -> 判断文件类型
  -> Markdown: 使用 Python Markdown parser
  -> doc/docx/pdf/html/txt/rtf: 调用 Tika Server
  -> 归一化为 ParsedDocument
```

当前 Python 入口：

```text
pipeline/parse_tika.py
```

当前统一 parse runner：

```text
pipeline/parse.py
```

Tika 解析结果会被归一化为：

```text
ParsedDocument
```

包含：

```text
doc_id
source_path
file_type
parser
title
metadata
canonical_text
sections
parse_warnings
```

注意：Tika 返回的普通文档目前不会自动生成 `sections`，因为 docx/pdf/html 的标题层级识别需要后续单独设计。

## 3. Docker 常用命令

### 3.1 拉取镜像

```powershell
docker pull apache/tika:3.3.1.0
```

### 3.2 启动容器

```powershell
docker run -d --name rag-tika -p 9998:9998 apache/tika:3.3.1.0
```

### 3.3 查看容器状态

```powershell
docker ps --filter name=rag-tika
```

### 3.4 查看日志

```powershell
docker logs rag-tika
```

持续查看：

```powershell
docker logs -f rag-tika
```

### 3.5 停止容器

```powershell
docker stop rag-tika
```

### 3.6 重新启动容器

```powershell
docker start rag-tika
```

### 3.7 删除容器

删除前需要先停止：

```powershell
docker stop rag-tika
docker rm rag-tika
```

### 3.8 重新创建容器

```powershell
docker rm rag-tika
docker run -d --name rag-tika -p 9998:9998 apache/tika:3.3.1.0
```

## 4. 连通性测试

### 4.1 查看 Tika 版本

PowerShell：

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:9998/version"
```

预期结果：

```text
Apache Tika 3.3.1
```

curl：

```bash
curl http://127.0.0.1:9998/version
```

### 4.2 Python 健康检查

```powershell
python -c "from pipeline.parse_tika import check_tika_available; print(check_tika_available('http://127.0.0.1:9998'))"
```

预期结果：

```text
True
```

当前 Codex 运行时使用的 Python 路径可能是：

```text
C:\Users\17718\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe
```

本地普通环境如果已经安装 Python，则直接使用：

```powershell
python
```

## 5. HTTP 调用方法

### 5.1 解析文本

PowerShell 示例：

```powershell
Invoke-RestMethod `
  -Method Put `
  -Uri "http://127.0.0.1:9998/tika" `
  -Headers @{Accept="text/plain"} `
  -ContentType "text/plain" `
  -InFile "data/raw/samples/tika_smoke.txt"
```

curl 示例：

```bash
curl -T data/raw/samples/tika_smoke.txt \
  -H "Accept: text/plain" \
  -H "Content-Type: text/plain" \
  http://127.0.0.1:9998/tika
```

### 5.2 获取 metadata

PowerShell 示例：

```powershell
Invoke-RestMethod `
  -Method Put `
  -Uri "http://127.0.0.1:9998/meta" `
  -Headers @{Accept="application/json"} `
  -ContentType "text/plain" `
  -InFile "data/raw/samples/tika_smoke.txt"
```

curl 示例：

```bash
curl -T data/raw/samples/tika_smoke.txt \
  -H "Accept: application/json" \
  -H "Content-Type: text/plain" \
  http://127.0.0.1:9998/meta
```

## 6. Python 调用实现

当前实现文件：

```text
pipeline/parse_tika.py
```

核心函数：

```python
check_tika_available(endpoint: str) -> bool
parse_tika_file(path: str | Path, doc_id: str, endpoint: str) -> ParsedDocument
```

当前实现要点：

1. 通过 `/version` 检查 Tika 是否可用。
2. 通过 `PUT /tika` 获取正文文本。
3. 通过 `PUT /meta` 获取 metadata。
4. 根据文件名推断 `Content-Type`。
5. 使用 `normalize_tika_text()` 清理 Tika 常见版式噪声。
6. Tika 不可用时返回带 `tika_server_unavailable` warning 的文档。
7. Tika 返回空文本时产生 `empty_text` warning。
8. PDF 文本过短时产生 `possible_scanned_pdf` warning。

曾经遇到的问题：

```text
如果调用 /tika 时不传 Content-Type，txt 文件可能返回空文本。
```

当前已在 `parse_tika.py` 中通过 `mimetypes.guess_type()` 修复。

当前 Tika 专用清理规则位于：

```text
pipeline/normalize.py
```

函数：

```python
normalize_tika_text()
```

当前清理内容：

```text
删除独占一行的 [image: ] / [image: decorative] 等图片占位
压缩 4 个以上连续空格或 tab
将行首的 • / · bullet 统一为 -
删除不可见控制字符
保留段落换行
```

注意：该函数只用于 Tika 输出，不用于 Markdown parser，避免误伤 Markdown 代码块和原始结构。

## 7. 当前项目验证命令

启动 Tika 后，运行：

```powershell
python -m pipeline.parse --config configs/v0.yaml
python -m pipeline.parse_quality --config configs/v0.yaml
```

预期：

```text
tika_available: true
num_failed: 0
non_empty_text_rate: 1.0
```

当前已验证的 Tika 测试文件：

```text
data/raw/samples/tika_smoke.txt
```

该文件应走 Tika 分支，而不是 Markdown parser。

## 8. 常见问题

### 8.1 Docker 权限不足

现象：

```text
permission denied while trying to connect to the docker API
```

处理：

```text
确认 Docker Desktop 已启动
确认当前用户有 Docker 访问权限
重启终端
必要时以管理员权限运行终端
```

### 8.2 端口 9998 被占用

查看占用：

```powershell
netstat -ano | findstr :9998
```

解决：

```text
停止占用端口的进程
或改用其他端口，例如 9999
```

如果改端口，需要同步修改：

```text
configs/v0.yaml
```

### 8.3 Tika 可用但解析为空

可能原因：

```text
Content-Type 不正确
文件本身为空
PDF 是扫描件
文件加密
文件格式损坏
Tika parser 不支持该格式
```

排查顺序：

1. 用 PowerShell 或 curl 直接调用 `/tika`。
2. 确认返回文本是否为空。
3. 检查 `results/parse_errors.v0.jsonl`。
4. 检查 `parse_warnings`。
5. 对 PDF 检查是否为扫描件。

### 8.4 Docker Hub 拉取慢

国内云服务器可能拉取 Docker Hub 镜像较慢。

可选处理：

```text
配置镜像加速
使用阿里云/腾讯云容器镜像服务
把 apache/tika:3.3.1.0 推到自己的私有镜像仓库
```

## 9. 后续部署注意事项

本地开发可以使用：

```text
127.0.0.1:9998
```

Docker Compose 部署时应使用服务名：

```text
http://tika:9998
```

云服务器部署时不建议把 Tika 暴露公网。

推荐访问关系：

```text
外部用户
  -> Python API
  -> 内网调用 Tika
```

不推荐：

```text
外部用户
  -> 直接访问 Tika:9998
```

生产化时需要考虑：

```text
固定镜像版本
限制上传文件大小
设置解析超时
限制 Tika 容器 CPU 和内存
增加 healthcheck
记录 parse warning
对解析失败文件保留错误日志
```

## 10. 与后续 RAG 阶段的关系

Tika 的输出不是最终 RAG 输入，而是中间层：

```text
Tika raw text / metadata
  -> ParsedDocument
  -> Chunk
  -> Embedding
  -> Retrieval
  -> Rerank
  -> Evaluation
```

当前 v0 只要求：

```text
文档能解析
文本非空
warning 可追踪
parse quality 可统计
```

后续 v1 才进入：

```text
固定分块
embedding
向量库
检索 smoke test
```

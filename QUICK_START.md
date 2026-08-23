# 快速使用

## 环境准备

- Linux x86_64；Python 3.11 或 3.12，与包内受保护运行组件的平台和 Python 版本保持一致。Docker 模板固定使用 Python 3.12。
- 执行 `python3 -m pip install -r requirements.txt` 安装依赖。

## 授权准备

通过 Web 驾驶舱的授权申请功能采集硬件指纹并生成申请 JSON，将申请文件交给发行方签发。申请 JSON 文件名可以自定义。收到 `license.rkey` 后放到发行目录根部。

## 启动

```bash
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

访问 `http://127.0.0.1:8765/`。首次使用建议依次检查授权状态、标准数据接口校验、能力演示和运行结果。

## Docker

Docker 授权与容器运行标识绑定。发行模板已固定容器主机名，并通过
`DECISIOWORKS_CONTAINER_MAC` 提供稳定、可配置的容器 MAC；应先确定该值并启动容器，
再从同一容器采集授权申请。授权签发后不要改变该值，迁移容器或调整运行标识时需重新申请授权。

```bash
DECISIOWORKS_CONTAINER_MAC=02:42:ac:14:00:14 DECISIOWORKS_LICENSE_FILE=/absolute/path/license.rkey docker compose -f docker-compose.commercial.yml up --build
```

客户数据可放入 `customer_data/`，容器内只读挂载到 `/app/customer_data`。

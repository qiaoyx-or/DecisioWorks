# 快速使用

## 环境准备

以下命令均从发行包根目录执行，该目录包含 `requirements.txt`、`web_cockpit/` 和 `DataSets/`。阅读 `en/` 下的英文文档时，也使用同一发行包根目录运行命令。

- Linux x86_64；Python 3.11 或 3.12，与包内受保护运行组件的平台和 Python 版本保持一致。Docker 模板固定使用 Python 3.12。
- 执行 `python3 -m pip install -r requirements.txt` 安装依赖。

## 授权准备

首次申请时，先按下一节启动 Web 驾驶舱。未取得授权也可以打开页面并使用授权申请功能；生产计划与排程求解需要有效授权。

在准备实际运行的机器上采集硬件指纹并下载申请 JSON，将申请文件交给发行方签发。申请 JSON 文件名可以自定义。收到 `license.rkey` 后放到发行包根目录，重启 Web 服务并查看授权状态。Docker 部署使用后文的容器内采集流程。

## 启动

```bash
python3 web_cockpit/demo_console_api.py --host 127.0.0.1 --port 8765
```

访问 `http://127.0.0.1:8765/`。首次使用建议依次检查授权状态、标准数据接口校验、能力演示和运行结果。

## Docker

以下命令使用 Linux shell，并要求 Docker Engine 与 Docker Compose 插件可用，可先执行 `docker compose version` 确认。容器使用 Python 3.12，镜像构建会安装发行包的依赖。

**1. 准备镜像和固定运行标识。** 从完整发行包构建镜像，授权文件和客户数据放在构建目录之外，再通过只读挂载提供给容器。以下 MAC 是示例；同一网络中的不同部署应分别设置，申请后保持所选值不变。

如果此前已在本机发行目录放入授权或客户数据，使用另一份干净的发行包副本构建镜像。

```bash
export DECISIOWORKS_CONTAINER_MAC=02:42:ac:14:00:14
docker build -f Dockerfile.commercial -t decisioworks-commercial:latest .
mkdir -p ../decisioworks-license
```

**2. 首次申请时，在一次性容器中生成请求。** 这一步不需要已有授权文件，也不启动 Web 服务。该容器使用正式运行相同的镜像、主机名和 MAC；生成的 JSON 保存到宿主机。

```bash
docker run --rm --pull never \
  --hostname decisioworks-commercial \
  --mac-address "$DECISIOWORKS_CONTAINER_MAC" \
  decisioworks-commercial:latest \
  python3 -c "import json; from web_cockpit.license_request import build_license_request; print(json.dumps(build_license_request(), ensure_ascii=False, indent=2))" \
  > ../decisioworks-license/request.json
python3 -m json.tool ../decisioworks-license/request.json > /dev/null
```

确认命令成功后，将 `request.json` 交给发行方。默认申请内容为专业授权、365 天，实际权限与期限以签发结果为准；其他授权需求可随申请文件一起说明。已有匹配授权时可跳过申请步骤。

**3. 挂载收到的授权并启动。** 将签发文件放在 `../decisioworks-license/license.rkey`，或把下面变量改为它的实际绝对路径。文件必须存在，并允许容器运行用户（UID `10001`）读取。

```bash
export DECISIOWORKS_LICENSE_FILE="$(realpath ../decisioworks-license/license.rkey)"
docker compose -f docker-compose.commercial.yml up -d --no-build --pull never
```

打开 `http://127.0.0.1:8765/`，检查授权状态并运行随包场景。`--no-build --pull never` 使用申请时准备的本地镜像，不重新构建或拉取，参数说明见 [Docker Compose 启动参考](https://docs.docker.com/reference/cli/docker/compose/up/)。

客户数据默认从 `customer_data/` 只读挂载到 `/app/customer_data`；也可用 `DECISIOWORKS_DATA_DIR` 指定构建目录外的路径。采用默认位置时，应在镜像构建完成后再放入数据。后续启动继续使用相同的宿主机、镜像、主机名与 MAC；环境或运行标识变更时重新采集申请。已有 `.env` 或启动脚本可用于保存这些部署变量，见 [Compose 环境变量说明](https://docs.docker.com/compose/how-tos/environment-variables/variable-interpolation/)。

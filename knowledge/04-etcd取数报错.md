## 为什么 `error.log` 中会出现 "failed to fetch data from etcd, failed to read etcd dir, etcd key: xxxxxx" 的错误？

请按照以下步骤进行故障排除：

1. 确保 Apache APISIX 和集群中的 etcd 部署之间没有任何网络问题。
2. 如果网络正常，请检查是否为 etcd 启用了[gRPC gateway](https://etcd.io/docs/v3.4.0/dev-guide/api_grpc_gateway/)。默认状态取决于你是使用命令行还是配置文件来启动 etcd 服务器。

- 如果使用命令行选项，默认启用 gRPC 网关。可以手动启用，如下所示：

```shell
etcd --enable-grpc-gateway --data-dir=/path/to/data
```

**注意**：当运行 `etcd --help` 时，这个参数不会显示。

- 如果使用配置文件，默认关闭 gRPC 网关。你可以手动启用，如下所示：

  在 `etcd.json` 配置：

```json
{
    "enable-grpc-gateway": true,
    "data-dir": "/path/to/data"
}
```

  在 `etcd.conf.yml` 配置

```yml
enable-grpc-gateway: true
```

**注意**：事实上这种差别已经在 etcd 的 master 分支中消除，但并没有向后兼容到已经发布的版本中，所以在部署 etcd 集群时，依然需要小心。

# 风暴海岸微信绑定

微信端和平台代码由 [42task/maya-server](https://github.com/42task/maya-server) 单独管理，需有该私有仓库的读取权限。平台 `publish` 分支的 [adf394f](https://github.com/42task/maya-server/commit/adf394f3981e0de64f0d632db41446c6a37563ce) 包含 API 改动。小程序 `feature/stormcliff-mini` 分支的 [3ba5bd5](https://github.com/42task/maya-server/commit/3ba5bd5b744ede4c5f49379e2eb1db0117d1b1f1) 包含两端改动，可直接检出联调。

## 绑定流程

1. 微信小程序首页选择「风暴海岸 · Rokid 眼镜」。已有的《风暴海崖》文字游戏入口保留。
2. 页面读取本游戏的绑定。已有签名绑定可回眼镜直接玩。首次绑定需按平台要求授权手机号，再显示二维码。
3. 用眼镜内的《风暴海岸》扫码，在手机上点选与眼镜一致的六位数字。号码不一致时取消。二维码有效期为两分钟，离开页面会关闭本次扫码。
4. 手机等眼镜领取成功再显示已绑定。主动换绑会替换当前账号在本游戏的旧设备会话。已关联 Rokid 账号时隐藏换绑入口，避免更改账号关联。
5. 眼镜选择「多人世界」→「进入多人世界」。同伴用另一个微信账号进入《风暴海崖》，到同一地点后，发送 `说 你好`。同一个微信账号在两端登录会接管原角色。

## 接口范围

平台 API 根地址为 `https://g.4mr.cn/api/v1`。所有游戏绑定请求统一使用 `/games/storm-coast` 前缀。小程序登录及手机号验证沿用平台账号接口。

- 小程序先读取 `GET /me`，校验账号、游戏、签名状态及绑定标识。新建二维码使用 `POST /bindings` 和 `{"secure":true}`，直接使用服务端返回的图片，检查配套文本严格匹配 `https://g.4mr.cn/bind?ticket=<64位小写十六进制>&mode=secure&gameId=storm-coast`。
- 眼镜向 `POST /bindings/device/pending` 发起申请。手机用当前票据调用 `POST /bindings/device/pending/list`，仅列出未过期、号码唯一的绑定申请。用户点选后调用 `POST /bindings/device/pending/:requestId/confirm`，请求体为 `{}`。眼镜通过 `POST /bindings/device/pending/:requestId/redeem` 领取，手机只轮询 `GET /me`。
- 票据和登录凭据不进入页面渲染数据，二维码临时文件在确认、切后台及超时时删除。会话变化后不自动重放写入。页面不申请 BLE 密钥，不复用其他游戏的设备凭据。

## 多人游戏账号验证

多人游戏服务用眼镜的 Bearer 令牌请求 `GET /api/v1/games/storm-coast/me`。仅本游戏的有效设备会话会得到 `sessionKind: "device"`、`gameId: "storm-coast"` 和 `signed`。仅当这三个字段分别为 `device`、`storm-coast`、`true`，且 `deviceBound === true` 时，才可采用响应中的 `user.id` 识别玩家。小程序会话不返回 `sessionKind`，其他游戏的令牌无法访问该路径。

`signed` 来自会话关联的 `game_device_signature` 记录，说明当前绑定已开启设备签名。该读取接口只校验 Bearer 令牌，不能证明调用方持有设备签名密钥。多人服务应拒绝缺少必需字段的旧版响应，避免把普通微信登录当成眼镜会话。

## 配套仓库的历史验证记录

在配套仓库的 `apps/miniprogram` 目录执行 `node scripts/check.js` 和 `node --test tests/*.test.js`，452 项测试通过。平台 `app.ts` 和设备绑定集成测试通过 `node --check`。

使用本机已有镜像和全新的 MySQL 8.4、Redis 8.4 临时实例执行以下 API 测试，24 项全部通过。容器仅共享隔离的回环网络，未映射主机端口，测试结束后已清理。

```sh
node --test --test-concurrency=1 tests/integration/device-binding.test.ts tests/integration/rokid-identity.test.ts
```

测试确认安全扫码领取后，仅凭本游戏的有效设备令牌读取账号即可得到上述多人验证字段，且解绑会使该令牌失效。第三方账号提供方使用测试替身，微信和眼镜真机尚未联调。

本次发布另用临时 MySQL 和 Redis 验证了 188 项单元与 HTTP 测试、122 项集成测试和 10 项成品运行检查。单独安装眼镜包不会新增微信入口。

# SKJ 智能马桶
从本地 NearHome 控制器独立出的 Android BLE 项目。支持识别 VCX-Knob 服务，用户扫描后明确选择自己的设备；不保存任何特定设备地址。无需云、网关或 Root；应用不包含联网权限。
## 构建
Android SDK 35、Gradle 8.x/9.x（需兼容 AGP 8.13.2）、Java 17 或兼容 JDK，Android 13+。
`gradle assembleDebug` 生成 debug APK。Debug 签名只用于本地验证，不是正式发布签名。
## 操作
打开后手动授权附近设备并扫描、选择设备。在安全现场先验证只读状态、再逐一测试；任何 GATT 写入成功不代表物理动作成功。
冲洗、烘干还要求近期入座状态且手动确认。无法替代设备固有安全保护；停止未确认时使用实体遥控器。无后台远程操作及 HA 集成。
其他功能仅是已知协议请求的试用，未实地验证；翻圈、水压、雷达、自动动作等参数有歧义的功能未开放。
详见 [协议与测试范围](docs/PROTOCOL.md)。

## Home Assistant
另附独立本地只读自定义集成，见 [安装及验证说明](docs/HOME_ASSISTANT.md)；没有控制服务，尚需真实 HA 与 BLE 代理环境验收。

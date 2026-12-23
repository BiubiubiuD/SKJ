# SKJ Home Assistant 自定义集成 0.1.0（本地只读）

独立于 Android APP。HA 的 Bluetooth 集成选择本机蓝牙或具有主动连接能力的 ESPHome Bluetooth Proxy；不直接按地址创建系统客户端，不需要 MQTT、Android 中继或云。没有发送 GATT 控制指令、公开动作或自动配对；只订阅蓝牙通知。实际 HA 版本和设备/代理联调尚未执行。

## 安装与验证
1. 先备份 HA。将整个 custom_components/skj 目录复制到 HA 配置目录的 custom_components/skj（不要覆盖其他集成）。重启 HA。
2. 设置 → 设备和服务，确认 Bluetooth 集成正常；本机蓝牙可用，或 ESPHome 的 Bluetooth Proxy 可主动连接设备。暂时退出原厂 APP、NearHome 和其它同设备集成，避免占用 BLE 连接。
3. 添加集成，搜索 SKJ。选择自己设备的 VCX-Knob 名称或 FFA0 服务候选；若没有设备，检查距离及主动代理。安装过程不发连接前控制指令，配置后订阅 FFA2。
4. 查看夜灯状态、水/座/风温档位（不是实际温度）。入座传感器涉及隐私，默认禁用，需要时手动在实体管理中启用。先仅比较实际操作实体遥控器或设备产生的自然状态，不在 HA 调整马桶。
5. 断开代理或关闭本机蓝牙时实体应不可用；即使连接仍在，单个字段十秒没有有效回报也会过期。恢复后重新收到各自有效数据才恢复可用。移除集成会断开订阅。
6. 若没有回报，先查看 HA Bluetooth 诊断、设备占用和代理支持，不通过发送未知命令、关闭安全保护或强制配对来排查。

## 范围
- 学自现有 Android 协议结构，接受完整的八字节、固定头部、校验和正确的状态通知，只解析类型 01 和 02 的已知字段。
- 不上报含义不明的水压、滤芯、雷达、座圈力度等字段。非法温度档位会使该档位不可用，不沿用上值。
- 不将通知或推断当作安全互锁，不创建升降、冲洗、加热、烘干、清洗动作。入座状态不可用于人体安全保护。
- BLE 配对和设备身份需要现场确认；服务 UUID/广播名只是候选标识，不能证明身份。不提交家庭设备地址或真实回包。
- 同设备已知 APP/集成可能独占连接；本集成订阅时请先断开其他控制链路。

## 开发与验证状态
适配 HA 官方 Bluetooth API 和 HA Bluetooth 依赖内的 bleak-retry-connector。仅在离线环境执行合成协议、配置筛选和状态过期测试；没有安装 HA/bleak，也没有真实设备访问。本机适配器和 ESPHome 主动代理都是设计目标，不宣称已实机验证。

参考：[HA Bluetooth 开发说明](https://contributors.home-assistant.io/core/integrations/bluetooth/) · [Config flow](https://contributors.home-assistant.io/core/integrations/config-flow/)

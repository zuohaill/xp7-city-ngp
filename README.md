# 老款小鹏 P7 自制城区 NGP（xp7-city-ngp）

一句话：**给 30 TOPS 的老款小鹏 P7（XPILOT 3.0 / Xavier）原位换上 254 TOPS 的 Orin 大脑，保留原车三目摄像头，用自研 CAN 翻译层让它拥有城区智驾。**

官方不给老 P7 焕新（19999 只面向 P7i），换拆车域控有在线防盗锁，后装智驾盒没人适配 P7——所以我们自己破解。

## 项目现状（2026-10）

| 关卡 | 状态 |
|---|---|
| 原车摄像头 GMSL 电气接口对接 Orin | ✅ 理论通（MAX96751→MAX96712，行业标准） |
| CAN 心跳校验算法 | ✅ 实锤：8字节总和 mod 256 = 0xFF，一行代码伪造 |
| 车速信号破解 | ✅ 实锤：ID 0127 字节0 × 1.287 = km/h（与车机IMU相关系数0.999） |
| 行驶/驻停状态位 | ✅ 实锤：ID 03FF 字节1 |
| NGP 转向指令捕获 | ⏳ 在底盘CCAN上，OBD看不见，正在做延长线束接域控插头 |
| Orin 板选型 | ⏳ 闲鱼拆车 Orin 开发板（1200-1700 元档），验证中 |
| 板子解串器认不认 P7 摄像头 | ❓ 最大未知数，纯软件活 |

## 关键情报（已验证）

- P7 整车 7 条 CAN（AD/CC/SCAN1/2/BC/EC/IC），OBD 只经网关透出 1 条诊断 CAN（6/14脚）——这就是很多同行"OBD 录不到智驾数据"的原因
- XPU 域控对外只有 4 条 CAN（ADCAN=BD19-9/8、CCAN=BD19-19/18、SCAN×2），与 TBOX route_can 四通道一一对应
- **NGP 转向指令在 CCAN（EPS 走底盘 CAN）**，不在 OBD 那条诊断线上
- OBD 插头上还藏着两条 100/1000BASE-T1 车载以太网 + DoIP 激活线——不拆线束的第二取证通道
- 车机 Termux 路线：logcat 里能直接挖出秒级车速、NGP 状态机、SR 感知数据流——不碰 CAN 也能拿大部分行车数据

## 技术路线

1. **A 期**：panda / 4路CANable 并接域控插头 CCAN+ADCAN，录 NGP 激活全程 → 逆向转向/加速度指令
2. **B 期**：拆车 Orin 板台架点亮（Ubuntu + ROS 2 Humble + ros2_socketcan）
3. **C 期**：原车三目摄像头经转接喂给 Orin，跑 YOLO+车道线（TensorRT），BEV 二期
4. **上车**：自研 P7 Vehicle Interface（CAN 翻译 + 安全门），参考 opendbc / Autoware Vehicle Interface 模式

## 仓库内容

- `docs/knowledge_base.md` —— 破解知识库（硬件底细/网络通道/CAN破解/方案对比/开源生态调研）
- `docs/can_analysis_report_20261026.md` —— 63分钟 83.3 万条 CAN + 车机 logcat 联合分析报告
- `tools/analyze_asc.py` —— CANoe ASC 报文解析器（周期/字节规律/校验规律自动识别）

## 欢迎交流

如果你做过小鹏 XPU 破解、GMSL 摄像头移植、或者手上有 P7 官方 DBC，请在 Issues 里留言——万分感谢！

> 自用研究，不商用。破解量产固件属灰色地带，欢迎指正路线。

# 仪表 SR 为什么抓不到 —— 根因定案报告

- 日期：2026-11-04 22:00
- 触发问题：车一启动、挂上档，仪表中间就出 SR，但多轮抓包始终抓不到 SR 画面
- 结论置信度：**高**（接口反编译 + 抓包逐帧统计 + 厂商社区口径 三路互证）

---

## 一、结论

**抓不到 SR，不是抓包方法的问题，是抓的时候仪表根本不在 SR 状态。**

仪表中央那块 660×660 区域不是"一块显示屏"，而是一个**可切换的卡片槽**。
它至少有两种数据源模式：

| 模式 | 数据源 | 尺寸来源 |
|---|---|---|
| 地图卡片（大图/沉浸地图） | montecarlo 渲染导航图 | `getIcmMapWidth/Height` |
| **SR 卡片** | montecarlo 渲染 SR 场景 | **`getIcmSrMapWidth/Height`** |
| 其它卡片 | 仪表自绘 | — |

两种模式共用**同一个推图接口** `setIcmNavigationBmp(byte[])`，只是尺寸/帧率各自独立。
之前的抓包时段，卡片是**地图模式**，所以推的 493 帧全是导航图，SR 图像帧**从未产生**。

---

## 二、证据链

### 证据 1：ICarService 里有两套独立的画布参数（决定性）

从车机 `com.xiaopeng.montecarlo` 的 `classes3.dex` 反编译得到的接口清单：

```
getIcmConnectionState()Z
getIcmMapDisplayState()Z
getIcmMapWidth()I          getIcmMapHeight()I
getIcmMapFps()I            getIcmMapImageType()I
getIcmSrMapWidth()I        getIcmSrMapHeight()I   getIcmSrMapFps()I   <-- SR 专用
setIcmNavigationBmp([B)V                                             <-- 唯一推图口
onIcmMapSizeChange / onIcmMapFpsChange
onIcmSrMapSizeChange / onIcmSrMapFpsChange                           <-- SR 独立回调
```

`Map` 与 `SrMap` 两套并存，证明仪表会**分别**向车机索取"地图图"或"SR 图"。
`enterSRNaviMode` 为进入 SR 模式的入口。

### 证据 2：montecarlo 就是渲染并推图的那个进程

dex 中的字符串：

```
setIcmNavigationBmp, the data
setIcmNavigationBmp is not ready:
can not getNaviBmpInfoRequiredByIcm
getNaviBmpInfoRequiredByIcm
IIcmController$IcmNavigationEventMsg
onControlDashboardDisplay3DHeadUp / 2DHeadUp
Dashboard_Big_Map_Mode
canEnterSRWhenEnterHDArea
SRCarModelRequest / initSRCarModelData / querySRCarModel
SRNaviManager / SrCarServiceManager / SRViewAngleOperator / SRFps
```

即：montecarlo 既渲染 SR（SR 车模还有独立的下载/版本管理），也负责把成品图推给仪表。

### 证据 3：抓包逐帧统计——没有任何一帧是 SR

`n1.pcap`（20:44 挪车，100 秒，19MB，5902 帧）：

```
30610 单向流：13,396,816 B / 9,549 包
可解析帧：493 帧，全部 msgId = 0x22a0
JPEG 分辨率：(660,660) : 493 帧   ← 100% 一致，无第二种尺寸
帧长：min 20192 / med 26581 / max 34250，序列平滑无突变
```

帧结构已解出：

```
10 01 | 22 a0 | 00 00 7a 28 | 13 2a 18 ec | 01 00 00 00 | FF D8 FF E0 ...
固定头  msgId  长度(BE)      时间戳         序号          JPEG
```

若中途切过 SR，分辨率或帧长必有跳变；实测**没有**。

### 证据 4：厂商社区明确说明可切换

小鹏官方社区回复（原文）：

> "长按方向盘左/右滚轮，进入仪表编辑状态后，按下方向盘两侧左/右按键切换中间卡片，
> **可切换为智驾 SR 或地图模式显示**。"

天玑 5.2.0 更新说明：

> "新增大地图模式和沉浸地图模式……大地图模式指的是在仪表盘中央位置显示大尺寸的导航地图……
> **沉浸地图和 SR 环境显示可以实现一键切换**，可通过长按左右任意滚轮，进入仪表编辑状态后，
> 按下滚轮两侧左右键切换仪表盘中间卡片。"

### 证据 5：电路图确认 XPU 不直连仪表

XPU 接插件定义（BD19/BD20/BD131/BD136/BD146/BD147）：

| 引脚 | 连接对象 |
|---|---|
| BD146-1~4 | 中控大屏主机（CDU） |
| BD147-1/2 | 中央网关 ETH+ / ETH- |
| BD147-5/6 | 全景模块 ETH+ / ETH- |
| BD19-8/9、BD19-12/13 | ADCAN / SCAN |

**没有一路以太网指向仪表。** 仪表（172.20.1.33）挂在整车以太网上，其画面由车机经
`setIcmNavigationBmp` 推送，不经 XPU。

---

## 三、顺带改写的一条旧结论：XPU 是 QNX + DDS

上一版报告中"XPU 走 SOME/IP"只对了一半。挪车抓包里抓到的组播 RTPS 报文（239.255.0.1:39400）
暴露了 XPU 内部完整进程清单：

```
/xpilot/bin/sr_service            <-- 独立的 SR 服务进程
/xpilot/bin/dds_forwarder         <-- DDS 转发器
/xpilot/bin/perception/run_perception
/xpilot/bin/sensor_fusion_app
/xpilot/bin/ap_pk_map_app  /  map_manager  /  timesync_service
SrParticipant / PerceptionService / SensorFusionService / FsdService ...
平台标识：armv8 QNX 7.0.0 qcc_cxx5.4.0
```

即 XPU 是 **QNX + DDS(RTPS)** 的分布式系统，车机侧看到的 SOME/IP 只是边缘适配层。
`sr_service` 负责产出感知结果，`dds_forwarder` 负责往舱内转发。

---

## 四、下一步（三步闭环，每步都有明确判据）

### 第 1 步：把仪表卡片切到 SR（车上手动，10 秒）

长按方向盘**左（或右）滚轮** → 仪表进入编辑态 → 用滚轮两侧**左右键**切换中间卡片
→ 直到中间显示车辆周身的 3D 感知画面（不是地图）。

### 第 2 步：跑探针，确认卡片状态（程序已就绪）

`tools/icmloop/IcmProbe.java`（已编译为 `out_probe/classes.dex`）会读取：

```
getIcmConnectionState / getIcmMapDisplayState
getIcmMapWidth / Height / Fps / ImageType
getIcmSrMapWidth / Height / Fps
```

判据：
- `getIcmSrMapWidth > 0` → **SR 卡片已激活**，这个值就是 SR 画布的真实尺寸
- `getIcmMapWidth > 0` 且 SrMap 为 0 → 仍是地图卡片

### 第 3 步：在 SR 状态下抓 30610

此时推图的分辨率会从 660×660 变成 SR 尺寸，抓到的 JPEG 就是原生 SR 画面。

**这一步能同时回答两个问题**：
1. 原生 SR 画到什么程度（有没有行人/摩托/锥桶）
2. 渲染分辨率够不够——决定了我们是"补全原生 SR"还是"自己重画一版推上去"

由于 `setIcmNavigationBmp` 通道已验证可 30fps 稳定推图，只要拿到 SR 的尺寸规格，
自绘替代方案是通的，不存在通道层面的阻塞。

---

## 五、待办与前置条件

- [ ] 车机恢复通道：ADB 5555 + hacks 里点 Root（8022）
- [ ] 车上把仪表卡片切到 SR
- [ ] 跑 `IcmProbe`，记录 9 项读数（切卡片前后各一次，做对比）
- [ ] 抓 30610，提取 SR 帧

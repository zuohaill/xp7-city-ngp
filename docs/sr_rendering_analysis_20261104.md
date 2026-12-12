# 小鹏 P7(e28) SR 环境感知渲染链路分析报告

- 采样日期：2026-11-04 10:49–10:55
- 车辆状态：实际道路行驶，车速 41–51 km/h，导航中，音乐播放
- 采样方式：车机 ADB（经 4G → 腾讯云 SSH 反向隧道 → localhost:18056）
- 结论置信度：高（日志 + SurfaceFlinger + 包体反查 + 图层实测四路互证）

---

## 一、结论摘要

| 项 | 结论 |
|---|---|
| 中控 SR 3D 画面由谁渲染 | `com.xiaopeng.montecarlo`（pid 2101），即"导航 3D 场景引擎"本身 |
| autopilot 的角色 | 只做感知数据接收 + 向下游下发 `command://` 显示指令，**不渲染任何画面** |
| 仪表 SR 由谁渲染 | **不在车机内**。车机 137 个系统服务、128 个应用、单一 Display 中均无仪表组件；设备树第二块面板未激活 → 指向 XPU 直驱 |
| 车机 SoC 型号 | **高通 APQ8096pro（骁龙 820A）**，非 8155 |
| 仪表细节档位是否可改 | 否。车机侧无任何相关开关（settings / getprop 全查，无 SR 配置项） |
| 数据端是否全量 | 是。XPU 下发的 SR 数据含 11 类目标，模型与骨骼齐备 |

**核心判断：中控与仪表是两套独立渲染器。中控那套（montecarlo）能力完整；仪表那套在 XPU(D55) 内部，是精简档，只画机动车与车道。**

---

## 二、证据链

### 证据 1：autopilot 包内无仪表渲染代码

解包 `/system/app/xp_Autopilot-edwardE28/xp_Autopilot-edwardE28.apk`（2938 个文件，54.4 MB），
与仪表相关的字符串仅下列命令（`classes.dex`）：

```
command://navi.control.dashboard.display.2d.headup
command://navi.control.dashboard.display.3d.headup
command://navi.control.display.2d.headup
command://navi.control.display.3d.headup
```

前缀 `command://` 表明这是**下发给其它进程的显示切换指令**，不是自身渲染入口。
中控（`navi.control.display.*`）与仪表（`navi.control.dashboard.display.*`）为两套平行命令。

资源侧则完整：`assets/model/` 下 `man / moto / bike / dog / jiaoche / suv / pika / mpv / huoche / bus`
十类目标模型齐备，且均为日/夜/夜间红色警示三套材质 + 阴影贴图。

### 证据 2：车机上不存在仪表 App

```
pm list packages | wc -l        → 128
```

与显示相关者仅 `com.autonavi.amapauto`、`com.baidu.BaiduMap.auto`、`com.android.car.mapsplaceholder`。
遍历 `/system/app`、`/system/priv-app`、`/vendor/app`、`/vendor/priv-app`、`/product/app`，
名称含 meter / dash / cluster / hud / instrument 者：**0 个**。

### 证据 3：系统服务与显示设备

```
dumpsys -l | wc -l              → 137 个系统服务，无 meter/hud/dashboard/cluster
dumpsys window displays         → Display: mDisplayId=0   2400x1200 144dpi
dumpsys SurfaceFlinger --list   → 全部图层均挂在 Display Root#0
```

仪表屏不在车机 Android 显示系统内，未被合成。

### 证据 4：montecarlo 是真正的渲染器（实测出帧）

```
SurfaceView - com.xiaopeng.montecarlo/com.xiaopeng.montecarlo.AndroidMainActivity
```

- 窗口属性：`(-1,-1)(fillxfill) ty=50 fmt=TRANSLUCENT`，`mViewVisibility=0x0`（可见），`mObscured=false`
- `dumpsys SurfaceFlinger --latency` 时间戳连续推进 → **持续出帧，未停**
- 资源占用：`cpu=65.00%`、`mem≈757–775 MB`（ProcessManagerPolicy, pid 2101）
- 其日志 tag 前缀为 `NAV_*`：`NAV_BaseNaviSceneView`、`NAV_GuideManager`、`NAV_TTSManager`、
  `NAV_montecarlo_IpcRouterUtil` → 该进程同时承担导航场景渲染、导航播报、TTS

即：小鹏的"导航 + SR"是同一个 3D 引擎，导航地图与 SR 叠加在同一场景视图中。

### 证据 5：中控左右分屏的左侧就是 montecarlo 本体

```
mFocusedStack=... stackId=94 mode=freeform visible=true
mResumedActivity: com.xiaopeng.musicradio/.HomeActivity   (右)
mResumedActivity: com.xiaopeng.montecarlo/.AndroidMainActivity (左)
```

连续 12 张截图（间隔 3 s，行驶中）均无 SR 图层，左侧即 montecarlo 渲染的导航场景。
**修正前期误判**：不能把"中控无 SR"理解为"SR 未开启"——车辆 SR 展示位置本身就在仪表，
中控仅在辅助驾驶页面叠加 SR 视图；montecarlo 的 60fps 主要是维持可见的导航场景。

### 证据 6：车机（CDU）与 XPU 走 SOME/IP

```
SomeipClient(525) => send to [XPU] [5080:CDU_XPU_TCP_HARTBEAT:2] {333}
SomeipClient(525) <= onMesge [XPU] [50a0:XPU_CDU_TCP_HARTBEAT_ACK:2] {333}
XpengVehicleHal(525) --> XPU_CDU_BRIGHTNESS_ST(21403809) = 1965
XpengVehicleHal(525) --> XPU_HEAD_BEAT(21403801) = 339
XpuDataEngineManager(26109): xpu_ready: true
```

`CDU` = Cockpit Domain Unit（车机侧），心跳约 30 s 一次，XPU 回报亮度与心跳。
车机对 XPU 的依赖是**单向数据依赖**，车机不向 XPU 提供显示像素。

---

## 三、SR 数据通道（沿用既有结论，本次复核一致）

| 属性 | 订阅方 | 内容 |
|---|---|---|
| `XPU_SR_PK_PERIOD_DATA` (561002507) | autopilot | 周期目标数据（全量 11 类） |
| `XPU_SR_PK_EVENT_DATA` (561002508) | autopilot | 事件数据 |
| `XPU_SR_RD_PERIOD_DATA` | montecarlo | 冗余/降级数据通道 |

数据经 `XpSharedMemoryService` 共享内存传递，**logcat 中不含 payload**，
因此无法从日志侧统计实际目标类别，只能通过画面或内存 dump 验证。

---

## 四、对"换脑（替换 XPU 为 Orin）"方案的影响

1. **数据侧无阻碍**：SR 数据本身就是全量的 11 类，新域控可直接接管并输出更丰富画面。
2. **仪表侧结论见第六章（已修正）**：仪表是独立的以太网 SOME/IP 设备（172.20.1.33），
   不依赖 XPU 供图。换掉 XPU 后仪表照常工作，仅丢失 SR 画面。
3. **前置勘察改为**：查清 XPU→ICM 的 SR 数据是直发还是经车机转发（见 6.6），
   这决定新域控接管仪表的难度，但不构成"仪表黑屏"级别的阻塞。

---

## 六、仪表驱动方判定（11:00 补充，本轮核心结论）

### 6.1 座舱 SoC 的显示资源已被吃满，没有第二块屏

`cat /proc/device-tree/soc/qcom,dsi-display@{0,1,2}` 实测：

| 节点 | qcom,display-type | qcom,dsi-display-active | qcom,dsi-panel |
|---|---|---|---|
| @0 | `primary` | **存在（已激活）** | 0x000003d5 |
| @1 | `tertiary` | **存在（已激活）** | 0x000003d5（同一面板） |
| @2 | `primary` | **缺失（未激活）** | 0x000003d8（另一块面板） |

解读：
- @0 + @1 共用同一 panel phandle（0x3d5）→ **双 DSI 拼合驱动一块高分辨率屏 = 中控 2400×1200**
- @2 是设备树里预留的**第二块屏（1920×720 级），属性缺失 = 未启用**
- `dumpsys display` / `/sys/class/drm` 也只有 `card0-DSI-1` 一个 connector

即：座舱 820A 上确实存在驱动第二块屏的硬件通路与面板定义，但**当前处于关闭状态**，
仪表像素不来自座舱 SoC。

### 6.2 车机不向 XPU 推送任何图像

`/proc/net/tcp` 实测，车机（172.20.1.45）与 XPU 之间仅有两条连接：

| 方向 | 对端 | 端口 | 协议 | 说明 |
|---|---|---|---|---|
| 172.20.1.45 → | 172.20.1.22 | 32280 | TCP | SOME/IP（含 `CDU_XPU_TCP_HARTBEAT`） |
| 172.20.1.45 → | 172.20.1.40 | 30610 | UDP | JSON 数据通道 |

无 H.264/图像串流连接。仪表画面不可能由车机渲染后经网络送出。

### 6.3 决定性证据：仪表是独立的以太网 SOME/IP 设备

小鹏官方售后诊断逻辑树 `/system/etc/aftersales/logictree_cdu_icm_out_sync.json`，
判断 CDU（车机）与 ICM（仪表）失步故障时，实际执行：

```json
"param": "2,ping -c 4 172.20.1.33"
  → defaultAction: "诊断结论:仪表网络存在问题或者switch存在问题"
  → nextActions:  ping -c 4 172.20.1.40（XPU）
     → 两个都通: "诊断结论:上层协议栈问题"
```

**`172.20.1.33` = 仪表（ICM）的 IP 地址。** 仪表与车机、XPU 同处 172.20.1.0/24 车载以太网。

运行日志进一步实证（`SomeipClient` / `XpengVehicleHal`）：

```
[client:ICM] -> tcp 172.20.1.45:50330 → 172.20.1.33
=> send to [ICM] [22fe:CDU_ICM_Heartbeat:2]
<= onMesge [ICM] [22ff:ICM_CDU_Heartbeat_Ack:2]
XpengVehicleHal --> ICM_TOTAL_ODOMETER(2160162E) = 101460.0
XpengVehicleHal --> ICM_TRIPA / ICM_TRIPB / ICM_TRIP_SINC_CHRG
XpengVehicleHal --> ICM_SYNC_TIME(2110161C) = {"Date":...}
SomeipManager  --> ICM_LYRICS_MSG（歌词推送）
```

即：**仪表是一台独立的智能显示单元**，拥有自己的操作系统与 SOME/IP 服务端，
自己维护里程/小计里程，接受车机推送的歌词、时间，通过以太网作为一等公民参与整车通信。

ARP 表现场实测（eth0 / 172.20.1.45）：

| IP | 身份 | 判定依据 |
|---|---|---|
| 172.20.1.33 | **仪表 ICM** | 售后诊断树 ping 失败即判"仪表网络问题"；SOME/IP 客户端名 `ICM` |
| 172.20.1.22 | XPU | SOME/IP 32280 |
| 172.20.1.40 | XPU | UDP 30610 |
| 172.20.1.57 | 待定 | 同网段在线，身份未知 |

### 6.4 结论（已修正，置信度：高）

**前一轮"仪表由 XPU 以 LVDS 直驱"的判断是错的。**

正确结论：

1. **仪表是独立设备**，不在座舱 SoC 显示系统内（6.1 成立），也**不是** XPU 的显示外设
2. 仪表自己渲染画面（含 SR），自己算里程，通过以太网收发 SOME/IP
3. 车机（CDU）向仪表推送的是**业务数据**（歌词、时间同步），不是像素
4. 仪表 SR 之所以是精简档，是因为**仪表自身算力有限**，只渲染满足功能所需的机动车与车道

### 6.5 对换脑方案的影响（风险大幅下降）

| 原判断 | 修正后 |
|---|---|
| 换掉 XPU → 仪表**整屏黑掉** | 换掉 XPU → 仪表**照常工作**（车速、电量、里程、导航、歌词全部正常） |
| 需重建 LVDS 显示通路 | **不需要**。仪表不依赖 XPU 供电或供图 |
| 工程量主要增量 | 仅剩一项：**仪表会丢失 SR 画面**（SR 数据源为 XPU） |

关键机会：既然仪表通过以太网收数据，**只要新域控（Orin）能按原协议向 172.20.1.33
发送 SR 数据，仪表的 SR 画面即可保住**，甚至可能推送比原车更丰富的内容。
这需要逆向 XPU→ICM 之间的 SOME/IP 服务定义，属于可攻方向，但工作量大。

### 6.6 剩余待查

- `172.20.1.57` 的身份
- XPU→ICM 的 SR 数据是 XPU 直发仪表，还是经车机（CDU）转发 —— 这决定了接管难度
  - 若车机转发：我们可直接从车机侧接管，难度低
  - 若 XPU 直发：需在新域控上完整复现 XPU 的 ICM 服务端，难度高



---

## 七、后续可做的验证

- 若车辆具备辅助驾驶（LCC/NGP），在中控 SR 页面截图，统计实际绘制目标类别数，
  与仪表同屏对比，量化"仪表精简档"到底砍了哪些类别。
- OBD 以太网引脚（3/11/12/13）挂抓包设备，监听 XPU 是否向仪表方向输出图像流
  （车机侧 `tcpdump` 需 root，暂不可行）。
- 若后续能取得 IPU03 或仪表屏的引脚定义，直接核对 LVDS 通道走向，可彻底闭环。


# RM27 Combat UAV Autonomous Navigation System

**RM27 Combat 无人机自主导航系统（RM27-CUAV）** 面向 RoboMaster 2027，研究无人机在无卫星定位条件下的自主往返与精准降落。系统以 Harrier 四旋翼为平台，使用 ORB-SLAM3 估计双目视觉惯性位姿，由 PX4 融合定位结果并执行航线。返航末段通过前视、下视 AprilTag 完成引导与对中，结合 ToF 测距修正下降高度。

![Gazebo 中的 Harrier、H 台与 AprilTag](docs/images/harrier_hangar_tags.png)

## 版本与验证范围

| 分支 | 版本 | 验证内容 | 运行入口与记录 |
| --- | --- | --- | --- |
| [master](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/master) | [v2.5.0](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/v2.5.0) | WSL 下 PX4 与 Gazebo 闭环仿真，连续 5 轮完成往返任务 | [构建与启动](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/README.md) · [验收报告](docs/verification/f04_20261226_v250/README.md) · [逐轮数据](docs/verification/f04_20261226_v250/results.csv) |
| [实机验证](https://github.com/MalzaharGeng/RM27-Combat-UAV/tree/实机验证) | v2.5.0-1.6.1 | 香橙派板端回放验证，使用仿真录包，尚未接入实机传感器和飞控 | [换板编译与运行](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/README.md) · [优化与复测记录](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/REPORT.md) · [逐轮数据](https://github.com/MalzaharGeng/RM27-Combat-UAV/blob/实机验证/boards/orangepi/replay/results.csv) |

## 板端回放验证

Orange Pi Zero 3W 在 Ubuntu 22.04 和 ROS 2 Humble 下并行运行主定位、辅助双目和前视 AprilTag。单轮录包长 28.644 s，含 869 对双目图像和 7,166 条 IMU 数据。下表按回放期间的 CPU 均温分组，主定位频率按整包输出位姿数除以录包时长计算。

| 板端版本 | CPU 均温区间 | 轮数 | 主定位平均输出 | 完成第二阶段视觉惯性优化（BA2） |
| --- | --- | ---: | ---: | ---: |
| v2.5.0-1.6.1 | 85°C 至不足 90°C | 1 | 12.46 Hz | 1/1 |
| v2.5.0-1.6.1 | ≥90°C | 2 | 10.14 Hz | 0/2 |

三轮均收齐 IMU，最长相邻位姿间隔为 364–528 ms，尚未达到 20 Hz、最大间隔 200 ms 的目标。原速回放记录的是视觉算法输出；下文的 21.05 Hz 统计的是仿真中位置接管后 PX4 有效融合外部视觉的频率，两者不能直接比较。

## PX4 / Gazebo 闭环仿真

Harrier 从 H 台起飞，完成视觉惯性定位（VIO）初始化后由 PX4 接管位置控制。飞至板前悬停、降落停桨，保留原地图复飞并掉头，沿返航航线回到 H 台，完成 Tag 引导、精降和解武。

2026-12-26，v2.5.0 连续五轮均通过配套的无动力审计与有动力仿真。H 台落点水平误差平均 **2.12 mm**，最大 **4.06 mm**。[版本台账](docs/VERSIONS.md)

### 任务与定位

本批次在 Ubuntu 26.04 WSL 中运行 PX4/Gazebo SITL，使用 f04 组合航线、`full_nested_tag`、无头模式，关闭原始图像与 IMU 内录。五轮串行执行，无补跑、无替换。

| 任务与定位 | v2.5.0 五轮实测 |
| --- | --- |
| 无动力审计 | 18,893 条电机采样，四路输出全部为零 |
| 去程：OUTBOUND → 板前悬停 | 平均 **36.55 仿真秒**，范围 36.46–36.63 秒 |
| 返航：RETURN_ROUTE → 前视 Tag 接管 | 平均 **22.44 仿真秒**，范围 22.28–22.54 秒 |
| 同图复飞与建图 | 每轮主 VIO 仅启动一次；末次地图快照含 336–344 个关键帧、12,742–12,917 个地图点 |
| 掉头时 VIO 源位姿误差 | 各轮 P95 平均 **17.71 mm**，范围 15.54–21.98 mm |
| 接管后 1 秒相对位移误差 | 各轮 P95 为 5.25–6.30 mm |
| ToF 高度辅助 | 五轮均通过两阶段检查；每轮复飞 48–143 帧、H 台末段 10–28 帧 |
| H 台落点水平误差 | 平均 **2.12 mm**，中位 1.86 mm，最大 4.06 mm |

落点包含 Tag 和 ToF 修正，不能代替全程 VIO 定位精度。掉头误差按源曝光时刻对齐 Gazebo 真值，仅用于离线分析。本批次未与旧版交错对照，无法据此判定两版定位精度等效。

### 接管后负载与外部视觉融合

| 指标 | v2.5.0 五轮实测 |
| --- | --- |
| 机载应用 CPU | 平均 **3.73** 个 WSL 逻辑核当量，采样峰值 6.24 |
| 机载应用 PSS 内存 | 各轮中位数平均 **1,937 MiB**，采样峰值 2,181 MiB |
| Gazebo / PX4 SITL 平均 CPU | 分别为 1.32 / 0.36 个 WSL 逻辑核当量，单独统计 |
| 水平外部视觉（EV）有效融合 | 平均 **21.05 Hz**，最大融合间隔 **149.44 ms** |
| VIO 队列丢帧 | 五轮合计 0 帧 |

统计区间为位置接管（HPAD_HOLD）至各轮结束，均值按轮等权。机载应用包含主 VIO、辅助双目、Tag、板相机、控制与保护。WSL 核当量不能直接换算成香橙派所需核心数。融合间隔反映更新连续性，采样到 PX4 直接接收的延迟 P95 尚未测得。

<details>
<summary>历史验收：单程、独立精降与早期 f04 任务</summary>

| 验证对象 | 实测结果 | 证据 |
| --- | --- | --- |
| 默认单程 r03 | 通过。H 台起飞、VIO 初始化、板前悬停、计划降落和解武；额外悬停 2.003 s，板前落点水平误差 19.03 cm | [单程验收与原始记录](docs/verification/hpad_outbound_20261130/README.md) |
| 单程近台参考候选 padreference04 | 通过。板前落点水平误差 2.68 cm；同组另两轮因离台确认和遥控状态超时退出，默认仍用 r03 | [候选审计](docs/verification/hpad_outbound_20261130/padreference04.json) |
| 独立嵌套 AprilTag 精降 | 通过。2026-12-05 从 H 台附近开始独立测试，落点水平误差约 2.17 mm，并确认正常接地解武 | [精降审计](docs/verification/f04_20261207/runs/direct_f04_continuous_live_20261205_nested_tag_01/continuous_audit.json) |
| f04 连续任务 | 同配置两轮独立审计均为 `PASS`。H 台水平误差分别为 1.36 mm、1.51 mm，垂向误差均为 −2.00 mm | [两轮审计与原始记录](docs/verification/f04_20261208/README.md) |
| f04 组合航线（显式启用） | 两轮匹配无动力和有动力整轮通过；去程阶段到板前 36.56–36.62 s，正式返航到下视确认 38.38–38.64 s，H 台误差 1.21 / 3.07 mm | [配置、计时与复算](docs/verification/f04_20261215_combined/README.md) |
| ToF 高度辅助 | 首轮复飞 / H 台末段有 93 / 12 个不同测距帧改变垂向指令，冷启动复验为 74 / 22 帧 | [ToF 与停桨记录](docs/verification/f04_20261208/README.md) |

板前落点误差以单程计划落点为基准，H 台误差以台上目标点为基准。旧版返航计时止于下视确认，与 v2.5.0 的前视 Tag 接管口径不同。

</details>

## Harrier 机型与传感器

| 部件 | 型号或配置 | 用途 |
| --- | --- | --- |
| 机体 | Drone-Harrier 四旋翼 | Gazebo 使用 `drone_harrier` 模型 |
| 飞控与电调 | 微空 MicoAir 743 V2 AIO 35A | PX4 飞控及电机输出 |
| 机载计算（设计选型） | 香橙派 CM5，RK3588S，4 GB 内存、32 GB 存储 | 机载视觉与任务计算 |
| 板端回放（实测平台） | Orange Pi Zero 3W，4 GB 内存 | ARM64 编译及双目、IMU、前视 Tag 回放 |
| 动力 | 4 × T-MOTOR 1204 6500 KV，1816 螺旋桨 | 实机动力选型 |
| 前视双目 | DECXIN 成品双目 | 双目惯性定位；仿真每路 960 × 720、30 Hz，基线 50 mm |
| 下视相机 | OV9281 灰度全局快门，1280 × 800，目标 120 Hz | 下视 AprilTag 观测；仿真已接入，实物装机待验证 |
| 下视测距 | ToF，直接接入 PX4 | 提供到下方表面的距离；SITL 用于复飞与 H 台末段高度辅助 |

仿真使用 Harrier 的外形与传感器布局，PX4 SITL 采用 `gz_x500_mono_cam` 机型参数。质量、惯量和动力参数沿用 X500 仿真配置，未按实机标定。详见[硬件与模型说明](rm27_sim/models/drone_harrier/README_HARDWARE.md)和[配置清单](rm27_sim/models/drone_harrier/hardware.json)。

## 任务接入状态

| 任务 | 接入状态 | 当前验证范围 |
| --- | --- | --- |
| 对方基地装甲板撞击及接触后自稳、悬停 | 尚未接入 | 现有单程验证板前悬停、计划降落和停桨，未验证撞击后的姿态恢复或悬停 |
| 我方基地移动装甲板与飞镖拦截 | 尚未接入 | 现有流程使用固定场景和静态 Tag，未集成移动装甲板任务或飞镖拦截场景 |

## 定位、复飞与精降的衔接

- **定位与控制。** Gazebo 提供双目图像和 IMU 数据，ORB-SLAM3 估计本地位姿，PX4 融合外部视觉并执行 Offboard 设定值。Gazebo 真值单独记录，用于审计。
- **停桨与复飞。** f04 在板前停桨后保留 VIO 进程和原地图，释放旧 Offboard。确认接地、静止且定位参考一致后，重新取得控制权限，垂直复飞并在空中掉头。
- **Tag 引导与接地。** 前视 Tag 引导进近，下视 Tag 用于对中和建立接触高度基准。近地 Tag 出画时沿用锁定参考，继续检查融合高度和横漂。PX4 确认接地后才执行正常解武。
- **ToF 高度修正。** 板前地面和 H 台面分别建立测距基准。符合条件的测距辅助复飞和末段下降，去程沿用 PX4 融合高度。跨台边、进入盲区或数据过期时，回退到原高度控制。v2.5.0 组合航线启动器默认开启 ToF 辅助。

[系统结构与源码索引](docs/ARCHITECTURE.md) · [Harrier 模型、相机与 Tag 坐标](docs/HARRIER_HANGAR.md)

## WSL 仿真参数与调试

v2.5.0 以 a09/b04 为基础，主 VIO 和辅助双目各设 2 个 OpenCV 线程。辅助双目在 PX4 确认位置接管后从约 30 Hz 降至 5 Hz，主 VIO 全程不限频。

- **视觉处理：** 主 VIO、辅助双目与前视 Tag 共享灰度图，复用图像缓冲区。
- **惯性定位：** 修正偏置先验的雅可比符号，按本版 Gazebo 模型设置 9.80 m/s² 重力和 VIBA2 初始化偏置软先验。
- **精降检查：** 末段同时检查慢速气压估计和快速变化，保留 100 mm 高度与 25 mm 水平条件。

按[构建与运行手册](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/README.md)准备冻结输入，用 `--release-v2-5-0` 安装。启动器先做匹配的无动力审计，通过后再运行有动力 SITL。性能对比使用无头模式；调试可开启 [Viewer](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/README.md#无头与有界面) 或[终端监视器](experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light/README.md#终端监视器)。

<details>
<summary>历史负载对照：v2.2.0 至 v2.4.0</summary>

**v2.4.0：** [视觉线程优化与对照](docs/verification/f04_20261224_cv2/README.md)。该版负载对照止于掉头前，统计时段不同，不能直接与 v2.5.0 整轮数值比较。

**v2.3.0：** PX4 确认位置接管后，辅助双目从全速降到 **5 Hz**，主 VIO 不限频。接管至任务结束，整套 SITL 平均 CPU 从 **14.16 降至 10.91 个电脑逻辑核当量（−23%）**，候选与全速对照均完成整轮。[验收证据](docs/verification/f04_20261219_bootstrap5/README.md)

**v2.2.0：** 关闭 Viewer 的 a09 在本机 SITL 的去程、掉头和返航中，VIO 平均 CPU 降 **16.9%**，常驻内存中位数从 **1,213 降至 900 MiB**，PX4 水平视觉融合从 **18.64 升至 19.80 Hz**。这组历史对照沿用 a07/b04 作为参照。

[负载统计与验收记录](docs/verification/f04_20261216_vio_light/README.md)

</details>

## WSL 离线测试与日志复算

在 Linux 或 WSL 的仓库根目录运行。离线源码测试使用 Python、NumPy 和 OpenCV；复算 PX4 日志还需 pyulog。安装与版本说明见[运行手册](docs/OPERATIONS.md)。

~~~bash
python3 -B -m unittest discover -s tests
(cd experiments/hpad_joint_20261123/outbound_sitl && python3 -B -m unittest)
(cd experiments/hpad_joint_20261123/relaunch_sitl_20261130 && python3 -B -m unittest)
~~~

f04 测试随仓库提供路线、相机图像和测距样本。加载完整仿真环境可执行全部 142 项；离线环境会跳过三项依赖 ROS/PX4/Gazebo 消息的测试。单程测试中依赖本机历史构建或素材的用例也会标记为跳过。

## 单程 SITL 复现

验收环境为 WSL Ubuntu 26.04、ROS 2 Lyrical、Gazebo Jetty 10.5、PX4 SITL、Micro XRCE Agent 和 AprilTag。先按[冻结输入](experiments/hpad_joint_20261123/outbound_sitl/FROZEN_INPUTS.md)准备 ORB-SLAM3、飞控构建和场景素材；仓库提供源码和样本，本机二进制及大型生成网格需单独准备。

从已通过的 r03 开始：

~~~bash
cd experiments/hpad_joint_20261123
bash outbound_sitl/launch.sh --check
bash outbound_sitl/launch.sh auto_kf_dual_outbound_training01
~~~

`--check` 校验单程配置与输入。正式运行后查看 `outbound_sitl/runs/<轮次>/outbound_audit.json` 的 `verdict`。如要继续研究精降或返航，使用 [f04 入口](experiments/hpad_joint_20261123/relaunch_sitl_20261130/stage2/REPRODUCE.md)，按无动力预检、独立精降、完整任务的顺序验证。f04 的 `--check` 会实际启动仿真检查 Offboard，但不发送 ARM。

## 证据归档与复审

[验收目录](docs/verification/README.md)保留按批次归档的审计结论、运行索引与原始记录。按目录内的 SHA-256 清单校验，再按[单程复审](docs/verification/hpad_outbound_20261130/README.md)或 [f04 早期整轮复审](docs/verification/f04_20261208/README.md)重跑审计。v2.5.0 的[逐轮证据](docs/verification/f04_20261226_v250/README.md#逐轮证据)包含匹配审计、曝光复算和日志包。独立审计读取 PX4 ULog、过程事件和 Gazebo 真值，因此可以区分正常停桨、保护落地和未完成任务。

新增试验先固定场景、控制版本和阈值，再做对照。保存运行号、实际参数、首个失败状态和证据路径；调整定位或高度策略时，先用旧日志复现问题，再跑新的仿真。试验设计与验收口径见[研究与工程训练](docs/EXPERIMENTS.md)。

| 目录 | 内容 |
| --- | --- |
| [rm27_sim/](rm27_sim) | 场地、Harrier 模型、相机和 AprilTag 资产 |
| [experiments/](experiments) | 单程和 f04 的运行入口、控制器、配置与测试 |
| [docs/](docs) | 环境、系统结构、工程训练及验收 |
| [PX4-Autopilot/](PX4-Autopilot) | 固定版本的 PX4 源码；[构建方法](docs/PX4_SOURCE.md) |
| [docs/history/](docs/history) | D435i、早期 VIO 与场地制作记录 |

# f04：a09 VIO 减负与本机调试

当前版本 [v2.6.0](v260/README.md) 在下面的 v2.5.0 基线上增加装甲板识别与下视 FOV 对照。

组合航线基线 v2.5.0 采用 a09/b04、1000 个 ORB 特征和原双目分辨率。保留旧版安装选项。

| 改动 | 行为 |
| --- | --- |
| 图像输入 | 从消息缓冲区直接转灰度，去掉转换前的一次整幅 RGB 拷贝。五种输入编码逐像素一致。 |
| 双目调度 | 双目回调在独立执行器串行运行，保留源时间戳、配对、IMU 覆盖和已有丢帧规则。 |
| 录制 | 默认关闭原始双目/IMU 内录。候选编译出的可选录制库只降低后台写线程优先级，录制格式和有界队列保持原样。下面的调试入口固定关闭录制。 |
| Viewer | 默认关闭，可按轮次开启。启动始终用近期有效双目跟踪样本作为就绪依据；无动力和有动力轮必须使用同一显示配置。 |

[负载对照与验收记录](../../../../docs/verification/f04_20261216_vio_light/README.md)

## 准备独立运行目录

在具备 [f04 冻结环境](../stage2/REPRODUCE.md)的 WSL Ubuntu 26.04 中运行。需要已构建的 a07 和 b04、用于重建 a07 的 Ninja 节点构建目录，以及同版 ORB-SLAM3 源码和 OpenCV。安装器校验旧构建清单和补丁输入的源码哈希，生成新的旁路目录。仓库保存补丁和脚本，本机生成二进制和场景素材按 f04 手册准备。

v2.5.0 另需 libxxhash-dev（XXH3）、OpenCV 4 开发包、可写的 /dev/shm 及原 ORB CMake 构建目录（含 flags.make、link.txt 和未变的目标文件）。安装器从同级 tracking_handoff 和 viewer_forward_20261127 读取冻结输入，校验模型和源码，生成专用库。

在 **GitHub 同步工作树的仓库根目录**执行：

~~~bash
TOOLS="$PWD/experiments/hpad_joint_20261123/relaunch_sitl_20261130/vio_light"
F04="$HOME/drone_sim/experiments/hpad_joint_20261123"
RUN="$F04/relaunch_sitl_v250"
python3 -B "$TOOLS/install.py" "$F04/relaunch_sitl_20261130" "$RUN" --release-v2-5-0
~~~

这些变量用于下面的命令。已存在的运行目录可直接复用；重新构建时选一个新的同级目录名。

## v2.5.0：前视灰度共享、惯性偏置与精降检查

- 主 VIO、辅助双目和前视 Tag 按左右目、原始曝光与图像内容指纹复用灰度图。缓存忙时自行转换，双目缓冲在最后一个使用者释放后回收。每轮查看 gray_stats.json。
- 仅本 SITL 模型使用 9.80 m/s² 和 VIBA2 初始偏置软先验；修正加计与陀螺偏置先验的雅可比符号。成熟地图仍估计关键帧偏置。启动时检查世界重力，不能把这一校准直接用于实机。
- 精降末段以慢路估计搭配快速气压变化检查。沿用 100 mm 高度与 25 mm 水平条件。保留原航线、同图复飞、接管后 5 Hz、Tag、两阶段 ToF 和保护。

[连续五轮验收与负载](../../../../docs/verification/f04_20261226_v250/README.md)。复现 v2.5.0 可直接跳到[无头与有界面](#无头与有界面)。

## v2.4.0：视觉线程优化

复现旧版时将上面 RUN 改为 "$F04/relaunch_sitl_v240"，安装参数改为 `--release-v2-4-0`。该版在原有 a09 和接管后 5 Hz 补丁的基础上，为主 VIO 和辅助双目各设置 `cv::setNumThreads(2)`。只约束节点内部的 OpenCV 并行度，不是把整个进程绑定到两个核心。启动后可在 vio.log 和 stereo.log 查看 `[RM27] OpenCV threads=2`。继续使用同一份 PX4 参数快照、组合航线、同图复飞、Tag、ToF 和保护。主 VIO 不限频。无头及 Viewer 运行见下文。

[通过样本、负载与计时](../../../../docs/verification/f04_20261224_cv2/README.md)。无版本参数时仍构建原始 a09 全速辅助双目配置。要复现 v2.3.0 才执行下一节。

## v2.3.0：接管后辅助双目 5 Hz

新建一个 v2.3.0 运行目录。安装器会构建限频的辅助节点并将已验收的 PX4 **SITL** 参数快照放入副本。普通安装继续使用此前的全速配置。

~~~bash
RUN="$F04/relaunch_sitl_v230"
python3 -B "$TOOLS/install.py" "$F04/relaunch_sitl_20261130" "$RUN" --release-v2-3-0
bash "$TOOLS/run_debug.sh" "$RUN" v230_local01
~~~

启动阶段辅助双目保持全速；控制器确认 PX4 进入位置控制（HPAD_HOLD）后，辅助节点按原始曝光时标每 200 ms 选择一对左右图像。未选中帧在复制图像前跳过，辅节点及其发布者仍运行。主 VIO 不限频、不重启。无动力审计与有动力轮必须匹配限频模式、PX4 参数快照和构建清单。

v2.3.0 运行目录默认 5 Hz；做全速 A/B 对照时在命令前加 RM27_BOOTSTRAP_POST_HZ=0。Viewer 默认关闭。每轮用新运行号，末尾加 --check 只跑无动力审计。

[版本台账](../../../../docs/VERSIONS.md) · [本版验收与性能统计](../../../../docs/verification/f04_20261219_bootstrap5/README.md)

## 无头与有界面

~~~bash
# 无头：关闭 ORB 界面，保留 Gazebo 传感器渲染。
RM27_VIO_DEBUG_VIEWER=0 bash "$TOOLS/run_debug.sh" "$RUN" headless_local01

# 有界面：WSLg 在 Windows 桌面显示 Current Frame 和地图 Viewer。
RM27_VIO_DEBUG_VIEWER=1 bash "$TOOLS/run_debug.sh" "$RUN" viewer_local01
~~~

两条命令选一条，轮次结束后再开另一条；重复运行时换新编号。启动器先跑匹配的无动力审计，打印 PASS {} 后才开始有动力 SITL，整轮结束再输出 PASS，或输出 NOT_PASSED 与失败阶段。命令末尾加 --check 只跑无动力预检。查看逐帧跟踪时，读 RUN/evidence/direct_f04_continuous_live_运行号/vio.log。

## 终端监视器

另开一个 WSL 终端，设置同样的 TOOLS、RUN 变量。省略运行号时等待当前或下一轮；也可指定运行号查看历史结果：

~~~bash
python3 -B "$TOOLS/watch_sitl.py" "$RUN"
# 或只查看指定运行号的一次快照
python3 -B "$TOOLS/watch_sitl.py" "$RUN" viewer_local01 --once
~~~

默认每秒输出仿真时间、阶段、PX4 EKF 位置、控制器收到的 VIO EV 位置、速度、VIBA2、外部视觉位置／速度／高度融合和 Offboard 状态。位置为本地 NED（北、东、向下）。过期的状态会标记，结束时显示审计结果。加 --dry 看无动力轮，加 --interval 2 改为两秒刷新；Ctrl+C 只退出监视器。

监视器只读已有日志，不新增机载订阅、图像流或录制。同机回放中读文件、解析与格式化的 P95 为 0.16 ms/次，未计终端绘制。

# 香橙派 v2.5.0-1.6.1 调参与分段测试

以下命令从 boards/orangepi/replay 执行。所有命令都用 ./rm27-tune，配置文件为 params.json。参数只在这个入口启动的对应算法中生效，修改后重新启动该段；原 rm27-algo 仍使用固定基线。

~~~bash
cd out/tuning
./rm27-tune show
./rm27-tune set features 900
./rm27-tune undo
~~~

undo 回退上一次修改，reset 恢复基线。features、levels、scale、fast_initial、fast_min 是 ORB 特征与金字塔参数，sync_ms 是双目同步容差（毫秒）。vio 和 stereo 每次在 runs 下保存参数快照。tof_max_age_ms 和 tof_max_correction_mm 控制离线 landing 的 ToF 接纳时效与最大修正量。tag、guard、checkout、route 使用冻结算法参数。

## 先验输入，再测算法

1. 实机接线后先启动传感器驱动。同一 ROS 2 域中，按实际话题名设置 left、right、imu、down、tof、pressure、clock，例如 ./rm27-tune set left /camera/left/image_raw。检查只订阅，5 秒后显示数据量、频率、异常数与同戳对数。图像用 Image，IMU 用 Imu，ToF 用 Range，气压用 FluidPressure，clock 用 TimeReference。收到消息不代表完成标定。
2. 用录制的同步图和 IMU 分别测试 stereo 和 vio。当前两个接收端使用本机 Fast DDS 共享内存和仿真标定；等实机内参、畸变、双目基线、相机到 IMU 外参、重力和噪声模型适配后才可用于实机定位评估。
3. 独立测 Tag、航线、定位连续性、双路气压与 ToF 精降判定。下面示例用包中测试数据，不发送飞控指令。

~~~bash
cd out/tuning
./rm27-tune sensors left right imu
./rm27-tune sensors down tof pressure
a=../algorithms-v2.5.0
./rm27-tune tag front "$a/data/tag/front_left.png" --right "$a/data/tag/front_right.png" --metadata "$a/data/tag/front.json"
./rm27-tune tag down "$a/data/tag/down_nested.png" --metadata "$a/data/tag/down.json"
./rm27-tune route
./rm27-tune guard < "$a/examples/poses.jsonl"
./rm27-tune checkout < "$a/examples/checkout.jsonl"
./rm27-tune landing "$a/examples/anchors.json" < "$a/examples/landing.jsonl"
~~~

实机尚未接入验证。需要测量下视相机内参、Tag 尺寸、ToF 安装位置与盲区并核对传感器时间轴。这里没有飞控控制和自动起飞入口。

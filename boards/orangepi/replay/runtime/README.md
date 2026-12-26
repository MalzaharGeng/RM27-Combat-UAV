# RM27 v2.5.0-1.6.1 香橙派算法包

上游提交 a5f590508107efa89e2456857986f9280a5dab7c。目标平台为当前 Orange Pi ARM64、Ubuntu 22.04、Python 3.10、OpenCV 4.5.4 和 ROS 2 Humble 环境。已包含板端 ORB、词典、灰度缓存、AprilTag、Python 扩展、消息类型和航线几何校验输入。依赖本机的系统动态库、NumPy；视觉节点需已安装 ROS 2 Humble。

只提供算法计算、观测和离线判定，不启动 Gazebo、PX4、飞行控制器或跨机桥接。仿真标定与 9.80 m/s² 重力、VIBA2 先验沿用 v2.5.0，不能作为真实传感器标定。

## 基本用法

以下命令从 boards/orangepi/replay 执行：

~~~bash
cd out/algorithms-v2.5.0
./rm27-algo check
./rm27-algo deps
./rm27-algo route > /tmp/rm27-route.json
./rm27-algo tag front data/tag/front_left.png --right data/tag/front_right.png --metadata data/tag/front.json
./rm27-algo tag down data/tag/down_nested.png --metadata data/tag/down.json
./rm27-algo landing examples/anchors.json < examples/landing.jsonl
./rm27-algo guard < examples/poses.jsonl
./rm27-algo checkout < examples/checkout.jsonl
~~~

- check：验证 SHA-256 清单、航线原始指纹、算法单元测试、图像和离线判定场景。deps：检查 ROS、消息类型和 C++ 依赖。
- route：输出 field_ENU 去程和返航几何，单位 m。每段给出起终点、速度和偏差上限。读取本地映射的原始勘测文件并校验；不需要原 WSL 路径。三个 *clearance.py / *survey.py 脚本只作为勘测指纹原件保留，不用于板端重新建模。
- tag：单帧判定使用原始时间戳、测量姿态先验和匹配内参。前视要求同曝光双目 960×720，下视为 1280×800；元数据字段见 data/tag 中的 JSON。
- guard：每行一个定位样本，stamp 是源时间（微秒），mono_s 是单调时间（秒），epoch 是参考系计数，position 和 velocity 分别为 m 和 m/s。首个参考样本 active=false，后续 active=true；输出 PASS、HOLD 或 LOCKED。
- checkout：静止窗口一致性检查。samples 为已筛选的同曝光 Tag / 气压 / 本地位置配对，pressures 为 [微秒, Pa] 序列，sim_s 为当前源时间（秒）。只输出窗口统计和一致性，不授权降落。
- landing：每行一个按时间排序的样本，输出 Tag 新鲜度、融合高度与 ToF 修正。示例为合成离线数据。

## 本机 ROS 2 观测

在不同工作目录分别运行 rm27-algo vio、rm27-algo stereo、rm27-algo observe 输出目录。仅作为接收端，不包含相机驱动或数据发送端。vio 需要左右图像、IMU 和 TimeReference；stereo 订阅 tag 双目，接管后 5 Hz；observe 为 Tag 观测，订阅标准图像、CameraInfo、TimeReference 以及姿态和状态消息。话题见 config/sitl/board-input-contract.json。只使用本机共享内存，发送端也需匹配域 ID、传输方式和 QoS。需要共享前视灰度时用 ./rm27-algo with-gray 命令 [参数...] 包裹同一轮的父进程；单独启动时独立转换。

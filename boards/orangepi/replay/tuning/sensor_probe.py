"""Read-only five second input probe. No command publishers."""
import math,time,json
from collections import deque
def probe(d,names):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image,Imu,Range,FluidPressure,TimeReference
    types=dict(left=Image,right=Image,down=Image,imu=Imu,tof=Range,pressure=FluidPressure,clock=TimeReference)
    names=names or ['left','right','imu']
    if len(names)!=len(set(names)) or set(names)-types.keys():raise ValueError('话题选项: '+', '.join(types))
    rclpy.init(args=[])
    node=rclpy.create_node('rm27_sensor_check',enable_rosout=False,start_parameter_services=False)
    stamps={k:deque(maxlen=8000) for k in names}
    result={k:dict(topic=d[k],received=0,invalid=0,non_increasing=0) for k in names}
    def callback(k):
        def collect(m):
            row=result[k]
            row['received']+=1
            t=m.header.stamp.sec*10**9+m.header.stamp.nanosec
            if stamps[k] and t<=stamps[k][-1]:row['non_increasing']+=1
            stamps[k].append(t)
            valid=t>0 and m.header.stamp.nanosec<10**9
            if isinstance(m,Image):
                row['format']=[m.width,m.height,m.encoding]
                valid=valid and m.width>0 and m.height>0 and m.step>=m.width and len(m.data)==m.step*m.height
            elif isinstance(m,Imu):
                valid=valid and all(math.isfinite(v) for a in (m.angular_velocity,m.linear_acceleration) for v in (a.x,a.y,a.z))
            elif isinstance(m,Range):
                valid=valid and math.isfinite(m.range) and 0<=m.min_range<m.range<m.max_range
            elif isinstance(m,FluidPressure):
                valid=valid and math.isfinite(m.fluid_pressure) and m.fluid_pressure>0
            else:valid=valid and m.time_ref.sec>0
            if not valid:row['invalid']+=1
        return collect
    try:
        for k in names:node.create_subscription(types[k],d[k],callback(k),qos_profile_sensor_data)
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.1)
    finally:
        node.destroy_node()
        rclpy.shutdown()
    for k,row in result.items():
        ts=stamps[k]
        row['source_hz']=round((len(ts)-1)*1e9/(ts[-1]-ts[0]),2) if ts and ts[-1]>ts[0] else None
        row['status']='无数据' if not ts else ('检查输入' if len(ts)<2 or row['invalid'] or row['non_increasing'] else '已收到')
    report={'inputs':result}
    if 'left' in names and 'right' in names:
        report['exact_stereo_pairs']=len(set(stamps['left']) & set(stamps['right']))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(any(row['status']!='已收到' for row in result.values()))

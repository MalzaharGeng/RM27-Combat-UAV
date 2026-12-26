#include <rclcpp/rclcpp.hpp>
#include <sensor_msgs/msg/image.hpp>
#include <sensor_msgs/msg/imu.hpp>
#include <sensor_msgs/msg/time_reference.hpp>
#include <geometry_msgs/msg/pose_stamped.hpp>
#include <px4_msgs/msg/vehicle_attitude.hpp>
#include <array>
#include <map>
#include <set>
#include <vector>
#include <fstream>
#include <sstream>
#include <iostream>
#include <atomic>
#include <thread>
#include <mutex>
#include <condition_variable>
#include <algorithm>
#include <iomanip>
#include <sched.h>
#include <unistd.h>
using namespace std;
using Image=sensor_msgs::msg::Image;
using Imu=sensor_msgs::msg::Imu;
using Pose=geometry_msgs::msg::PoseStamped;
using Ref=sensor_msgs::msg::TimeReference;
using Att=px4_msgs::msg::VehicleAttitude;
using N=int64_t;
using Clock=chrono::steady_clock;
using NS=chrono::nanoseconds;
N now(){return chrono::duration_cast<NS>(Clock::now().time_since_epoch()).count();}
N wall(){return chrono::duration_cast<NS>(chrono::system_clock::now().time_since_epoch()).count();}
void until(N t){this_thread::sleep_until(Clock::time_point(NS(t)));}
void pin(int core){cpu_set_t s;CPU_ZERO(&s);CPU_SET(core,&s);if(sched_setaffinity(0,sizeof s,&s))throw runtime_error("affinity");}
void stamp(builtin_interfaces::msg::Time &s,N t){s.sec=t/1000000000;s.nanosec=t%1000000000;}
struct Pair{Image a,b;};
struct Slot{Pair pair;bool ready=false;};
struct Trace{N ts,due,start,wall_start,end,wall_end;};
void write_costs(string name,vector<Trace>& data){
 ofstream f(name+".csv");
 f<<"source_ns,due_ns,start_ns,start_wall_us,end_ns,end_wall_us,late_ms,publish_ms\n";
 for(auto &x:data)f<<x.ts<<','<<x.due<<','<<x.start<<','<<x.wall_start/1000<<','<<x.end<<','<<x.wall_end/1000<<','<<(x.end-x.due)/1e6<<','<<(x.end-x.start)/1e6<<'\n';
}
int main(int argc,char**argv){
 if(argc!=4)return 2;
 string root=argv[1];double rate=stod(argv[2]);bool rgb=string(argv[3])=="rgb";
 if(!std::isfinite(rate)||rate<=0||rate>1)return 2;
 if(!getenv("RM27_REPLAY_ISOLATED")||string(getenv("RM27_REPLAY_ISOLATED"))!="1")return 2;
 vector<N> frames;map<N,Imu> imus;map<N,pair<Att,N>> attitudes;
 set<N> steps;string line;
 ifstream st(root+"/viba2yaw01/stereo.csv");getline(st,line);
 while(getline(st,line)){
  replace(line.begin(),line.end(),',',' ');istringstream ss(line);int i;double t;string l,r;
  if(!(ss>>i>>t>>l>>r)||i!=int(frames.size())||l!="left/"+to_string(i)+".png"||r!="right/"+to_string(i)+".png")return 3;
  N x=llround(t*1e9);if(!frames.empty()&&x<=frames.back())return 3;
  frames.push_back(x);steps.insert(x);
 }
 ifstream im(root+"/viba2yaw01/imu.csv");getline(im,line);
 while(getline(im,line)){
  replace(line.begin(),line.end(),',',' ');istringstream ss(line);int i;double t;Imu v;
  auto &a=v.linear_acceleration;auto &w=v.angular_velocity;
  if(!(ss>>i>>t>>a.x>>a.y>>a.z>>w.x>>w.y>>w.z))return 3;
  N x=llround(t*1e9);stamp(v.header.stamp,x);
  if(imus.count(x)&&!(imus.at(x)==v))return 3;
  imus[x]=v;steps.insert(x);
 }
 ifstream at("att.csv");
 while(getline(at,line)){
  replace(line.begin(),line.end(),',',' ');istringstream ss(line);N t,delta;int epoch;Att v;
  if(!(ss>>t>>v.q[0]>>v.q[1]>>v.q[2]>>v.q[3]>>epoch>>delta))return 3;
  v.quat_reset_counter=epoch;attitudes[t]={v,delta};
 }
 if(frames.size()!=869||imus.size()!=7166||attitudes.size()!=286)return 4;
 cout<<"validated input "<<frames.size()<<" "<<imus.size()<<" "<<rate<<"x rgb="<<rgb<<endl;
 rclcpp::init(0,nullptr);
 auto node=make_shared<rclcpp::Node>("rm27_local_play");
 auto l=node->create_publisher<Image>("/rm27/input/stereo/left/image",2);
 auto r=node->create_publisher<Image>("/rm27/input/stereo/right/image",2);
 auto m=node->create_publisher<Imu>("/rm27/input/imu",rclcpp::SensorDataQoS().keep_last(1000));
 auto clk=node->create_publisher<Ref>("/rm27/input/time_reference",512);
 auto frameClock=node->create_publisher<Ref>("/rm27/input/tag/time_reference",128);
 string topic="/fmu/out/vehicle_attitude";
 if(Att::MESSAGE_VERSION)topic+="_v"+to_string(Att::MESSAGE_VERSION);
 auto ap=node->create_publisher<Att>(topic,rclcpp::SensorDataQoS());
 ofstream poses("poses.csv"),aux("aux.csv");
 for(auto f:{&poses,&aux})*f<<"source_ns,rx_mono_ns,x,y,z,qx,qy,qz,qw,frame\n"<<setprecision(12);
 atomic<int> n{0},nb{0};
 auto record=[](ofstream& f,const Pose& p){
   auto& h=p.header.stamp;auto&a=p.pose.position;auto&q=p.pose.orientation;
   f<<N(h.sec)*1000000000+h.nanosec<<','<<now()<<','<<a.x<<','<<a.y<<','<<a.z<<','<<q.x<<','<<q.y<<','<<q.z<<','<<q.w<<','<<p.header.frame_id<<'\n';
 };
 auto vs=node->create_subscription<Pose>("/rm27/vio/pose",rclcpp::SensorDataQoS().keep_last(100),[&](Pose::ConstSharedPtr p){record(poses,*p);n++;});
 auto bs=node->create_subscription<Pose>("/rm27/bootstrap/stereo_pose",rclcpp::SensorDataQoS().keep_last(100),[&](Pose::ConstSharedPtr p){record(aux,*p);nb++;});
 for(int k=0;;k++){
  if(!rclcpp::ok()||k>=150)return 5;
  if(l->get_subscription_count()==3&&r->get_subscription_count()==3&&m->get_subscription_count()==1&&clk->get_subscription_count()==1&&frameClock->get_subscription_count()==1&&ap->get_subscription_count()==1&&vs->get_publisher_count()&&bs->get_publisher_count())break;
  if(k%20==0)cout<<"waiting "<<l->get_subscription_count()<<' '<<r->get_subscription_count()<<' '<<m->get_subscription_count()<<' '<<clk->get_subscription_count()<<' '<<ap->get_subscription_count()<<endl;
  this_thread::sleep_for(chrono::milliseconds(100));
 }
 constexpr int depth=16, size=960*720;
 array<Slot,depth> ring;
 mutex mu;condition_variable changed;
 atomic<bool> aborting{false};atomic<int> filled{0};
 auto fail=[&](const string &why){cerr<<why<<endl;aborting=true;changed.notify_all();};
 auto safe=[&](auto task){return thread([&,task]{try{task();}catch(const exception&e){fail(e.what());}});};
 auto reader=safe([&]{
  pin(3);
  ifstream in(root+"/viba2yaw01-mono8/images.raw",ios::binary);
  vector<uint8_t> scratch(size);
  for(size_t i=0;i<frames.size();++i){
   auto&s=ring[i%depth];unique_lock<mutex> lock(mu);
   changed.wait(lock,[&]{return aborting||!s.ready;});if(aborting)return;
   lock.unlock();
   for(Image* p:{&s.pair.a,&s.pair.b}){
    p->height=720;p->width=960;p->step=rgb?2880:960;p->encoding=rgb?"rgb8":"mono8";
    stamp(p->header.stamp,frames[i]);p->data.resize(p->step*720);
    auto dst=rgb?scratch.data():p->data.data();
    if(!in.read(reinterpret_cast<char*>(dst),size)){fail("short input");return;}
    if(rgb)for(int j=0;j<size;j++)p->data[j*3]=p->data[j*3+1]=p->data[j*3+2]=scratch[j];
   }
   lock.lock();s.ready=true;filled++;lock.unlock();changed.notify_all();
  }
 });
 while(!aborting&&filled<depth)this_thread::sleep_for(chrono::milliseconds(10));
 N origin=now()+400000000,epoch=wall()+(origin-now()),zero=*steps.begin();
 auto due=[&](N t)->N{return origin+llround((t-zero)/rate);};
 auto epochAt=[&](N t)->N{return epoch+llround((t-zero)/rate);};
 vector<Trace> costs,imuCosts;costs.reserve(900);imuCosts.reserve(7500);
 atomic<bool> done{false};
 auto observer=safe([&]{
  pin(0);
  rclcpp::executors::SingleThreadedExecutor ex;ex.add_node(node);
  while(!aborting&&!done&&rclcpp::ok())ex.spin_once(chrono::milliseconds(10));
 });
 auto sensors=safe([&]{
  pin(1);
  until(origin-12000000);
  auto c=steps.begin();Ref ref;ref.source="rm27_offline_recording";
  for(N t:steps){
   if(aborting||!rclcpp::ok())return;
   while(c!=steps.end()&&due(*c)<=due(t)+12000000){
    stamp(ref.header.stamp,*c);stamp(ref.time_ref,epochAt(*c));clk->publish(ref);
    if(binary_search(frames.begin(),frames.end(),*c))frameClock->publish(ref);
    ++c;
   }
   until(due(t));
   auto im=imus.find(t);
   if(im!=imus.end()){
    N start=now(),ws=wall();m->publish(im->second);N end=now();
    imuCosts.push_back({t,due(t),start,ws,end,wall()});
    if(end-due(t)>200000000){fail("IMU backlog >200ms");return;}
   }
  }
 });
 auto images=safe([&]{
  pin(0);
  for(size_t i=0;i<frames.size();++i){
   if(aborting||!rclcpp::ok())return;
   N t=frames[i];until(due(t));
   auto&s=ring[i%depth];unique_lock<mutex> lock(mu);
   if(!changed.wait_until(lock,Clock::time_point(NS(due(t)+180000000)),[&]{return aborting||s.ready;})){fail("ring starved");return;}
   if(aborting)return;
   lock.unlock();
   auto q=attitudes.find(t);
   if(q!=attitudes.end()){
    Att a=q->second.first;a.timestamp_sample=epochAt(t)/1000+q->second.second;a.timestamp=a.timestamp_sample;ap->publish(a);
   }
   N start=now(),ws=wall();l->publish(s.pair.a);r->publish(s.pair.b);N end=now();
   costs.push_back({t,due(t),start,ws,end,wall()});
   lock.lock();s.ready=false;lock.unlock();changed.notify_all();
   if(end-due(t)>200000000){fail("image backlog >200ms");return;}
  }
 });
 images.join();sensors.join();
 if(!rclcpp::ok()){aborting=true;changed.notify_all();}
 reader.join();
 bool stale=false;
 if(!aborting){
  this_thread::sleep_for(chrono::seconds(1));
  int last=n;auto& pair=ring[(frames.size()-1)%depth].pair;
  l->publish(pair.a);r->publish(pair.b);
  this_thread::sleep_for(chrono::milliseconds(600));stale=n!=last;
 }
 done=true;observer.join();
 write_costs("pub",costs);write_costs("imu",imuCosts);
 cout<<"sent="<<costs.size()<<" imu="<<imuCosts.size()<<" poses="<<n<<" aux="<<nb<<" stale="<<(aborting?-1:int(stale))<<endl;
 rclcpp::shutdown();
 return aborting||stale||n<2||nb<2||costs.size()!=frames.size()||imuCosts.size()!=imus.size();
}

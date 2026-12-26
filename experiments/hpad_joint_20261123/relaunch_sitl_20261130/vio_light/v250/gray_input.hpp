#pragma once
#include <cstdint>
#include <memory>
#include <mutex>
#include <vector>
#include <opencv2/imgproc.hpp>
#include <sensor_msgs/msg/image.hpp>
extern "C" int gray_frame(int,int,uint64_t,const unsigned char*,size_t,unsigned char*,size_t) noexcept;
extern "C" void gray_pool(int,int);
namespace rm27_gray {
using Image=sensor_msgs::msg::Image;
class Buffers {
    struct State {
        std::mutex lock;
        std::vector<std::unique_ptr<Image>> idle;
        State(){idle.reserve(12);}
    };
    std::shared_ptr<State> state=std::make_shared<State>();
public:
    std::shared_ptr<Image> take(int role){
        std::unique_ptr<Image> item;
        {
            std::lock_guard<std::mutex> guard(state->lock);
            if(!state->idle.empty()){
                item=std::move(state->idle.back());
                state->idle.pop_back();
            }
        }
        gray_pool(role,item!=nullptr);
        if(!item)item=std::make_unique<Image>();
        // Return storage only after the final queued or in-flight owner releases it.
        return std::shared_ptr<Image>(item.release(),[s=state](Image* p){
            std::unique_ptr<Image> recycle(p);
            std::lock_guard<std::mutex> guard(s->lock);
            if(s->idle.size()<12)s->idle.push_back(std::move(recycle));
        });
    }
};
inline std::shared_ptr<Image> take(int role){
    static Buffers pool;
    return pool.take(role);
}
inline void prepare(Image& msg,int role,bool left,const std::string& raw){
    if(msg.width!=960 || msg.height!=720 || msg.step!=2880 ||
       (msg.encoding!="rgb8" && msg.encoding!="bgr8")){
        msg.data.assign(raw.begin(),raw.end());
        return;
    }
    auto& t=msg.header.stamp;
    uint64_t stamp=t.sec<0 || t.nanosec>=1000000000u ? 0 : uint64_t(t.sec)*1000000000+t.nanosec;
    msg.data.resize(size_t(msg.width)*msg.height);
    if(gray_frame(role,left?0:1,stamp,reinterpret_cast<const unsigned char*>(raw.data()),
                  raw.size(),msg.data.data(),msg.data.size())<0){
        msg.data.assign(raw.begin(),raw.end());
        return;
    }
    msg.step=msg.width;
    msg.encoding="mono8";
}
}

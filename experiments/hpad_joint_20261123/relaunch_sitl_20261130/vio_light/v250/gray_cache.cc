// Linux-only, per-run memoization of the two fixed front cameras.
// No frame can be emitted without an original message from that eye.
#include <opencv2/imgproc.hpp>
#include <xxhash.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

namespace {
constexpr int width=960, height=720, pixels=width*height;
enum Metric {Hit, Fill, Busy, NoStamp, Conflict, PoolNew, PoolReuse, Count};
struct alignas(64) Stats { uint64_t value[Count]; };
struct alignas(64) Slot {
    uint32_t busy;
    uint64_t stamp, fingerprint;
    alignas(64) unsigned char gray[pixels];
};
struct Table { Stats stats[3]; Slot slots[2][4]; };
static_assert(__atomic_always_lock_free(4,nullptr) && __atomic_always_lock_free(8,nullptr));
Table* attach() {
    auto path=std::getenv("RM27_GRAY_CACHE");
    if(!path) return nullptr;
    int fd=open(path,O_RDWR|O_CLOEXEC|O_NOFOLLOW);
    if(fd<0) return nullptr;
    struct stat st{};
    void* ptr=MAP_FAILED;
    if(fstat(fd,&st)==0 && S_ISREG(st.st_mode) && st.st_size==sizeof(Table))
        ptr=mmap(nullptr,sizeof(Table),PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    close(fd);
    return ptr==MAP_FAILED ? nullptr : static_cast<Table*>(ptr);
}
Table* cache() { static Table* t=attach(); return t; }
void count(int role,int metric){
    if(auto* t=cache()) __atomic_fetch_add(&t->stats[role].value[metric],1,__ATOMIC_RELAXED);
}
struct Release {
    Slot& s;
    ~Release(){__atomic_store_n(&s.busy,0u,__ATOMIC_RELEASE);}
};
void convert(const unsigned char* rgb,unsigned char* gray){
    cv::Mat src(height,width,CV_8UC3,const_cast<unsigned char*>(rgb));
    cv::Mat dst(height,width,CV_8UC1,gray);
    cv::cvtColor(src,dst,cv::COLOR_RGB2GRAY);
}
}
extern "C" size_t gray_bytes(){return sizeof(Table);}
extern "C" void gray_pool(int role,int reuse){ count(role,reuse?PoolReuse:PoolNew); }
extern "C" uint64_t gray_metric(int role,int k){
    if(!cache() || role<0 || role>=3 || k<0 || k>=Count) return 0;
    return __atomic_load_n(&cache()->stats[role].value[k],__ATOMIC_RELAXED);
}
// 0: main VIO, 1: bootstrap stereo, 2: front Tag. Hash covers every RGB byte.
// A busy slot never blocks a callback. Each caller owns its output, so the
// cache can wrap while a previous pair is waiting for IMU or being tracked.
extern "C" int gray_frame(int role,int eye,uint64_t stamp,const unsigned char* rgb,
                          size_t bytes,unsigned char* gray,size_t capacity) noexcept {
    if(role<0||role>2||eye<0||eye>1||!rgb||!gray||bytes!=3*pixels||capacity!=pixels) return -1;
    try {
        if(!stamp || !cache()){
            count(role,NoStamp); convert(rgb,gray); return NoStamp;
        }
        auto& slot=cache()->slots[eye][(stamp/32000000u)%4];
        const auto fingerprint=XXH3_64bits(rgb,bytes);
        if(__atomic_exchange_n(&slot.busy,1u,__ATOMIC_ACQUIRE)){
            count(role,Busy); convert(rgb,gray); return Busy;
        }
        Release release{slot};
        if(slot.stamp==stamp && slot.fingerprint==fingerprint){
            std::memcpy(gray,slot.gray,pixels);
            count(role,Hit); return Hit;
        }
        const int result=slot.stamp==stamp ? Conflict : Fill;
        slot.stamp=0;
        convert(rgb,slot.gray);
        slot.fingerprint=fingerprint;
        slot.stamp=stamp;
        std::memcpy(gray,slot.gray,pixels);
        count(role,result); return result;
    }catch(...){return -1;}
}

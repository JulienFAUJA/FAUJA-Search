// SPDX-License-Identifier: MPL-2.0
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <immintrin.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include <atomic>
#include <thread>
#include <memory>
#include <stdexcept>
using Code=void;
using Data=void;
using Bytes=const unsigned char*;
template<class T>T get(HMODULE h,const char* name){
    auto fn=GetProcAddress(h,name);
    if(!fn)throw std::runtime_error(name);
    return reinterpret_cast<T>(fn);
}
struct Count{size_t lines=0,chars=0;};
void scalar(Count& c,const char* p,size_t n){
    for(size_t i=0;i<n;++i){auto b=static_cast<unsigned char>(p[i]);c.lines+=b=='\n';c.chars+=(b&0xc0)!=0x80;}
}
__attribute__((target("avx2,popcnt"))) void vector_count(Count& c,const char* p,size_t n){
    size_t i=0;
    auto nl=_mm256_set1_epi8('\n'), mask=_mm256_set1_epi8(char(0xc0)), cont=_mm256_set1_epi8(char(0x80));
    for(;i+32<=n;i+=32){
        auto x=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(p+i));
        c.lines+=__builtin_popcount(static_cast<unsigned>(_mm256_movemask_epi8(_mm256_cmpeq_epi8(x,nl))));
        c.chars+=32-__builtin_popcount(static_cast<unsigned>(_mm256_movemask_epi8(_mm256_cmpeq_epi8(_mm256_and_si256(x,mask),cont))));
    }
    scalar(c,p+i,n-i);
}
bool avx2_available(){
    static bool ok=[](){__builtin_cpu_init();return bool(__builtin_cpu_supports("avx2")&&__builtin_cpu_supports("popcnt"));}();
    return ok;
}
void count(Count& c,const char* p,size_t n){
    if(n>=64&&avx2_available())vector_count(c,p,n);else scalar(c,p,n);
}
void quote(std::string& o,const std::string& s){
    o+='\"';
    for(unsigned char c:s){
        switch(c){
            case '\"':o+="\\\"";break;case '\\':o+="\\\\";break;
            case '\n':o+="\\n";break;case '\r':o+="\\r";break;case '\t':o+="\\t";break;
            default:if(c<32){const char* hx="0123456789abcdef";o+="\\u00";o+=hx[c>>4];o+=hx[c&15];}else o+=char(c);
        }
    }
    o+='\"';
}
struct Handle{
    HANDLE v;
    ~Handle(){if(v!=INVALID_HANDLE_VALUE)CloseHandle(v);}
};
std::string read_file(const wchar_t* path){
    Handle h{CreateFileW(path,GENERIC_READ,FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,nullptr,
                         OPEN_EXISTING,FILE_ATTRIBUTE_NORMAL|FILE_FLAG_SEQUENTIAL_SCAN,nullptr)};
    if(h.v==INVALID_HANDLE_VALUE)throw std::runtime_error("open");
    LARGE_INTEGER size;
    if(!GetFileSizeEx(h.v,&size)||size.QuadPart<0||size.QuadPart>16*1024*1024)throw std::runtime_error("size");
    std::string text(static_cast<size_t>(size.QuadPart),'\0');
    DWORD got=0;
    if(!text.empty()&&(!ReadFile(h.v,text.data(),static_cast<DWORD>(text.size()),&got,nullptr)||got!=text.size()))throw std::runtime_error("read");
    if(text.compare(0,3,"\xef\xbb\xbf")==0)text.erase(0,3);
    if(text.find('\r')!=std::string::npos){
        size_t k=0;
        for(size_t i=0;i<text.size();++i){
            char c=text[i];
            if(c=='\r'){if(i+1<text.size()&&text[i+1]=='\n')++i;c='\n';}
            text[k++]=c;
        }
        text.resize(k);
    }
    return text;
}
struct Hit{size_t line,position;std::string value;};
// Return a bounded JSON array; callers supply canonical absolute paths in their existing order.
extern "C" __declspec(dllexport) char* fauja_regex_scan(HMODULE pcre,const wchar_t* const* paths,size_t size,
  const char* pattern,int threads,int folder,int* error){
    if(!error)return nullptr;*error=0;
    if(!pcre||!paths||!pattern||size>256||threads<1||threads>6){*error=1;return nullptr;}
    try{
        auto compile=get<Code*(*)(Bytes,size_t,uint32_t,int*,size_t*,void*)>(pcre,"pcre2_compile_8");
        auto jit=get<int(*)(Code*,uint32_t)>(pcre,"pcre2_jit_compile_8");
        auto free_code=get<void(*)(Code*)>(pcre,"pcre2_code_free_8");
        auto make=get<Data*(*)(const Code*,void*)>(pcre,"pcre2_match_data_create_from_pattern_8");
        auto free_data=get<void(*)(Data*)>(pcre,"pcre2_match_data_free_8");
        auto match=get<int(*)(const Code*,Bytes,size_t,size_t,uint32_t,Data*,void*)>(pcre,"pcre2_match_8");
        auto offsets=get<size_t*(*)(Data*)>(pcre,"pcre2_get_ovector_pointer_8");
        std::string pat="(*UTF)(*LF)";pat+=pattern;
        int e=0;size_t off=0;
        std::unique_ptr<Code,decltype(free_code)> code(compile(reinterpret_cast<Bytes>(pat.data()),pat.size(),0,&e,&off,nullptr),free_code);
        if(!code){*error=e?e:2;return nullptr;}
        if(jit(code.get(),1)!=0){*error=3;return nullptr;}
        std::vector<std::vector<Hit>> results(size);
        std::atomic<size_t> next{0},hits{0},bytes{0};std::atomic<int> failure{0};
        auto work=[&](){
            try{
                std::unique_ptr<Data,decltype(free_data)> data(make(code.get(),nullptr),free_data);
                if(!data){failure=4;return;}
                while(!failure){
                    size_t i=next.fetch_add(1);if(i>=size)break;
                    std::string txt=read_file(paths[i]);
                    if(folder&&txt.find('\0')!=std::string::npos)continue;
                    size_t pos=0,cursor=0;Count c;
                    while(pos<=txt.size()&&!failure){
                        int rc=match(code.get(),reinterpret_cast<Bytes>(txt.data()),txt.size(),pos,0,data.get(),nullptr);
                        if(rc==-1)break;
                        if(rc<0){failure=rc;break;}
                        auto v=offsets(data.get());size_t a=v[0],b=v[1];
                        if(a<pos||b<=a||b>txt.size()){failure=5;break;}
                        count(c,txt.data()+cursor,a-cursor);cursor=a;
                        if(hits.fetch_add(1)>=100000||bytes.fetch_add(b-a)>=16*1024*1024){failure=6;break;}
                        results[i].push_back({c.lines+1,c.chars,txt.substr(a,b-a)});
                        pos=b;
                    }
                }
            }catch(...){failure=7;}
        };
        if(threads==1||size<2)work();
        else{
            std::vector<std::thread> pool;
            try{for(int t=0;t<threads;++t)pool.emplace_back(work);}catch(...){failure=8;}
            for(auto& t:pool)t.join();
        }
        if(failure){*error=failure;return nullptr;}
        std::string out="[";
        bool first=true;
        for(size_t i=0;i<size;++i)for(auto const& hit:results[i]){
            if(!first)out+=',';first=false;
            out+='[';out+=std::to_string(i);out+=',';out+=std::to_string(hit.line);out+=',';out+=std::to_string(hit.position);out+=',';quote(out,hit.value);out+=']';
        }
        out+=']';auto p=static_cast<char*>(std::malloc(out.size()+1));
        if(!p){*error=9;return nullptr;}
        std::memcpy(p,out.c_str(),out.size()+1);return p;
    }catch(...){*error=10;return nullptr;}
}
extern "C" __declspec(dllexport) void fauja_regex_release(void* p){std::free(p);}
extern "C" __declspec(dllexport) int fauja_regex_avx2(){return avx2_available();}

#include "regex_projection.hpp"

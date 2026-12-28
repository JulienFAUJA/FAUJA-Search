// SPDX-License-Identifier: MPL-2.0
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <filesystem>
#include <cstdint>
#include <iostream>
#include <string>
#include <vector>
#include <stdexcept>
namespace fs=std::filesystem;
struct Request {
 uint32_t abi,size,mask,threads,folder,count;
 uint64_t row_limit;
 HMODULE library;
 const wchar_t* const* paths;
 const char* pattern;
 int (*cancelled)();
};
static_assert(sizeof(Request)==64,"ABI 2 requires x64");
using scan_t=int(*)(const Request*,uint64_t*,void**);
using uint_t=uint32_t(*)();
using avail_t=int(*)();
using release_t=void(*)(void*);
struct Library {
 HMODULE h;
 explicit Library(const fs::path& path):h(LoadLibraryExW(path.c_str(),nullptr,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32)){
  if(!h) throw std::runtime_error("native library missing");
 }
 ~Library(){FreeLibrary(h);}
};
template<class T>T func(HMODULE h,const char* name){
 auto p=GetProcAddress(h,name); if(!p)throw std::runtime_error("incompatible native ABI");return reinterpret_cast<T>(p);
}
fs::path location(){
 wchar_t path[32768];DWORD n=GetModuleFileNameW(nullptr,path,32768);
 if(!n||n>=32768)throw std::runtime_error("invalid launcher path");return fs::path(path).parent_path();
}
bool inside(const fs::path& root,const fs::path& file){
 auto a=root.begin(), b=file.begin();
 for(;a!=root.end();++a,++b)if(b==file.end()||_wcsicmp(a->c_str(),b->c_str())!=0)return false;
 return b!=file.end();
}
bool ordinary(const fs::path& f){
 DWORD a=GetFileAttributesW(f.c_str());
 if(a==INVALID_FILE_ATTRIBUTES)throw std::runtime_error("cannot read file attributes");
 return !(a&FILE_ATTRIBUTE_REPARSE_POINT);
}
int wmain(int argc,wchar_t**argv){
 try {
  std::wstring lit,rootarg,filearg,field; unsigned threads=4;
  for(int i=1;i<argc;i+=2){
   if(i+1>=argc)throw std::invalid_argument("expected flag and value");
   std::wstring k=argv[i],v=argv[i+1];
   if(k==L"--literal"&&lit.empty())lit=v;
   else if(k==L"--root"&&rootarg.empty())rootarg=v;
   else if(k==L"--file"&&filearg.empty())filearg=v;
   else if(k==L"--return"&&field.empty())field=v;
   else if(k==L"--threads"&&v.size()==1&&v[0]>=L'1'&&v[0]<=L'6')threads=unsigned(v[0]-L'0');
   else throw std::invalid_argument("unknown or repeated option");
  }
  if(lit.empty()||lit.size()>512||rootarg.empty())throw std::invalid_argument("need --root and nonempty --literal (max 512 ASCII characters)");
  uint32_t mask=field==L"EXISTE"?1:field==L"NB_OCCURRENCES"?2:field==L"NB_FICHIERS"?4:field==L"NB_LIGNES_CORRESPONDANTES"?8:0;
  if(!mask)throw std::invalid_argument("unsupported scalar return; use fauja-search.exe");
  std::string pattern;
  for(wchar_t c:lit){
   if(c<32||c>126)throw std::invalid_argument("use standard search for non-ASCII or multiline literals");
   if(std::wstring(L"\\.^$*+?()[]{}|").find(c)!=std::wstring::npos)pattern+='\\';
   pattern+=static_cast<char>(c);
  }
  fs::path root=fs::canonical(rootarg);
  if(!fs::is_directory(root))throw std::invalid_argument("root must be a directory");
  fs::path path=location()/L"engine"/L"FaujaLang"/L"_regex_native_bin";
  Library pcre(path/L"libpcre2-8-0.dll"),dll(path/L"fauja_regex.dll");
  auto abi=func<uint_t>(dll.h,"fauja_regex_projection_abi");
  auto fields=func<uint_t>(dll.h,"fauja_regex_projection_fields");
  auto avx=func<avail_t>(dll.h,"fauja_regex_avx2");
  auto scan=func<scan_t>(dll.h,"fauja_regex_project_v2");
  auto release=func<release_t>(dll.h,"fauja_regex_release");
  if(abi()!=2||!(fields()&mask)||!avx())throw std::runtime_error("native AVX2 backend unavailable");
  uint64_t total=0;std::vector<std::wstring> batch;batch.reserve(256);
  auto flush=[&](){
   if(batch.empty())return;
   std::vector<const wchar_t*> paths;paths.reserve(batch.size());
   for(auto& f:batch)paths.push_back(f.c_str());
   Request req{2,sizeof(Request),mask,static_cast<uint32_t>(std::min<size_t>(threads,paths.size())),
        filearg.empty()?1u:0u,static_cast<uint32_t>(paths.size()),UINT64_MAX,pcre.h,paths.data(),pattern.c_str(),nullptr};
   uint64_t part=0;void* output=nullptr;
   int status=scan(&req,&part,&output);
   if(output){release(output);throw std::runtime_error("unexpected native result");}
   if(status||UINT64_MAX-total<part)throw std::runtime_error("native search refused; use standard search");
   total+=part;batch.clear();
  };
  if(!filearg.empty()){
   fs::path rel(filearg);
   if(rel.is_absolute()||rel.has_root_name())throw std::invalid_argument("file must be relative to root");
   for(const auto& part:rel)if(part==L"..")throw std::invalid_argument("file outside authorized root");
   if(!ordinary(root/rel))throw std::invalid_argument("reparse file refused");
   auto f=fs::canonical(root/rel);
   if(!inside(root,f)||!fs::is_regular_file(f))throw std::invalid_argument("file outside authorized root or not ordinary");
   batch.push_back(f.wstring());
  } else {
   for(fs::recursive_directory_iterator it(root),end;it!=end;++it){
    if(it.depth()>128)throw std::runtime_error("directory depth exceeds limit");
    if(!ordinary(it->path())){it.disable_recursion_pending();continue;}
    if(it->is_regular_file()){
     batch.push_back(it->path().wstring());
     if(batch.size()>=256){flush();if(mask==1&&total)break;}
    }
   }
  }
  flush();
  if(mask==1)std::cout<<(total?"true":"false");else std::cout<<total;
  std::cout<<"\n";
  return 0;
 } catch(const std::invalid_argument& e){std::cerr<<"FAUJA Search: "<<e.what()<<"\n";return 2;}
 catch(const std::exception&){std::cerr<<"FAUJA Search: native search unavailable or incomplete; retry with fauja-search.exe\n";return 4;}
}

/* SPDX-License-Identifier: MPL-2.0 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <wchar.h>
typedef int (__cdecl *py_main_t)(int, wchar_t **);
int wmain(int argc, wchar_t **argv) {
    wchar_t base[32768], dllpath[32768], pyname[32768];
    DWORD n=GetModuleFileNameW(NULL,base,32768);
    if (!n || n>=32768) return 2;
    wchar_t *slash=wcsrchr(base,L'\\');
    if (!slash) return 2;
    *slash=0;
    if (wcslen(base)>32720) return 2;
    swprintf(dllpath,32768,L"%ls\\runtime\\python314.dll",base);
    swprintf(pyname,32768,L"%ls\\runtime\\python.exe",base);
    HMODULE h=LoadLibraryExW(dllpath,NULL,LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR|LOAD_LIBRARY_SEARCH_SYSTEM32);
    if (!h) {fwprintf(stderr,L"FAUJA Search: bundled runtime unavailable (%lu)\n",GetLastError()); return 2;}
    py_main_t mainfn=(py_main_t)GetProcAddress(h,"Py_Main");
    if (!mainfn) {fwprintf(stderr,L"FAUJA Search: incompatible bundled runtime\n"); return 2;}
    wchar_t **args=(wchar_t**)calloc((size_t)argc+6,sizeof(wchar_t*));
    if (!args) return 2;
    args[0]=pyname; args[1]=L"-I";args[2]=L"-S";args[3]=L"-B";args[4]=L"-m";args[5]=L"_fauja_search";
    for (int i=1;i<argc;++i) args[i+5]=argv[i];
    int result=mainfn(argc+5,args);
    free(args);
    return result;
}

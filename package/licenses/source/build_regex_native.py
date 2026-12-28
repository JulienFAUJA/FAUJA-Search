# SPDX-License-Identifier: MPL-2.0
"""Build optional Windows x64 native regex package from local licensed PCRE2."""
import argparse, shutil, subprocess
from pathlib import Path

def build(source, output, compiler, pcre, license_file, copying):
    for p in (source, pcre, license_file, copying):
        if not p.is_file():raise FileNotFoundError(p)
    output.mkdir(parents=True,exist_ok=True)
    subprocess.run([compiler,"-std=c++17","-O3","-shared","-static","-o",
                    str(output/"fauja_regex.dll"),str(source)],check=True)
    for origin,name in ((pcre,"libpcre2-8-0.dll"),(license_file,"PCRE2-LICENCE.txt"),(copying,"PCRE2-COPYING.txt")):
        shutil.copyfile(origin,output/name)
    print(output)

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compiler",default="g++")
    p.add_argument("--pcre2-dll",required=True,type=Path)
    p.add_argument("--license",required=True,type=Path)
    p.add_argument("--copying",required=True,type=Path)
    p.add_argument("--source",type=Path,default=root/"native/regex_native.cpp")
    p.add_argument("--output",type=Path,default=root/"src/FaujaLang/_regex_native_bin")
    a=p.parse_args()
    build(a.source,a.output,a.compiler,a.pcre2_dll,a.license,a.copying)

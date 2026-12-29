# Rebuild the Windows x64 CPU adapter

Use PowerShell, MinGW-w64 GCC 15.2, CMake, Ninja and NASM. Run these commands from the repository root in a separate build checkout. Use an ASCII-only build path with this MinGW linker. Installed searches accept Unicode paths. They operate offline after obtaining these two upstream files from their publishers.

| Source | SHA-256 |
|---|---|
| [libjpeg-turbo-3.2.2.tar.gz](https://github.com/libjpeg-turbo/libjpeg-turbo/releases/download/3.2.2/libjpeg-turbo-3.2.2.tar.gz) | `6d47c2b56790451c118a7a5d6a905c7a0f0ca51ba7adeaf5321f576d95ed385a` |
| [ai_edge_litert-2.5.0-cp314-cp314-win_amd64.whl](https://pypi.org/project/ai-edge-litert/2.5.0/#files) | `5f10bf78e3f8e66bc5302e8d904e2328910c4736b07cc1e09caca884b6e31aba` |

Check each archive with `Get-FileHash` before extraction. Extract the source archive alongside a separate `jpeg-static` build directory. The wheel is a ZIP. The shipped `libLiteRt.dll` is its `ai_edge_litert/libLiteRt.dll` with SHA-256 `45af47c6118f0f722cf333972d9d37cffc237d99118befe3df68701c244f9997`. There is no need to install the wheel. The checked-in license texts accompany these components.

```powershell
$photo = (Resolve-Path '.\package\skills\fauja-search\bin\photos').Path
$jpeg = (Resolve-Path '.\libjpeg-turbo-3.2.2').Path
$build = Join-Path $PWD 'jpeg-static'
$gcc = (Get-Command gcc.exe).Source
$asm = (Get-Command nasm.exe).Source
cmake.exe -S $jpeg -B $build -G Ninja "-DCMAKE_C_COMPILER=$gcc" "-DCMAKE_ASM_NASM_COMPILER=$asm" -DCMAKE_BUILD_TYPE=Release -DBUILD=20261229 -DENABLE_SHARED=OFF -DENABLE_STATIC=ON -DWITH_TOOLS=OFF -DWITH_JAVA=OFF -DWITH_SIMD=ON -DWITH_TESTS=OFF -DREQUIRE_SIMD=ON
cmake.exe --build $build --target turbojpeg-static --parallel 3
g++.exe -std=c++17 -O3 -Wall -Wextra -Werror -fno-ident -shared -static -s '-Wl,--no-insert-timestamp,--image-base,0x333bc0000' "-I$jpeg/src" "-I$build" "$photo/src/people_cpu.cpp" "$build/libturbojpeg.a" "$photo/libLiteRt.dll" -lwindowscodecs -lole32 -luuid -o "$photo/people_cpu.dll"
& '.\package\skills\fauja-search\bin\runtime\python.exe' -I -S -B -X utf8 -m unittest discover -s tests -v
```

The pinned build stamp and preferred image base keep the linker output independent of the build date and output path. The v1.1.0b1 adapter has SHA-256 `72d36cf222830f2d4f307a40c2f4a518121db0ffe1be466ea2c7ca51ca231eff`. A rebuild from the archived C++ source with the same toolchain and static library produced identical bytes.

## ABI 1

The Python caller loads `people_cpu.dll` from the skill folder. It checks the pinned LiteRT hash and model bytes before creating a detector. `photo_abi()` returns 1. `photo_open` borrows the model bytes until `photo_close`. The handle is used by only one worker. `photo_match` accepts compressed image bytes and returns 1 for a positive, 0 for a negative, −1 for an unreadable candidate, −2 for an inference failure or −3 for an allocation failure. Arguments and ownership are defined in [people_cpu.cpp](people_cpu.cpp).

The adapter projects RGB samples onto a 256×256 or 320×320 input using bilinear interpolation. Keep the order of the inverse transform operations when changing this code. Simplifying ratios can round half-grid coordinates differently. The two models output a single probability for each anchor. A presence check can stop at the first qualifying probability without returning bounding boxes.

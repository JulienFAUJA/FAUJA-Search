// SPDX-License-Identifier: MPL-2.0
// Windows x64, CPU only. See README.md in this directory for the build.
// The host verifies the two supported models. No path, network or file I/O here.
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wincodec.h>
#include <turbojpeg.h>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <memory>
#include <new>

// Only the stable TensorFlow Lite C API exported by the pinned LiteRT library.
// Handles are opaque. The models each have one RGB input and two float outputs.
extern "C" {
struct TfLiteModel;
struct TfLiteInterpreter;
struct TfLiteInterpreterOptions;
struct TfLiteTensor;
struct TfLiteDelegate;
// Layout from the LiteRT v2.5.0 XNNPACK C header (Apache 2.0).
struct TfLiteXNNPackDelegateOptions {
    int32_t num_threads;
    uint32_t runtime_flags, flags;
    void* weights_cache;
    bool handle_variable_ops;
    const char* weight_cache_file_path;
    int weight_cache_file_descriptor;
    void* weight_cache_provider;
    bool weight_cache_lock_memory;
};
static_assert(sizeof(TfLiteXNNPackDelegateOptions) == 64);
TfLiteXNNPackDelegateOptions TfLiteXNNPackDelegateOptionsDefault();
TfLiteDelegate* TfLiteXNNPackDelegateCreate(const TfLiteXNNPackDelegateOptions*);
void TfLiteXNNPackDelegateDelete(TfLiteDelegate*);
void TfLiteInterpreterOptionsAddDelegate(TfLiteInterpreterOptions*, TfLiteDelegate*);
TfLiteModel* TfLiteModelCreate(const void*, size_t);
void TfLiteModelDelete(TfLiteModel*);
TfLiteInterpreterOptions* TfLiteInterpreterOptionsCreate();
void TfLiteInterpreterOptionsSetNumThreads(TfLiteInterpreterOptions*, int32_t);
void TfLiteInterpreterOptionsDelete(TfLiteInterpreterOptions*);
TfLiteInterpreter* TfLiteInterpreterCreate(const TfLiteModel*, const TfLiteInterpreterOptions*);
void TfLiteInterpreterDelete(TfLiteInterpreter*);
int TfLiteInterpreterAllocateTensors(TfLiteInterpreter*);
int TfLiteInterpreterInvoke(TfLiteInterpreter*);
int32_t TfLiteInterpreterGetInputTensorCount(const TfLiteInterpreter*);
int32_t TfLiteInterpreterGetOutputTensorCount(const TfLiteInterpreter*);
TfLiteTensor* TfLiteInterpreterGetInputTensor(TfLiteInterpreter*, int32_t);
const TfLiteTensor* TfLiteInterpreterGetOutputTensor(const TfLiteInterpreter*, int32_t);
int TfLiteTensorType(const TfLiteTensor*);
int32_t TfLiteTensorNumDims(const TfLiteTensor*);
int32_t TfLiteTensorDim(const TfLiteTensor*, int32_t);
size_t TfLiteTensorByteSize(const TfLiteTensor*);
void* TfLiteTensorData(const TfLiteTensor*);
}

namespace {
using Byte = unsigned char;
constexpr size_t MaxFile = 64u * 1024 * 1024;
constexpr uint64_t MaxPixels = 64000000;
constexpr float Threshold = 0.12f;
constexpr int Float32 = 1, UInt8 = 3;
enum Result { BadImage = -1, InferenceFailed = -2, ResourceError = -3 };

template<class T> struct ComPtr {
    T* p = nullptr;
    ComPtr() = default;
    ComPtr(const ComPtr&) = delete;
    ComPtr& operator=(const ComPtr&) = delete;
    ~ComPtr() { if (p) p->Release(); }
    T* operator->() const { return p; }
};
struct Apartment {
    HRESULT status = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    ~Apartment() { if (SUCCEEDED(status)) CoUninitialize(); }
};

struct Image {
    UINT w = 0, h = 0;
    int orientation = 1;
    std::unique_ptr<Byte[]> pixels;

    bool jpeg(const Byte* data, size_t length, bool fast) {
        std::unique_ptr<void, decltype(&tj3Destroy)> decoder(tj3Init(TJINIT_DECOMPRESS), tj3Destroy);
        tjhandle handle = decoder.get();
        if (!handle || tj3Set(handle, TJPARAM_STOPONWARNING, 1)
            || tj3Set(handle, TJPARAM_SCANLIMIT, 256)
            || tj3Set(handle, TJPARAM_MAXMEMORY, 256)
            || tj3Set(handle, TJPARAM_MAXPIXELS, int(MaxPixels))
            || tj3DecompressHeader(handle, data, length)
            || tj3Get(handle, TJPARAM_JPEGWIDTH) != int(w)
            || tj3Get(handle, TJPARAM_JPEGHEIGHT) != int(h)
            || tj3Get(handle, TJPARAM_PRECISION) != 8) return false;
        // Scale in the decoder. Rotated images and all smaller images stay full size.
        if (fast && orientation == 1 && uint64_t(w) * h >= 5000000 && std::min(w, h) >= 2000) {
            if (tj3SetScalingFactor(handle, {1, 4})) return false;
            w = (w + 3) / 4;
            h = (h + 3) / 4;
        }
        pixels.reset(new Byte[size_t(w) * h * 3]);
        return tj3Decompress8(handle, data, length, pixels.get(), 0, TJPF_RGB) == 0;
    }

    bool read(const Byte* data, size_t length, bool fast) {
        if (!data || length < 8 || length > MaxFile) return false;
        // Bind only Windows' built-in codecs. Do not select an arbitrary installed plug-in.
        const bool jpg = data[0] == 0xff && data[1] == 0xd8;
        const bool tiff = !memcmp(data, "II*\0", 4) || !memcmp(data, "MM\0*", 4);
        const CLSID* codec = nullptr;
        if (jpg) codec = &CLSID_WICJpegDecoder;
        else if (tiff) codec = &CLSID_WICTiffDecoder;
        else if (!memcmp(data, "\x89PNG\r\n\x1a\n", 8)) codec = &CLSID_WICPngDecoder;
        else if (!memcmp(data, "GIF87a", 6) || !memcmp(data, "GIF89a", 6)) codec = &CLSID_WICGifDecoder;
        else if (!memcmp(data, "BM", 2)) codec = &CLSID_WICBmpDecoder;
        else return false;

        Apartment apartment;
        if (FAILED(apartment.status) && apartment.status != RPC_E_CHANGED_MODE) return false;
        ComPtr<IWICImagingFactory> factory;
        ComPtr<IWICStream> stream;
        ComPtr<IWICBitmapDecoder> decoder;
        ComPtr<IWICBitmapFrameDecode> frame;
        if (FAILED(CoCreateInstance(CLSID_WICImagingFactory, nullptr, CLSCTX_INPROC_SERVER,
                                    IID_PPV_ARGS(&factory.p)))
            || FAILED(factory->CreateStream(&stream.p))
            || FAILED(stream->InitializeFromMemory(const_cast<Byte*>(data), DWORD(length)))
            || FAILED(CoCreateInstance(*codec, nullptr, CLSCTX_INPROC_SERVER, IID_PPV_ARGS(&decoder.p)))
            || FAILED(decoder->Initialize(stream.p, WICDecodeMetadataCacheOnDemand))
            || FAILED(decoder->GetFrame(0, &frame.p))
            || FAILED(frame->GetSize(&w, &h)) || !w || !h || w > 65535 || h > 65535
            || uint64_t(w) * h > MaxPixels) return false;

        if (jpg || tiff) {
            ComPtr<IWICMetadataQueryReader> reader;
            if (SUCCEEDED(frame->GetMetadataQueryReader(&reader.p))) {
                PROPVARIANT value{};
                const auto key = jpg ? L"/app1/ifd/{ushort=274}" : L"/ifd/{ushort=274}";
                if (SUCCEEDED(reader->GetMetadataByName(key, &value)) && value.vt == VT_UI2
                    && value.uiVal >= 1 && value.uiVal <= 8) orientation = value.uiVal;
                PropVariantClear(&value);
            }
        }
        if (jpg) return jpeg(data, length, fast);
        ComPtr<IWICFormatConverter> convert;
        if (FAILED(factory->CreateFormatConverter(&convert.p))
            || FAILED(convert->Initialize(frame.p, GUID_WICPixelFormat24bppRGB,
                                          WICBitmapDitherTypeNone, nullptr, 0,
                                          WICBitmapPaletteTypeCustom))) return false;
        pixels.reset(new Byte[size_t(w) * h * 3]);
        return SUCCEEDED(convert->CopyPixels(nullptr, w * 3, w * h * 3, pixels.get()));
    }

    const Byte* at(UINT x, UINT y) const {
        if (orientation >= 5) std::swap(x, y);
        if (orientation == 2 || orientation == 3 || orientation == 7 || orientation == 8) x = w - 1 - x;
        if (orientation == 3 || orientation == 4 || orientation == 6 || orientation == 7) y = h - 1 - y;
        return pixels.get() + (size_t(y) * w + x) * 3;
    }

    // Sample the full upright frame at the detector's input coordinates. Match
    // the 5-bit bilinear interpolation grid used by the CPU reference pipeline.
    void sample(void* tensor, UINT edge, bool floating) const {
        const UINT width = orientation >= 5 ? h : w, height = orientation >= 5 ? w : h;
        // Keep the inverse homogeneous transform's evaluation order. Replacing
        // it with x * width / edge changes ties at 1/64 of a source pixel.
        const double sx = double(edge) / width, sy = double(edge) / height;
        const double determinant = sx * sy, inverse = 1.0 / determinant;
        const double homogeneous = determinant * inverse;
        const double dx = sy * inverse / homogeneous, dy = sx * inverse / homogeneous;
        UINT columns[320];
        for (UINT x = 0; x < edge; ++x) columns[x] = UINT(std::nearbyint(32.0 * x * dx));
        size_t n = 0;
        for (UINT y = 0; y < edge; ++y) {
            const UINT v = UINT(std::nearbyint(32.0 * y * dy));
            const UINT y0 = std::min(v / 32, height - 1), y1 = std::min(y0 + 1, height - 1);
            const UINT b = v % 32;
            for (UINT x = 0; x < edge; ++x) {
                const UINT u = columns[x];
                const UINT x0 = std::min(u / 32, width - 1), x1 = std::min(x0 + 1, width - 1);
                const UINT a = u % 32;
                const Byte *p = at(x0, y0), *q = at(x1, y0), *r = at(x0, y1), *s = at(x1, y1);
                for (int c = 0; c < 3; ++c, ++n) {
                    const UINT top = (32 - a) * p[c] + a * q[c];
                    const UINT bottom = (32 - a) * r[c] + a * s[c];
                    const Byte color = Byte(((32 - b) * top + b * bottom + 512) >> 10);
                    if (floating) static_cast<float*>(tensor)[n] = (color - 127.5f) / 127.5f;
                    else static_cast<Byte*>(tensor)[n] = color;
                }
            }
        }
    }
};

struct Detector {
    TfLiteModel* model = nullptr;
    TfLiteInterpreter* interpreter = nullptr;
    TfLiteDelegate* delegate = nullptr;
    bool fast;
    int edge, anchors, scoreIndex = -1;

    explicit Detector(bool rapid) : fast(rapid), edge(rapid ? 256 : 320),
                                    anchors(rapid ? 12276 : 19206) {}
    ~Detector() {
        if (interpreter) TfLiteInterpreterDelete(interpreter);
        if (delegate) TfLiteXNNPackDelegateDelete(delegate);
        if (model) TfLiteModelDelete(model);
    }
    bool open(const void* weights, size_t length) {
        model = TfLiteModelCreate(weights, length);
        if (!model) return false;
        auto cpu = TfLiteXNNPackDelegateOptionsDefault();
        cpu.num_threads = 1;
        cpu.flags |= 1;  // TFLITE_XNNPACK_DELEGATE_FLAG_QS8
        delegate = TfLiteXNNPackDelegateCreate(&cpu);
        if (!delegate) return false;
        auto options = TfLiteInterpreterOptionsCreate();
        if (!options) return false;
        // The outer scheduler parallelizes photos. Never multiply its budget by another pool.
        TfLiteInterpreterOptionsSetNumThreads(options, 1);
        TfLiteInterpreterOptionsAddDelegate(options, delegate);
        interpreter = TfLiteInterpreterCreate(model, options);
        TfLiteInterpreterOptionsDelete(options);
        if (!interpreter || TfLiteInterpreterAllocateTensors(interpreter)
            || TfLiteInterpreterGetInputTensorCount(interpreter) != 1
            || TfLiteInterpreterGetOutputTensorCount(interpreter) != 2) return false;
        auto input = TfLiteInterpreterGetInputTensor(interpreter, 0);
        if (!input || TfLiteTensorType(input) != (fast ? Float32 : UInt8)
            || TfLiteTensorNumDims(input) != 4 || TfLiteTensorDim(input, 0) != 1
            || TfLiteTensorDim(input, 1) != edge || TfLiteTensorDim(input, 2) != edge
            || TfLiteTensorDim(input, 3) != 3
            || TfLiteTensorByteSize(input) != size_t(edge) * edge * 3 * (fast ? sizeof(float) : 1))
            return false;
        for (int i = 0; i < 2; ++i) {
            auto out = TfLiteInterpreterGetOutputTensor(interpreter, i);
            if (!out || TfLiteTensorType(out) != Float32 || TfLiteTensorNumDims(out) != 3
                || TfLiteTensorDim(out, 0) != 1 || TfLiteTensorDim(out, 1) != anchors) return false;
            if (TfLiteTensorDim(out, 2) == 1 && TfLiteTensorByteSize(out) == anchors * sizeof(float))
                scoreIndex = i;
            else if (TfLiteTensorDim(out, 2) != 4) return false;
        }
        return scoreIndex >= 0;
    }

    int run(const Byte* data, size_t length) const {
        {
            Image image;
            if (!image.read(data, length, fast)) return BadImage;
            void* input = TfLiteTensorData(TfLiteInterpreterGetInputTensor(interpreter, 0));
            if (!input) return InferenceFailed;
            image.sample(input, edge, fast);
        }
        if (TfLiteInterpreterInvoke(interpreter)) return InferenceFailed;
        auto scores = static_cast<const float*>(
            TfLiteTensorData(TfLiteInterpreterGetOutputTensor(interpreter, scoreIndex)));
        if (!scores) return InferenceFailed;
        // One sigmoid score per anchor. A presence query needs no boxes, labels,
        // per-person count or overlap suppression after the maximum.
        for (int i = 0; i < anchors; ++i) {
            if (!std::isfinite(scores[i])) return InferenceFailed;
            if (scores[i] >= Threshold) return 1;
        }
        return 0;
    }
};
}  // namespace

#define API extern "C" __declspec(dllexport)
API int photo_abi() noexcept { return 1; }
// The caller retains the immutable, verified weights until photo_close.
API void* photo_open(const void* weights, size_t length, int fast) noexcept {
    try {
        if (!weights || !length || (fast != 0 && fast != 1)) return nullptr;
        auto detector = std::make_unique<Detector>(fast != 0);
        if (!detector->open(weights, length)) return nullptr;
        return detector.release();
    } catch (...) { return nullptr; }
}
API int photo_match(void* handle, const Byte* data, size_t length) noexcept {
    if (!handle) return InferenceFailed;
    try { return static_cast<Detector*>(handle)->run(data, length); }
    catch (const std::bad_alloc&) { return ResourceError; }
    catch (...) { return InferenceFailed; }
}
API void photo_close(void* handle) noexcept { delete static_cast<Detector*>(handle); }
